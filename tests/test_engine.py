"""Testes do motor de auditoria, recálculo independente, regressão O80/L91 e continuidade entre medições."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import audit  # noqa: E402
import catalog  # noqa: E402
import compare  # noqa: E402
import engine  # noqa: E402
import export  # noqa: E402
import model as M  # noqa: E402
import reader as C  # noqa: E402
import recalc  # noqa: E402

COLS = {
    "qtd_contrato": "F",
    "preco": "G",
    "valor_contrato": "H",
    "qtd_med": "K",
    "val_ant": "M",
    "val_med": "N",
    "val_ac": "L",
    "saldo": "O",
}


def make_med(id="MED 01", numero=1, folhas=None, offset=0, cols=None):
    """Medição sintética coerente: TOTAL > lote A > seção A.1 > folhas."""
    folhas = folhas or [
        ("A.1.1", 10, 5.0, 2, 0.0, "m2"),
        ("A.1.2", 4, 12.5, 1, 10.0, "m2"),
        ("A.1.3", 3, 100.0, 3, 0.0, "un"),
    ]
    mapa_cols = dict(cols or COLS)
    L = {}
    row = 4 + offset
    L["A"] = M.Linha("A", "lote", row, M.TOTAL)
    L["A.1"] = M.Linha("A.1", "secao", row + 1, "A")
    L["A"].filhos.append("A.1")
    for i, (cod, F, G, K, Mi, un) in enumerate(folhas):
        l = M.Linha(cod, "folha", row + 2 + i, "A.1", unidade=un, servico=f"S{i}", descricao=f"servico {i}")
        H, N = recalc.trunc2(F * G), recalc.trunc2(K * G)
        l.armazenado = {
            "qtd_contrato": F,
            "preco": G,
            "valor_contrato": H,
            "qtd_med": K,
            "val_ant": Mi,
            "val_med": N,
            "val_ac": Mi + N,
            "saldo": H - Mi - N,
        }
        L[cod] = l
        L["A.1"].filhos.append(cod)
    L[M.TOTAL] = M.Linha(M.TOTAL, "total", row + 2 + len(folhas), None, filhos=["A"])
    for cod in ("A.1", "A", M.TOTAL):
        ch = [L[c] for c in L[cod].filhos]
        L[cod].armazenado = {
            k: round(sum(c.armazenado[k] for c in ch), 2)
            for k in ("valor_contrato", "val_ant", "val_med", "val_ac", "saldo")
        }
    return M.Medicao(id, "OBRA-T", numero, L, mapa_cols)


def propagar(med):
    for cod in ("A.1", "A", M.TOTAL):
        ch = [med.linhas[c] for c in med.linhas[cod].filhos]
        med.linhas[cod].armazenado = {
            k: round(sum(c.armazenado[k] for c in ch), 2)
            for k in ("valor_contrato", "val_ant", "val_med", "val_ac", "saldo")
        }


def achados(med):
    return recalc.detectar(med)


class RecalcTests(unittest.TestCase):
    def test_medicao_coerente_nao_gera_ocorrencias(self):
        self.assertEqual([o for o in achados(make_med()) if o.classe == "comprovado"], [])

    def test_erro_em_folha_e_primario_e_pais_sao_cascata(self):
        med = make_med()
        med.linhas["A.1.1"].armazenado["val_med"] += 100.0
        propagar(med)
        occ = achados(med)
        prim = [o for o in occ if o.causa == "primaria" and o.classe == "comprovado"]
        self.assertTrue(any(o.codigo_item == "A.1.1" and o.celula == "N6" for o in prim))
        cas = [o for o in occ if o.causa == "cascata"]
        self.assertTrue({"A.1", "A", M.TOTAL} <= {o.codigo_item for o in cas if o.campo == "val_med"})
        raiz = next(o for o in prim if o.celula == "N6").id
        self.assertTrue(all(raiz in o.causa_raiz_id.split(",") for o in cas if o.campo == "val_med"))

    def test_impacto_financeiro_so_nas_primarias(self):
        med = make_med()
        med.linhas["A.1.1"].armazenado["val_med"] += 100.0
        propagar(med)
        res = engine.finalizar(achados(med), {med.id: med.contrato_total()}, [med])
        contab = [o for o in res if o.contabiliza_impacto]
        self.assertTrue(all(o.causa == "primaria" for o in contab))
        self.assertTrue(any(o.causa == "cascata" for o in res))
        self.assertAlmostEqual(sum(o.diferenca for o in contab if o.campo == "val_med"), 100.0, places=2)

    def test_erro_no_grupo_nao_atribui_causa_as_folhas(self):
        med = make_med()
        med.linhas["A.1"].armazenado["valor_contrato"] -= 50.0
        for cod in ("A", M.TOTAL):
            med.linhas[cod].armazenado["valor_contrato"] -= 50.0
        occ = achados(med)
        p = [o for o in occ if o.causa == "primaria" and o.campo == "valor_contrato"]
        self.assertEqual([o.codigo_item for o in p], ["A.1"])
        self.assertEqual(p[0].regra, "divergência_financeira_agregada")
        self.assertAlmostEqual(p[0].diferenca, -50.0, places=2)

    def test_contrato_incoerente_em_folha(self):
        med = make_med()
        med.linhas["A.1.2"].armazenado["valor_contrato"] += 7.0
        occ = [o for o in achados(med) if o.regra == "valor_contrato_incoerente"]
        self.assertEqual([o.celula for o in occ], ["H7"])

    def test_residuo_de_centavos_nao_e_erro(self):
        med = make_med(folhas=[("A.1.1", 3, 3.333, 3, 0.0, "m2")])
        occ = achados(med)
        self.assertEqual([o for o in occ if o.classe == "comprovado"], [])

    def test_residuo_de_truncamento_explicito_e_excecao_legitima(self):
        med = make_med(folhas=[("A.1.1", 3, 3.333, 3, 0.0, "m2")])
        med.linhas["A.1.1"].armazenado["saldo"] = 0.01
        occ = [o for o in achados(med) if o.regra == "resíduo_de_truncamento"]
        self.assertEqual(len(occ), 1)
        self.assertEqual(occ[0].classe, "excecao_legitima")

    def test_medido_acima_do_contrato_depende_de_validacao(self):
        med = make_med()
        l = med.linhas["A.1.3"]
        l.armazenado["val_ac"] = l.armazenado["valor_contrato"] + 30.0
        l.armazenado["saldo"] = -30.0
        occ = [o for o in achados(med) if o.regra == "medido_acima_do_contrato"]
        self.assertEqual(len(occ), 1)
        self.assertEqual(occ[0].classe, "depende_validacao_contratual")

    def test_deslocar_linhas_nao_muda_os_achados(self):
        def chave(o):
            return (o.regra, o.codigo_item, o.campo, o.causa, round(o.diferenca or 0, 2))

        a, b = make_med(), make_med(offset=37)
        for med in (a, b):
            med.linhas["A.1.1"].armazenado["val_med"] += 100.0
        self.assertEqual(sorted(map(chave, achados(a))), sorted(map(chave, achados(b))))
        self.assertNotEqual({o.celula for o in achados(a)}, {o.celula for o in achados(b)})

    def test_ids_deterministicos(self):
        def ids():
            med = make_med()
            med.linhas["A.1.1"].armazenado["val_med"] += 1
            return sorted(o.id for o in achados(med))

        self.assertEqual(ids(), ids())


class CadeiaO80L91GenericaTests(unittest.TestCase):
    """Regressão obrigatória do padrão O80/L91 e da transição entre medições em coordenadas arbitrárias."""

    def _construir_cenario_cadeia(self, offset_row: int, cols_custom: dict[str, str]):
        r = 10 + offset_row
        ch = cols_custom["valor_contrato"]
        cm = cols_custom["val_ant"]
        cn = cols_custom["val_med"]
        cl = cols_custom["val_ac"]
        co = cols_custom["saldo"]

        # Hierarquia arbitrária Z > Z.1, Z.2, Z.3 (com Z.3.1 e Z.3.2), Z.5 (com Z.5.1)
        linhas = {
            "Z": M.Linha("Z", "lote", r, M.TOTAL, filhos=["Z.3", "Z.5"]),
            "Z.3": M.Linha("Z.3", "secao", r + 10, "Z", filhos=["Z.3.1", "Z.3.2"]),
            "Z.3.1": M.Linha("Z.3.1", "folha", r + 11, "Z.3", unidade="m2"),
            "Z.3.2": M.Linha("Z.3.2", "folha", r + 12, "Z.3", unidade="m2"),
            "Z.5": M.Linha("Z.5", "secao", r + 15, "Z", filhos=["Z.5.1"]),
            "Z.5.1": M.Linha("Z.5.1", "folha", r + 16, "Z.5", unidade="m2"),
            M.TOTAL: M.Linha(M.TOTAL, "total", r + 30, None, filhos=["Z"]),
        }

        # Z.3.1: contrato 10000.00, medido 4000.00, mas L vazia (None) e O = H - L (10000.00)
        linhas["Z.3.1"].armazenado = {
            "qtd_contrato": 2000.0,
            "preco": 5.0,
            "valor_contrato": 10000.00,
            "qtd_med": 800.0,
            "val_ant": None,
            "val_med": 4000.00,
            "val_ac": None,
            "saldo": 10000.00,
        }
        linhas["Z.3.1"].formula = {"saldo": f"={ch}{r + 11}-{cl}{r + 11}"}

        # Z.3.2: contrato 500000.00, medido 200000.00, L = M + N (200000.00)
        linhas["Z.3.2"].armazenado = {
            "qtd_contrato": 5000.0,
            "preco": 100.0,
            "valor_contrato": 500000.00,
            "qtd_med": 2000.0,
            "val_ant": None,
            "val_med": 200000.00,
            "val_ac": 200000.00,
            "saldo": 300000.00,
        }
        linhas["Z.3.2"].formula = {
            "val_ac": f"={cm}{r + 12}+{cn}{r + 12}",
            "saldo": f"={ch}{r + 12}-{cl}{r + 12}",
        }

        # Z.5.1: contrato 100000.00, medido 3000.00, L = M + N (3000.00)
        linhas["Z.5.1"].armazenado = {
            "qtd_contrato": 1000.0,
            "preco": 100.0,
            "valor_contrato": 100000.00,
            "qtd_med": 30.0,
            "val_ant": None,
            "val_med": 3000.00,
            "val_ac": 3000.00,
            "saldo": 97000.00,
        }
        linhas["Z.5.1"].formula = {
            "val_ac": f"={cm}{r + 16}+{cn}{r + 16}",
            "saldo": f"={ch}{r + 16}-{cl}{r + 16}",
        }

        # Seções Z.3 e Z.5: L sem fórmula (None), O = SUBTOTAL
        linhas["Z.3"].armazenado = {
            "valor_contrato": 510000.00,
            "val_ant": 0.0,
            "val_med": 204000.00,
            "val_ac": None,
            "saldo": 310000.00,
        }
        linhas["Z.3"].formula = {"saldo": f"=SUBTOTAL(9,{co}{r + 11}:{co}{r + 12})"}

        linhas["Z.5"].armazenado = {
            "valor_contrato": 100000.00,
            "val_ant": 0.0,
            "val_med": 3000.00,
            "val_ac": None,
            "saldo": 97000.00,
        }
        linhas["Z.5"].formula = {"saldo": f"=SUBTOTAL(9,{co}{r + 16})"}

        # Lote Z: L = Z.3 + Z.5 (fórmula válida -> 0.00), O = H - L (fórmula válida -> 610000.00)
        linhas["Z"].armazenado = {
            "valor_contrato": 610000.00,
            "val_ant": 0.0,
            "val_med": 207000.00,
            "val_ac": 0.0,
            "saldo": 610000.00,
        }
        linhas["Z"].formula = {
            "val_ac": f"={cl}{r + 10}+{cl}{r + 15}",
            "saldo": f"={ch}{r}-{cl}{r}",
        }

        linhas[M.TOTAL].armazenado = {
            "valor_contrato": 610000.00,
            "val_ant": None,
            "val_med": 207000.00,
            "val_ac": None,
            "saldo": 610000.00,
        }
        linhas[M.TOTAL].formula = {"saldo": f"={co}{r}"}
        return M.Medicao("MED 01", "OBRA-REG", 1, linhas, dict(cols_custom))

    def test_cadeia_completa_independente_de_linha_e_coluna(self):
        cols_alt = {
            "qtd_contrato": "C",
            "preco": "D",
            "valor_contrato": "E",
            "qtd_med": "F",
            "val_ant": "X",
            "val_med": "Y",
            "val_ac": "Z",
            "saldo": "AA",
        }
        for offset, cols in ((0, COLS), (185, cols_alt)):
            med = self._construir_cenario_cadeia(offset, cols)
            occ = recalc.detectar(med)
            por_item_campo = {(o.codigo_item, o.campo): o for o in occ}

            # Valores recalculados exatos da cadeia investigada
            self.assertAlmostEqual(por_item_campo[("Z.3.1", "val_ac")].valor_esperado, 4000.00, places=2)
            self.assertAlmostEqual(por_item_campo[("Z.3", "val_ac")].valor_referencia_local, 200000.00, places=2)
            self.assertAlmostEqual(por_item_campo[("Z.3", "val_ac")].valor_esperado, 204000.00, places=2)
            self.assertAlmostEqual(por_item_campo[("Z.5", "val_ac")].valor_esperado, 3000.00, places=2)
            self.assertAlmostEqual(por_item_campo[("Z", "val_ac")].valor_esperado, 207000.00, places=2)
            self.assertAlmostEqual(por_item_campo[("Z", "saldo")].valor_esperado, 403000.00, places=2)

            # Causas x cascatas: Z (acumulado e saldo) são cascatas e apontam para Z.3.1, Z.3 e Z.5!
            self.assertEqual(por_item_campo[("Z.3.1", "val_ac")].causa, "primaria")
            self.assertEqual(por_item_campo[("Z.3", "val_ac")].causa, "primaria")
            self.assertEqual(por_item_campo[("Z.5", "val_ac")].causa, "primaria")
            self.assertEqual(por_item_campo[("Z", "val_ac")].causa, "cascata")
            self.assertEqual(por_item_campo[("Z", "saldo")].causa, "cascata")

            raizes_esperadas = {
                por_item_campo[("Z.3.1", "val_ac")].id,
                por_item_campo[("Z.3", "val_ac")].id,
                por_item_campo[("Z.5", "val_ac")].id,
            }
            self.assertEqual(set(por_item_campo[("Z", "val_ac")].causa_raiz_id.split(",")), raizes_esperadas)
            self.assertEqual(set(por_item_campo[("Z", "saldo")].causa_raiz_id.split(",")), raizes_esperadas)

    def test_continuidade_sequencial_e_equivalencia_horizontal_em_grupos(self):
        m1 = self._construir_cenario_cadeia(50, COLS)
        recalc.calcular_valores(m1)

        # MED 02: copia L vazia de Z.3.1 para M vazia, mas usa =M+N no grupo Z.3 e =H-L no lote Z
        m2 = copy.deepcopy(m1)
        m2.id, m2.numero = "MED 02", 2
        m2.linhas["Z.3.1"].armazenado.update({"qtd_med": 900.0, "val_ant": None, "val_med": 4500.00, "val_ac": None})
        m2.linhas["Z.3.2"].armazenado.update({"qtd_med": 0.0, "val_ant": 200000.00, "val_med": 0.0, "val_ac": 200000.00})
        m2.linhas["Z.5.1"].armazenado.update({"qtd_med": 0.0, "val_ant": 3000.00, "val_med": 0.0, "val_ac": 3000.00})
        r3 = m2.linhas["Z.3"].row
        r5 = m2.linhas["Z.5"].row
        rz = m2.linhas["Z"].row
        m2.linhas["Z.3"].armazenado.update({"val_ant": 200000.00, "val_med": 4500.00, "val_ac": 204500.00})
        m2.linhas["Z.3"].formula["val_ac"] = f"=M{r3}+N{r3}"
        m2.linhas["Z.5"].armazenado.update({"val_ant": 3000.00, "val_med": 0.0, "val_ac": 3000.00})
        m2.linhas["Z.5"].formula["val_ac"] = f"=M{r5}+N{r5}"
        m2.linhas["Z"].armazenado.update(
            {"val_ant": 203000.00, "val_med": 4500.00, "val_ac": 207500.00, "saldo": 402500.00}
        )
        m2.linhas["Z"].formula = {"val_ac": f"=M{rz}+N{rz}", "saldo": f"=H{rz}-L{rz}"}

        occ_entre = compare.comparar(m1, m2)
        descont = [o for o in occ_entre if o.regra == "acumulado_anterior_descontinuo" and o.codigo_item == "Z.3.1"]
        self.assertEqual(len(descont), 1)
        self.assertEqual(descont[0].classe, "comprovado")
        self.assertAlmostEqual(descont[0].valor_esperado, 4000.00, places=2)

        prim_ext = {(descont[0].codigo_item, descont[0].campo): descont[0].id}
        occ_m2 = recalc.detectar(m2, anterior=m1, primarias_externas=prim_ext)
        por_ic = {(o.codigo_item, o.campo): o for o in occ_m2}
        # Z.3 (L) e Z (O) têm fórmulas válidas (=M+N e =H-L): são cascatas de M(Z.3.1), nunca falsos primários!
        self.assertEqual(por_ic[("Z.3", "val_ac")].causa, "cascata")
        self.assertEqual(por_ic[("Z", "saldo")].causa, "cascata")
        self.assertAlmostEqual(por_ic[("Z.3.1", "val_ac")].valor_esperado, 8500.00, places=2)


class CompareTests(unittest.TestCase):
    def regras(self, ant, atu):
        return {(o.regra, o.codigo_item) for o in compare.comparar(ant, atu)}

    def test_item_removido_e_incluido(self):
        ant = make_med("MED 01", 1)
        atu = make_med(
            "MED 02",
            2,
            folhas=[
                ("A.1.1", 10, 5.0, 2, 10.0, "m2"),
                ("A.1.3", 3, 100.0, 3, 300.0, "un"),
                ("A.1.4", 1, 9.0, 0, 0.0, "un"),
            ],
        )
        r = self.regras(ant, atu)
        self.assertIn(("item_removido_entre_medicoes", "A.1.2"), r)
        self.assertIn(("item_incluido_entre_medicoes", "A.1.4"), r)

    def test_item_removido_nao_e_erro_comprovado(self):
        atu = make_med("MED 02", 2, folhas=[("A.1.1", 10, 5.0, 2, 10.0, "m2")])
        occ = compare.comparar(make_med(), atu)
        self.assertTrue(occ and all(o.classe == "depende_validacao_contratual" for o in occ))

    def test_cadastro_alterado_e_descontinuidade(self):
        ant = make_med("MED 01", 1)
        atu = make_med(
            "MED 02",
            2,
            folhas=[
                ("A.1.1", 10, 6.0, 2, 10.0, "m2"),
                ("A.1.2", 4, 12.5, 1, 22.5, "m2"),
                ("A.1.3", 3, 100.0, 3, 0.0, "un"),
            ],
        )
        atu.linhas["A.1.3"].armazenado["val_ant"] = 5.0  # != 300.0 da MED 01
        r = self.regras(ant, atu)
        self.assertIn(("cadastro_alterado_entre_medicoes", "A.1.1"), r)
        self.assertIn(("acumulado_anterior_descontinuo", "A.1.3"), r)

    def test_medicoes_iguais_nao_geram_mudanca_de_escopo(self):
        a = make_med("MED 01", 1)
        recalc.calcular_valores(a)
        b = make_med(
            "MED 02",
            2,
            folhas=[(f.codigo, f.armazenado["qtd_contrato"], f.armazenado["preco"], 0, f.recalc["val_ac"], f.unidade) for f in a.folhas()],
        )
        self.assertEqual(compare.comparar(a, b), [])


class CatalogTests(unittest.TestCase):
    def test_catalogo_consistente_e_descritivo(self):
        self.assertEqual(len(catalog.CATALOGO), 35)
        for r in catalog.CATALOGO.values():
            self.assertIn(r.classe, M.CLASSES)
            self.assertIn(r.severidade, M.SEVERIDADES)
            self.assertTrue(r.titulo and len(r.titulo) >= 15, r.id)
            self.assertNotIn("correção", r.titulo.lower(), f"Título não deve prometer correção: {r.id}")
            self.assertTrue(r.descricao and r.como_funciona and r.por_que_importa and r.exemplo_pratico, r.id)
        json.dumps(catalog.as_json(), ensure_ascii=False)

    def test_regras_emitidas_existem_no_catalogo(self):
        for o in achados(make_med()) + compare.comparar(
            make_med(), make_med("MED 02", 2, [("A.1.1", 1, 1.0, 0, 0.0, "un")])
        ):
            self.assertIn(o.regra, catalog.CATALOGO)

    def test_reclassificacoes_contratuais(self):
        for rid in ("medido_acima_do_contrato", "contrato_controle_vs_resumo", "item_removido_entre_medicoes"):
            self.assertEqual(catalog.get(rid).classe, "depende_validacao_contratual")


class ExportTests(unittest.TestCase):
    def test_tabelas_seguem_o_esquema(self):
        med = make_med()
        med.linhas["A.1.1"].armazenado["val_med"] += 10
        res = engine.Resultado([med], engine.finalizar(achados(med), {med.id: med.contrato_total()}, [med]))
        t = export.tabelas(res)
        for nome, cols in M.TABELAS.items():
            self.assertTrue(t[nome], nome)
            for linha in t[nome]:
                self.assertEqual(list(linha), list(cols), nome)

    def test_exportar_csv_json(self):
        med = make_med()
        res = engine.Resultado([med], engine.finalizar(achados(med), {med.id: med.contrato_total()}, [med]))
        tmp = Path(tempfile.mkdtemp(prefix="databuild_"))
        try:
            export.exportar(res, tmp)
            for nome in M.TABELAS:
                with open(tmp / f"{nome}.csv", encoding="utf-8-sig") as fh:
                    self.assertEqual(next(csv.reader(fh)), list(M.TABELAS[nome]))
            dados = json.loads((tmp / "auditoria.json").read_text(encoding="utf-8"))
            self.assertEqual(set(dados["tabelas"]), set(M.TABELAS))
            self.assertEqual(json.loads((tmp / "schema.json").read_text(encoding="utf-8")), M.TABELAS)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


MEDS = C.med_files()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@unittest.skipUnless(len(MEDS) >= 2, "planilhas MED *.xlsx ausentes em data/ (confidenciais, não versionadas)")
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.antes = {p: sha(p) for p in MEDS}
        cls.res = engine.audit_batch(MEDS)

    def test_escopo_duas_medicoes_e_originais_intactos(self):
        self.assertEqual([m.id for m in self.res.medicoes], ["MED 01", "MED 02"])
        self.assertEqual(self.antes, {p: sha(p) for p in MEDS})
        self.assertEqual({m.arquivo_sha256 for m in self.res.medicoes},
                         {C.measurements.sha256(p) for p in MEDS})

    def test_percentuais_primarios_tem_esperado_sem_impacto(self):
        alvo = [o for o in self.res.ocorrencias
                if o.campo in engine.CAMPOS_PERCENTUAL and o.causa == "primaria" and o.classe == "comprovado"]
        self.assertEqual(
            {(o.medicao, o.celula): o.valor_esperado for o in alvo},
            {("MED 01", "P34"): 1.0, ("MED 01", "I79"): 0.0, ("MED 01", "J79"): 0.0,
             ("MED 02", "I79"): 0.0, ("MED 02", "J79"): 0.0},
        )
        for o in alvo:
            self.assertIsNone(o.diferenca)
            self.assertFalse(o.contabiliza_impacto)
            self.assertIn("percentual", o.motivo_formula_ou_valor)

    def test_recomendacoes_sem_marcador_pendente(self):
        self.assertFalse([(o.medicao, o.celula) for o in self.res.ocorrencias if "(ver evidência)" in o.sugestao])
        sem_valor = [o for o in self.res.ocorrencias if o.valor_esperado is None]
        for o in sem_valor:
            self.assertIn("indeterminável", o.motivo_formula_ou_valor.lower(), (o.medicao, o.celula))

    def test_percentual_indeterminavel_explica_o_motivo(self):
        med = SimpleNamespace(colunas={"saldo": "O", "valor_contrato": "H"})
        for formula, recalc_, trecho in (
            ("=O7/H7", {"saldo": 1.0, "valor_contrato": 0.0}, "divisor"),
            ("=O7/H7", {"saldo": 1.0}, "operandos"),
            ("=SUM(O7:O8)", {}, "razão simples"),
        ):
            with self.subTest(trecho=trecho):
                valor, motivo = engine._percentual_esperado(med, SimpleNamespace(row=7, recalc=recalc_), formula)
                self.assertIsNone(valor)
                self.assertIn(trecho, motivo)

    def test_causa_raiz_aponta_para_primaria_existente(self):
        prim = {o.id for o in self.res.ocorrencias if o.causa == "primaria"}
        cas = [o for o in self.res.ocorrencias if o.causa == "cascata"]
        self.assertTrue(cas)
        for o in cas:
            self.assertTrue(o.causa_raiz_id and set(o.causa_raiz_id.split(",")) <= prim, o.id)
            self.assertFalse(o.contabiliza_impacto)

    def test_ids_unicos_e_sem_duplicata_primaria_na_mesma_celula(self):
        ids = [o.id for o in self.res.ocorrencias]
        self.assertEqual(len(ids), len(set(ids)))
        cel_imp = [(o.medicao, o.aba, o.celula) for o in self.res.ocorrencias if o.contabiliza_impacto]
        self.assertEqual(len(cel_imp), len(set(cel_imp)))
        cel_prim_comp = [
            (o.medicao, o.aba, o.celula)
            for o in self.res.ocorrencias
            if o.causa == "primaria" and o.classe == "comprovado"
        ]
        self.assertEqual(len(cel_prim_comp), len(set(cel_prim_comp)))

    def test_deterministico(self):
        outra = engine.audit_batch(MEDS)
        self.assertEqual(
            [(o.id, o.regra, o.celula, round(o.valor_esperado or 0, 2)) for o in self.res.ocorrencias],
            [(o.id, o.regra, o.celula, round(o.valor_esperado or 0, 2)) for o in outra.ocorrencias],
        )

    def test_cli_audit_e_catalog(self):
        tmp = Path(tempfile.mkdtemp(prefix="databuild_"))
        try:
            self.assertEqual(audit.main(["audit", str(MEDS[0]), str(MEDS[1]), "--out", str(tmp / "o")]), 0)
            self.assertTrue((tmp / "o" / "ocorrencias.csv").exists())
            self.assertEqual(audit.main(["catalog", "--out", str(tmp / "c.json")]), 0)
            self.assertEqual(len(json.loads((tmp / "c.json").read_text(encoding="utf-8"))["regras"]), 35)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(len(MEDS) >= 2, "planilhas MED *.xlsx ausentes em data/")
class MutationEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import build

        cls.meds = [build.construir(C.load(p)) for p in MEDS]
        cls.med = cls.meds[-1]
        cls.rng = random.Random(20261124)

    def _copia(self):
        return copy.deepcopy(self.med)

    def _ativas(self, med):
        return [l for l in med.folhas() if l.armazenado.get("val_med")]

    def _novas(self, med):
        base = {(o.regra, o.celula) for o in recalc.detectar(copy.deepcopy(self.med))}
        return {(o.regra, o.celula) for o in recalc.detectar(med)} - base

    def test_valor_digitado_em_folhas_aleatorias(self):
        ativas = self._ativas(self.med)
        for l0 in self.rng.sample(ativas, min(6, len(ativas))):
            med = self._copia()
            l = med.linhas[l0.codigo]
            l.armazenado["val_med"] += 321.0
            novas = self._novas(med)
            self.assertIn(("identidade_quebrada", f"{med.colunas['val_med']}{l.row}"), novas, l.codigo)

    def test_grupo_com_soma_errada(self):
        grupos = [l for l in self.med.linhas.values() if l.tipo == "secao" and len(l.filhos) >= 2]
        for g0 in self.rng.sample(grupos, 5):
            med = self._copia()
            med.linhas[g0.codigo].armazenado["valor_contrato"] += 999.0
            novas = self._novas(med)
            self.assertIn(("divergência_financeira_agregada", f"{med.colunas['valor_contrato']}{g0.row}"), novas)

    def test_cascata_sobe_ate_o_total(self):
        l0 = self.rng.choice(self._ativas(self.med))
        med = self._copia()
        med.linhas[l0.codigo].armazenado["val_med"] += 77.0
        occ = recalc.detectar(med)
        raiz = next(o for o in occ if o.causa == "primaria" and o.codigo_item == l0.codigo and o.campo == "val_med")
        casc = [o for o in occ if o.causa == "cascata" and raiz.id in o.causa_raiz_id.split(",")]
        self.assertIn(M.TOTAL, {o.codigo_item for o in casc})

    def test_deslocar_linhas_preserva_achados(self):
        a, b = self._copia(), self._copia()
        for l in b.linhas.values():
            l.row += 41
        for l in b.linhas.values():
            for cp, f in list(l.formula.items()):
                if isinstance(f, str):
                    l.formula[cp] = C.CELL_RE.sub(
                        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{int(m.group(4)) + 41}", f
                    )
        ka = sorted((o.regra, o.codigo_item, o.campo, o.causa) for o in recalc.detectar(a))
        kb = sorted((o.regra, o.codigo_item, o.campo, o.causa) for o in recalc.detectar(b))
        self.assertEqual(ka, kb)

    def test_remover_e_inserir_servico_entre_medicoes(self):
        ant = self.meds[0]
        atu = self._copia()
        cod = self.rng.choice(sorted(l.codigo for l in atu.folhas() if l.codigo in {x.codigo for x in ant.folhas()}))
        pai = atu.linhas[atu.linhas[cod].pai]
        pai.filhos.remove(cod)
        del atu.linhas[cod]
        r = {(o.regra, o.codigo_item) for o in compare.comparar(ant, atu)}
        self.assertIn(("item_removido_entre_medicoes", cod), r)
        novo = copy.deepcopy(self.med.linhas[cod]) if cod in self.med.linhas else copy.deepcopy(ant.linhas[cod])
        novo.codigo = cod + ".9"
        atu.linhas[novo.codigo] = novo
        pai.filhos.append(novo.codigo)
        r = {(o.regra, o.codigo_item) for o in compare.comparar(ant, atu)}
        self.assertIn(("item_incluido_entre_medicoes", novo.codigo), r)

    def test_mutacoes_nao_alteram_originais(self):
        self.assertEqual(C.measurements.sha256(MEDS[0]), self.meds[0].arquivo_sha256)


if __name__ == "__main__":
    unittest.main()
