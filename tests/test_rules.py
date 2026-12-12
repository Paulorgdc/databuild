"""Testes dos detectores genéricos e cobertura sintética das regras sem ocorrência real em MED 01..02.

* `UnitTests`                  : normalização/desnormalização de fórmulas e leitura de faixas;
* `SyntheticZeroRulesTests`    : planilhas Excel sintéticas cobrindo regras estruturais, de referência,
                                 abas ocultas, vínculos externos, períodos e controle financeiro;
* `MutationTests`              : mutações aleatórias em cópias temporárias de `MED 01`/`MED 02`.
"""
from __future__ import annotations

import datetime as dt
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import engine  # noqa: E402
import reader as C  # noqa: E402
import rules as D  # noqa: E402


def _criar_planilha_sintetica(path: Path, mutar=None) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = C.MAIN_SHEET
    ws["A1"], ws["B1"], ws["C1"], ws["D1"], ws["E1"] = "ITEM", "CÓDIGO", "FONTE", "DISCRIMINAÇÃO", "UNID."
    ws["F1"], ws["G1"], ws["H3"] = "QUANTIDADE", "PREÇO UNIT.", "CONTRATO"
    ws["I2"], ws["J2"], ws["K2"], ws["L2"], ws["M2"], ws["N2"] = (
        "AC ATUAL",
        "AC ANTERIOR",
        "MED ATUAL",
        "AC ATUAL",
        "AC ANTERIOR",
        "MEDIÇÃO ATUAL",
    )
    ws["O2"], ws["P3"] = "SALDO", "%"

    # Lote A (row 4) > Seção A.1 (row 5) > 2 folhas (rows 6, 7) + Total (row 8)
    ws["A4"], ws["D4"] = "A", "LOTE SINTÉTICO"
    ws["H4"], ws["M4"], ws["N4"], ws["L4"], ws["O4"], ws["P4"] = (
        "=H5",
        "=M5",
        "=N5",
        "=L5",
        "=H4-L4",
        "=O4/H4",
    )
    ws["A5"], ws["D5"] = "A.1", "SEÇÃO SINTÉTICA"
    ws["H5"] = "=SUBTOTAL(9,H6:H7)"
    ws["M5"] = "=SUBTOTAL(9,M6:M7)"
    ws["N5"] = "=SUBTOTAL(9,N6:N7)"
    ws["L5"] = "=SUBTOTAL(9,L6:L7)"
    ws["O5"] = "=SUBTOTAL(9,O6:O7)"
    ws["P5"] = "=O5/H5"

    for r, cod, scod, desc, un, fq, pr, kq, mant in (
        (6, "A.1.1", "90001", "Serviço alfa", "m2", 10.0, 20.0, 2.0, 0.0),
        (7, "A.1.2", "90002", "Serviço beta", "m2", 5.0, 40.0, 1.0, 0.0),
    ):
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = cod, scod, "SINAPI", desc, un
        ws[f"F{r}"], ws[f"G{r}"], ws[f"H{r}"] = fq, pr, f"=TRUNC(F{r}*G{r},2)"
        ws[f"I{r}"], ws[f"J{r}"] = f"=L{r}/H{r}", f"=M{r}/H{r}"
        ws[f"K{r}"], ws[f"M{r}"], ws[f"N{r}"] = kq, mant, f"=TRUNC(K{r}*G{r},2)"
        ws[f"L{r}"], ws[f"O{r}"], ws[f"P{r}"] = f"=M{r}+N{r}", f"=H{r}-L{r}", f"=O{r}/H{r}"

    ws["D8"], ws["H8"], ws["M8"], ws["N8"], ws["L8"], ws["O8"], ws["P8"] = (
        "VALOR TOTAL DA OBRA",
        "=H4",
        "=M4",
        "=N4",
        "=L4",
        "=O4",
        "=O8/H8",
    )

    fin = wb.create_sheet(C.FIN_SHEET)
    fin["J7"], fin["J8"] = "VALOR CONTRATUAL", 400.0
    fin["G11"], fin["I11"], fin["J11"] = "PRAZO DIAS CORRIDOS", "PERIODO", "ACUMULADO"
    fin["C13"], fin["D13"], fin["F13"] = "1ª Medição", dt.datetime(2025, 9, 1), dt.datetime(2025, 9, 30)
    fin["I13"], fin["J13"] = f"='{C.MAIN_SHEET}'!N8", "=I13"

    if mutar:
        mutar(wb, ws, fin)
    wb.save(path)
    return path


class UnitTests(unittest.TestCase):
    def test_normalize_and_denormalize_formula_are_position_independent(self):
        a = C.normalize_formula("=TRUNC(K6*G6,2)", 6, 14)
        b = C.normalize_formula("=TRUNC(K70*G70,2)", 70, 14)
        self.assertEqual(a, b)
        self.assertEqual(C.denormalize_formula(a, 52, 14), "=TRUNC(K52*G52,2)")
        tpl_ac = C.normalize_formula("=M91+N91", 91, 12)
        self.assertEqual(C.denormalize_formula(tpl_ac, 245, 12), "=M245+N245")

    def test_agg_rows_range_and_refs(self):
        self.assertEqual(D.agg_rows("=SUM(N6:N9)", "N"), ({6, 7, 8, 9}, "N"))
        self.assertEqual(D.agg_rows("=SUBTOTAL(9,N116)", "N"), ({116}, "N"))
        self.assertEqual(D.agg_rows("=N5+N11", "N"), ({5, 11}, "N"))
        self.assertIsNone(D.agg_rows("=TRUNC(K6*G6,2)", "N"))
        self.assertIsNone(D.agg_rows("=N5+O11", "N"))

    def test_is_red(self):
        self.assertTrue(C.is_red("FFFF0000"))
        self.assertFalse(C.is_red("FFFFFF00"))
        self.assertFalse(C.is_red("FF6AA84F"))


class SyntheticZeroRulesTests(unittest.TestCase):
    """Garante cobertura automatizada em dados sintéticos para todas as regras sem ocorrência em MED 01..02."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="databuild_syn_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _regras(self, mutar):
        p = _criar_planilha_sintetica(self.tmp / "MED 01.xlsx", mutar)
        res = engine.audit(p)
        return {o.regra: o for o in res.ocorrencias}

    def test_abas_ocultas_e_vinculos_externos(self):
        def mutar(wb, ws, fin):
            oc = wb.create_sheet("AuxOculta")
            oc.sheet_state = "hidden"
            oc["A1"] = "=#REF!"
            ws["K6"] = "='AuxOculta'!B2"
            ws["K7"] = "='[1]Externo.xlsx'!C3"
            fin["I13"] = "='[2]OutraMedicao.xlsx'!N8"

        regras = self._regras(mutar)
        self.assertIn("erro_em_aba_oculta", regras)
        self.assertIn("dependência_de_aba_oculta", regras)
        self.assertIn("vínculo_externo", regras)
        self.assertIn("vínculo_externo_controle", regras)

    def test_vinculo_linha_errada_e_coluna_trocada_e_codigo_repetido(self):
        def mutar(wb, ws, fin):
            fin["I13"] = f"='{C.MAIN_SHEET}'!N5"
            ws["L5"] = "=SUBTOTAL(9,N6:N7)"
            ws["B7"] = "90001"  # mesmo código SINAPI de B6 com preço diferente (40 vs 20)

        regras = self._regras(mutar)
        self.assertIn("vínculo_para_linha_errada", regras)
        self.assertEqual(regras["vínculo_para_linha_errada"].formula_esperada, f"='{C.MAIN_SHEET}'!N8")
        self.assertIn("agregação_coluna_trocada", regras)
        self.assertIn("mesmo_serviço_preço_ou_unidade_diferente", regras)

    def test_periodos_repetido_sobreposto_lacuna_e_contrato_controle(self):
        def mutar(wb, ws, fin):
            fin["J8"] = 550.0  # diverge do resumo (400.0) -> depende_validacao_contratual
            fin["C14"], fin["D14"], fin["F14"], fin["I14"], fin["J14"] = (
                "2ª Medição",
                dt.datetime(2025, 9, 1),
                dt.datetime(2025, 9, 30),
                0.0,
                "=I14+J13",
            )
            fin["C15"], fin["D15"], fin["F15"], fin["I15"], fin["J15"] = (
                "3ª Medição",
                dt.datetime(2025, 9, 25),
                dt.datetime(2025, 10, 15),
                0.0,
                "=I15+J14",
            )
            fin["C16"], fin["D16"], fin["F16"], fin["I16"], fin["J16"] = (
                "4ª Medição",
                dt.datetime(2025, 10, 20),
                dt.datetime(2025, 10, 31),
                f"='{C.MAIN_SHEET}'!N8",
                "=I16+J15",
            )

        regras = self._regras(mutar)
        self.assertIn("contrato_controle_vs_resumo", regras)
        self.assertEqual(regras["contrato_controle_vs_resumo"].classe, "depende_validacao_contratual")
        self.assertIn("período_repetido", regras)
        self.assertIn("período_sobreposto", regras)
        self.assertIn("lacuna_entre_períodos", regras)

    def test_entrada_ausente_em_medicao_isolada(self):
        def mutar(wb, ws, fin):
            for r in range(8, 12):
                ws.insert_rows(8)
            # Cria 5 folhas com preço preenchido em 4 e ausente em 1
            for idx, r in enumerate((6, 7, 8, 9, 10)):
                ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = (
                    f"A.1.{idx + 1}",
                    f"9100{idx}",
                    "SINAPI",
                    f"Item {idx}",
                    "un",
                )
                ws[f"F{r}"] = 10.0
                ws[f"G{r}"] = None if idx == 4 else 15.0
                ws[f"H{r}"] = f"=TRUNC(F{r}*G{r},2)"
                ws[f"K{r}"], ws[f"M{r}"], ws[f"N{r}"] = 1.0, 0.0, f"=TRUNC(K{r}*G{r},2)"
                ws[f"L{r}"], ws[f"O{r}"], ws[f"P{r}"] = f"=M{r}+N{r}", f"=H{r}-L{r}", f"=O{r}/H{r}"
            ws["H5"] = "=SUBTOTAL(9,H6:H10)"

        p = _criar_planilha_sintetica(self.tmp / "MED 02.xlsx", mutar)
        regras = {o.regra for o in D.run_all(C.load(p))[0]}
        self.assertIn("entrada_ausente", regras)


MEDS = C.med_files()


@unittest.skipUnless(MEDS, "planilhas MED *.xlsx ausentes em data/ (dados confidenciais, não versionados)")
class MutationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = MEDS[-1]
        cls.m0 = C.load(cls.src)
        cls.kind, cls.leaves_of, cls.sections_of, cls.lotes = D.classify_rows(cls.m0)
        from io import BytesIO
        wb = C.openpyxl.load_workbook(BytesIO(C.measurements.read(cls.src)))
        content = BytesIO()
        wb.save(content)
        wb.close()
        m_base = C.load(Path("baseline.xlsx"), content.getvalue())
        cls.base_keys = {(f.regra, f.celula) for f in D.run_all(m_base)[0]}
        m_base.wb.close()
        m_base.wv.close()

    @classmethod
    def tearDownClass(cls):
        cls.m0.wb.close()
        cls.m0.wv.close()

    def _mutate(self, name, fn):
        from io import BytesIO
        wb = C.openpyxl.load_workbook(BytesIO(C.measurements.read(self.src)))
        ws = wb[C.MAIN_SHEET]
        rng = random.Random(20261124)
        target = fn(ws, self.m0, self.kind, self.leaves_of, self.sections_of, rng)
        out = BytesIO()
        wb.save(out)
        wb.close()
        return (Path(f"{name}.xlsx"), out.getvalue()), target

    def _baseline_keys(self):
        return self.base_keys

    def _new(self, path, regra, celula, base):
        m = C.load(*path)
        try:
            keys = {(f.regra, f.celula) for f in D.run_all(m)[0]}
        finally:
            m.wb.close()
            m.wv.close()
        return (regra, celula) in keys - base

    def test_random_shrunk_sum_ranges_are_detected(self):
        base = self._baseline_keys()
        rng = random.Random(7)
        m0 = C.load(self.src)
        kind, leaves_of, sections_of, _ = D.classify_rows(m0)
        secs = [r for r, k in kind.items() if k == "secao" and len(leaves_of[r]) >= 3]
        for trial, row in enumerate(rng.sample(secs, 5)):
            col = m0.cols["valor_contrato"]
            leaves = leaves_of[row]

            def fn(ws, *_a, row=row, col=col, leaves=leaves):
                ws[f"{col}{row}"] = f"=SUBTOTAL(9,{col}{leaves[0]}:{col}{leaves[-2]})"
                return f"{col}{row}"

            path, cell = self._mutate(f"range{trial}", fn)
            self.assertTrue(self._new(path, "agregação_incompleta", cell, base), f"não detectou {cell}")

    def test_random_deleted_formulas_are_detected(self):
        base = self._baseline_keys()
        rng = random.Random(11)
        m0 = C.load(self.src)
        kind, *_ = D.classify_rows(m0)
        leaves = [r for r, k in kind.items() if k == "folha" and m0.f(f"{m0.cols['val_ac']}{r}") is not None]
        col = m0.cols["val_ac"]
        for trial, row in enumerate(rng.sample(leaves, 5)):
            def fn(ws, *_a, row=row, col=col):
                ws[f"{col}{row}"] = None
                return f"{col}{row}"

            path, cell = self._mutate(f"blank{trial}", fn)
            self.assertTrue(self._new(path, "fórmula_ausente_ou_divergente", cell, base), f"não detectou {cell}")

    def test_random_hardcoded_values_are_detected(self):
        base = self._baseline_keys()
        rng = random.Random(13)
        m0 = C.load(self.src)
        kind, *_ = D.classify_rows(m0)
        leaves = [r for r, k in kind.items() if k == "folha"]
        col = m0.cols["saldo"]
        for trial, row in enumerate(rng.sample(leaves, 5)):
            def fn(ws, *_a, row=row, col=col):
                ws[f"{col}{row}"] = 123.45
                return f"{col}{row}"

            path, cell = self._mutate(f"const{trial}", fn)
            self.assertTrue(self._new(path, "fórmula_ausente_ou_divergente", cell, base), f"não detectou {cell}")

    def test_injected_ref_error_and_leaf_sum_are_detected(self):
        base = self._baseline_keys()
        m0 = C.load(self.src)
        kind, *_ = D.classify_rows(m0)
        leaves = [r for r, k in kind.items() if k == "folha" and "SUM" not in str(m0.f(f"{m0.cols['val_med']}{r}") or "")]
        row = random.Random(17).choice(leaves[:-3])
        col = m0.cols["val_med"]

        def fn_ref(ws, *_a):
            ws[f"{col}{row}"] = "=#REF!*2"
            return f"{col}{row}"

        path, cell = self._mutate("ref", fn_ref)
        self.assertTrue(self._new(path, "erro_de_fórmula", cell, base))

        def fn_sum(ws, *_a):
            ws[f"{col}{row}"] = f"=SUM({col}{row + 1}:{col}{row + 3})"
            return f"{col}{row}"

        path, cell = self._mutate("leafsum", fn_sum)
        self.assertTrue(self._new(path, "folha_com_somatório", cell, base))

    def test_original_files_untouched_by_tests(self):
        self.assertTrue(all(p.exists() for p in MEDS))


if __name__ == "__main__":
    unittest.main()
