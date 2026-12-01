"""Motor de auditoria: orquestra leitura estrutural, regras, recálculo sequencial e reconciliação.

* `audit(path)`            : audita uma planilha isoladamente.
* `audit_batch(paths)`     : audita uma sequência de medições em arquivos Excel.
* `audit_medicoes(fontes)` : audita uma sequência reconstruída (ex.: a partir da Bronze no SQL Server).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import re

import build
import catalog
import compare
import reader as C
import recalc
import rules
from catalog import PARAMETROS
from model import Medicao, Ocorrencia, ocorrencia_id

PRIORIDADE_UNIFICACAO = {
    "agregação_incompleta": 0,
    "agregação_coluna_trocada": 0,
    "folha_com_somatório": 0,
    "total_sem_fórmula": 0,
    "fórmula_ausente_ou_divergente": 1,
    "acumulado_anterior_descontinuo": 1,
    "valor_contrato_incoerente": 2,
    "identidade_quebrada": 2,
    "divergência_financeira_agregada": 2,
    "entrada_ausente": 5,
}
PRIORIDADE_IMPACTO = {
    "aritmetica": 0,
    "estrutura": 1,
    "formula": 2,
    "entre_medicoes": 3,
    "controle": 4,
    "referencia": 5,
}
SEV_ORDEM = {"critica": 0, "alta": 1, "media": 2, "baixa": 3}

_REGRAS_ABSORVIDAS = {
    "divergência_financeira_agregada",
    "identidade_quebrada",
    "valor_contrato_incoerente",
    "entrada_ausente",
}


@dataclass
class Resultado:
    medicoes: list[Medicao] = field(default_factory=list)
    ocorrencias: list[Ocorrencia] = field(default_factory=list)


def severidade_por_impacto(dif: float, contrato: float, padrao: str) -> str:
    if not contrato:
        return padrao
    rel = abs(dif) / contrato
    for nome, limiar in PARAMETROS["severidade_por_impacto"].items():
        if rel >= limiar:
            return nome
    return "baixa"


def _chave_celula(c: str):
    m = re.match(r"([A-Z]+)(\d+)", c or "")
    return (int(m.group(2)), m.group(1)) if m else (0, c or "")


def _eh_ancestral(med: Medicao, ancestral: str, descendente: str) -> bool:
    if ancestral == descendente:
        return False
    atual = med.linhas.get(descendente)
    vistos = set()
    while atual is not None and atual.pai and atual.pai not in vistos:
        if atual.pai == ancestral:
            return True
        vistos.add(atual.pai)
        atual = med.linhas.get(atual.pai)
    return False


# Colunas de proporção (percentual) calculadas como razão entre dois valores da própria linha
CAMPOS_PERCENTUAL = ("qtd_ac", "qtd_ant", "saldo_pct")
_RAZAO = re.compile(r"^=\$?([A-Z]{1,3})\$?(\d+)/\$?([A-Z]{1,3})\$?(\d+)$")


def _percentual_esperado(med: Medicao, ln, formula: str) -> tuple[float | None, str]:
    """Avalia a fórmula esperada de um percentual com os operandos recalculados; sem base, explica o motivo."""
    mm = _RAZAO.match((formula or "").replace(" ", "").upper())
    if not mm or int(mm.group(2)) != ln.row or int(mm.group(4)) != ln.row:
        return None, "Valor esperado indeterminável: a fórmula esperada não é uma razão simples da própria linha."
    por_coluna = {col: campo for campo, col in med.colunas.items()}
    num, den = (ln.recalc.get(por_coluna.get(mm.group(g))) for g in (1, 3))
    if num is None or den is None:
        return None, "Valor esperado indeterminável: um dos operandos não possui recálculo confiável."
    if den == 0:
        return None, "Valor esperado indeterminável: o divisor da fórmula é zero."
    return round(num / den, 4), "Indicador percentual: não gera diferença financeira."


def _preencher_recomendacao(o: Ocorrencia) -> None:
    """Troca o marcador deixado pelas regras quando o valor esperado só ficou conhecido após o recálculo."""
    if "(ver evidência)" not in (o.sugestao or ""):
        return
    if o.valor_esperado is None:
        texto = "indeterminável"
    elif o.campo in CAMPOS_PERCENTUAL:
        texto = f"{o.valor_esperado:.2%}".replace(".", ",")
    else:
        texto = f"{o.valor_esperado:.2f}"
    o.sugestao = o.sugestao.replace("(ver evidência)", texto)


def _consolidar_mesma_celula(occs: list[Ocorrencia]) -> list[Ocorrencia]:
    """Unifica ocorrências primárias redundantes na mesma `(medicao, aba, celula)`."""
    por_celula: dict[tuple[str, str, str], list[Ocorrencia]] = defaultdict(list)
    mantidas: list[Ocorrencia] = []
    for o in occs:
        if o.causa == "primaria" and o.celula and o.aba == C.MAIN_SHEET:
            por_celula[(o.medicao, o.aba, o.celula)].append(o)
        else:
            mantidas.append(o)

    mapa_ids: dict[str, str] = {}
    for chave, grupo in por_celula.items():
        if len(grupo) == 1:
            mantidas.append(grupo[0])
            continue
        grupo.sort(key=lambda x: (PRIORIDADE_UNIFICACAO.get(x.regra, 9), x.id))
        principal = grupo[0]
        resto = []
        for sec in grupo[1:]:
            pode_absorver = (
                sec.regra in _REGRAS_ABSORVIDAS
                and principal.regra in (
                    "agregação_incompleta",
                    "fórmula_ausente_ou_divergente",
                    "folha_com_somatório",
                    "total_sem_fórmula",
                    "acumulado_anterior_descontinuo",
                )
                and (principal.classe == "comprovado" or sec.regra == "entrada_ausente")
            )
            if not pode_absorver:
                resto.append(sec)
                continue
            mapa_ids[sec.id] = principal.id
            if sec.valor_original is not None:
                principal.valor_original = sec.valor_original
            if sec.valor_referencia_local is not None:
                principal.valor_referencia_local = sec.valor_referencia_local
            if sec.valor_esperado is not None:
                principal.valor_esperado = sec.valor_esperado
            if sec.diferenca is not None:
                principal.diferenca = sec.diferenca
            if not principal.campo and sec.campo:
                principal.campo = sec.campo
            if not principal.formula_esperada and sec.formula_esperada:
                principal.formula_esperada = sec.formula_esperada
            if sec.motivo_formula_ou_valor and not principal.motivo_formula_ou_valor:
                principal.motivo_formula_ou_valor = sec.motivo_formula_ou_valor
            if sec.por_que_aconteceu and sec.valor_esperado is not None:
                principal.por_que_aconteceu = (
                    f"{principal.por_que_aconteceu.rstrip('.')} — {sec.por_que_aconteceu}"
                )
            if principal.valor_esperado is not None:
                r_p = catalog.get(principal.regra)
                principal.sugestao = r_p.sugestao.format_map(
                    rules._Safe(celula=principal.celula, esperado=f"{principal.valor_esperado:.2f}")
                )
            for ref in sec.referencias:
                if ref not in principal.referencias:
                    principal.referencias.append(ref)
        mantidas.append(principal)
        mantidas.extend(resto)

    if mapa_ids:
        def resolver(oid: str) -> str:
            vistos = set()
            while oid in mapa_ids and oid not in vistos:
                vistos.add(oid)
                oid = mapa_ids[oid]
            return oid

        for o in mantidas:
            if o.causa == "cascata" and o.causa_raiz_id:
                novos = sorted({resolver(x) for x in o.causa_raiz_id.split(",") if x})
                o.causa_raiz_id = ",".join(novos)

    return mantidas


def _reconciliar_abas_auxiliares(
    fontes_por_id: dict[str, C.Med],
    meds: list[Medicao],
    occs: list[Ocorrencia],
) -> list[Ocorrencia]:
    """Rastreia cascatas cruzadas em `03-CONTROLE FINANCEIRO` e `CFF` (ou abas de cronograma)."""
    extras: list[Ocorrencia] = []
    prim_por_med: dict[str, list[Ocorrencia]] = defaultdict(list)
    for o in occs:
        if o.causa == "primaria" and o.classe == "comprovado":
            prim_por_med[o.medicao].append(o)

    meds_ord = sorted(meds, key=lambda x: x.numero)
    ant_map: dict[str, Medicao] = {}
    for idx, md in enumerate(meds_ord):
        if idx > 0 and meds_ord[idx - 1].obra_id == md.obra_id and md.numero == meds_ord[idx - 1].numero + 1:
            ant_map[md.id] = meds_ord[idx - 1]

    ja_existe = {(o.medicao, o.aba, o.celula, o.regra) for o in occs}

    for med in meds_ord:
        m = fontes_por_id.get(med.id)
        tot = med.total
        if m is None or tot is None:
            continue
        tol_g = PARAMETROS["tolerancia_grupo"]

        # 1) 03-CONTROLE FINANCEIRO (I_last e J_last com fórmulas válidas mas alimentadas por erros no Resumo)
        if C.FIN_SHEET in m.wb.sheetnames and m.total_row:
            ws, frows = rules.fin_rows(m)
            wsv = m.wv[C.FIN_SHEET]
            if frows:
                last = frows[-1]
                prev_r = frows[-2] if len(frows) >= 2 else None
                i_last = C.num(wsv[f"I{last}"].value)
                j_last = C.num(wsv[f"J{last}"].value)
                n_rec = tot.recalc.get("val_med")
                l_rec = tot.recalc.get("val_ac")
                l_st = tot.armazenado.get("val_ac") or 0.0

                raizes_med = [
                    o.id
                    for o in prim_por_med[med.id]
                    if o.aba == C.MAIN_SHEET and o.campo == "val_med" and abs(o.diferenca or 0.0) > 0.005
                ]
                f_i = ws[f"I{last}"].value
                if (
                    i_last is not None
                    and n_rec is not None
                    and abs(i_last - n_rec) > tol_g
                    and raizes_med
                    and (med.id, C.FIN_SHEET, f"I{last}", "controle_vs_resumo") not in ja_existe
                ):
                    r_c = catalog.get("controle_vs_resumo")
                    cel_i = f"I{last}"
                    extras.append(
                        Ocorrencia(
                            medicao=med.id,
                            obra_id=med.obra_id,
                            aba=C.FIN_SHEET,
                            celula=cel_i,
                            codigo_item=str(ws[f"C{last}"].value or ""),
                            regra=r_c.id,
                            classe=r_c.classe,
                            severidade="media",
                            descricao=f"Valor da medição em {cel_i} herda divergência de {i_last - n_rec:.2f} do resumo",
                            evidencia=f"controle={i_last:.2f} | resumo_recalculado={n_rec:.2f}",
                            campo="val_med",
                            valor_original=i_last,
                            valor_referencia_local=tot.armazenado.get("val_med"),
                            valor_esperado=n_rec,
                            diferenca=i_last - n_rec,
                            sugestao=f"A fórmula em {cel_i} está correta; revisar as causas raiz no resumo para atingir {n_rec:.2f}.",
                            causa="cascata",
                            causa_raiz_id=",".join(sorted(set(raizes_med))),
                            id=ocorrencia_id(med.id, r_c.id, C.FIN_SHEET, cel_i, "val_med"),
                            versao_regra=r_c.versao,
                            formula_original=str(f_i or ""),
                            formula_esperada=str(f_i or ""),
                            por_que_aconteceu=(
                                f"A fórmula de {cel_i} ({f_i}) está correta e vinculada ao total do resumo, "
                                f"mas recebe {i_last:.2f} em vez de {n_rec:.2f} por cascata da aba Resumo Medição."
                            ),
                            motivo_formula_ou_valor="A fórmula original está correta; o problema está nos valores dependentes no resumo.",
                        )
                    )

                f_j = ws[f"J{last}"].value
                j_ok = rules._j_acum_formula_valida(f_j, last, frows[0], prev_r)
                if (
                    j_ok
                    and j_last is not None
                    and l_rec is not None
                    and (abs(j_last - l_rec) > tol_g or abs(j_last - l_st) > tol_g)
                    and (med.id, C.FIN_SHEET, f"J{last}", "acumulado_controle_vs_resumo") not in ja_existe
                ):
                    raizes_ac = [
                        o.id
                        for o in prim_por_med[med.id]
                        if o.aba == C.MAIN_SHEET
                        and o.campo in ("val_med", "val_ac", "val_ant")
                        and abs(o.diferenca or 0.0) > 0.005
                    ]
                    ant = ant_map.get(med.id)
                    if ant is not None:
                        raizes_ac.extend(
                            o.id
                            for o in prim_por_med[ant.id]
                            if o.aba == C.MAIN_SHEET and o.campo == "val_med" and abs(o.diferenca or 0.0) > 0.005
                        )
                    if raizes_ac:
                        r_ac = catalog.get("acumulado_controle_vs_resumo")
                        cel_j = f"J{last}"
                        extras.append(
                            Ocorrencia(
                                medicao=med.id,
                                obra_id=med.obra_id,
                                aba=C.FIN_SHEET,
                                celula=cel_j,
                                codigo_item=str(ws[f"C{last}"].value or ""),
                                regra=r_ac.id,
                                classe=r_ac.classe,
                                severidade="media",
                                descricao=(
                                    f"Acumulado em {cel_j} ({j_last:.2f}) diverge do resumo armazenado ({l_st:.2f}) "
                                    f"e do acumulado recalculado ({l_rec:.2f})"
                                ),
                                evidencia=(
                                    f"controle={j_last:.2f} | resumo_armazenado={l_st:.2f} | "
                                    f"resumo_recalculado={l_rec:.2f}"
                                ),
                                campo="val_ac",
                                valor_original=j_last,
                                valor_referencia_local=l_st,
                                valor_esperado=l_rec,
                                diferenca=j_last - l_rec,
                                sugestao=(
                                    f"Manter a fórmula {f_j} em {cel_j}; revisar as causas primárias no resumo "
                                    + ("e o histórico de I13 " if prev_r else "")
                                    + f"para convergir a {l_rec:.2f}."
                                ),
                                causa="cascata",
                                causa_raiz_id=",".join(sorted(set(raizes_ac))),
                                id=ocorrencia_id(med.id, r_ac.id, C.FIN_SHEET, cel_j, "val_ac"),
                                versao_regra=r_ac.versao,
                                formula_original=str(f_j or ""),
                                formula_esperada=str(f_j or ""),
                                por_que_aconteceu=(
                                    f"A fórmula {f_j} em {cel_j} está correta, mas soma valores medidos com erro "
                                    f"({j_last:.2f} vs {l_rec:.2f} real) e contrasta com L{m.total_row} ({l_st:.2f}) "
                                    f"por falhas de fórmula/transporte no resumo."
                                ),
                                motivo_formula_ou_valor="A fórmula original está correta; o problema decorre das células dependentes.",
                            )
                        )

        # 2) CFF (ou qualquer aba visível de cronograma que referencie o Resumo Medição)
        row_to_item = {ln.row: ln for ln in med.linhas.values()}
        rev_cols = {v: k for k, v in med.colunas.items()}
        for ws in m.wb.worksheets:
            if ws.sheet_state != "visible" or ws.title in (C.MAIN_SHEET, C.FIN_SHEET):
                continue
            wsv = m.wv[ws.title]
            links_afetados = []
            raizes_cff = set()
            dif_total_cff = 0.0
            for row in ws.iter_rows():
                for cell in row:
                    fv = cell.value
                    if not isinstance(fv, str) or not fv.startswith("="):
                        continue
                    mm = rules.LINK.match(fv)
                    if not mm:
                        continue
                    ext, sh_t, col_t, r_t = mm.groups()
                    if ext or sh_t != C.MAIN_SHEET:
                        continue
                    ln_t = row_to_item.get(int(r_t))
                    cp_t = rev_cols.get(col_t)
                    if ln_t is None or cp_t is None:
                        continue
                    v_cell = C.num(wsv[cell.coordinate].value)
                    v_rec = ln_t.recalc.get(cp_t)
                    if v_cell is not None and v_rec is not None and abs(v_cell - v_rec) > tol_g:
                        links_afetados.append((cell.coordinate, fv, v_cell, v_rec, ln_t.codigo, cp_t))
                        dif_total_cff += (v_cell - v_rec)
                        for op in prim_por_med[med.id]:
                            if op.aba == C.MAIN_SHEET and op.campo == cp_t and (
                                op.codigo_item == ln_t.codigo or _eh_ancestral(med, ln_t.codigo, op.codigo_item)
                            ):
                                raizes_cff.add(op.id)
            # Verifica também se meses anteriores colados no CFF carregam erro da medição anterior
            ant = ant_map.get(med.id)
            if ant is not None and links_afetados:
                for op_ant in prim_por_med[ant.id]:
                    if op_ant.aba == C.MAIN_SHEET and op_ant.campo == "val_med" and abs(op_ant.diferenca or 0.0) > 0.005:
                        # Confere se o valor armazenado do lote na medição anterior aparece colado na mesma linha do CFF
                        for coord_f, _, _, _, cod_lote, _ in list(links_afetados):
                            r_cff = int(re.search(r"\d+", coord_f).group(0))
                            ln_ant = ant.linhas.get(cod_lote)
                            if ln_ant is None:
                                continue
                            st_ant = ln_ant.armazenado.get("val_med")
                            rec_ant = ln_ant.recalc.get("val_med")
                            if st_ant is None or rec_ant is None or abs(st_ant - rec_ant) <= tol_g:
                                continue
                            for c_idx in range(1, ws.max_column + 1):
                                c_obj = ws.cell(r_cff, c_idx)
                                if not C.is_formula(c_obj.value) and C.num(c_obj.value) is not None:
                                    if abs(C.num(c_obj.value) - st_ant) <= 0.02:
                                        raizes_cff.add(op_ant.id)
                                        dif_total_cff += (C.num(c_obj.value) - rec_ant)
                                        links_afetados.append(
                                            (c_obj.coordinate, str(c_obj.value), C.num(c_obj.value), rec_ant, cod_lote, "val_med")
                                        )
            if links_afetados and raizes_cff:
                r_cff_rule = catalog.get("divergência_cronograma_resumo")
                cel0, f0, v0, vr0, cod0, cp0 = links_afetados[0]
                o_cff = Ocorrencia(
                    medicao=med.id,
                    obra_id=med.obra_id,
                    aba=ws.title,
                    celula=cel0,
                    codigo_item=cod0,
                    regra=r_cff_rule.id,
                    classe=r_cff_rule.classe,
                    severidade=r_cff_rule.severidade,
                    descricao=(
                        f"Cronograma {ws.title} herda divergência acumulada de {dif_total_cff:.2f} "
                        f"a partir do resumo da medição (ex.: {cel0})"
                    ),
                    evidencia="; ".join(f"{c}: {va:.2f} vs {ve:.2f}" for c, _, va, ve, _, _ in links_afetados[:4]),
                    campo=cp0,
                    valor_original=round(sum(x[2] for x in links_afetados), 2),
                    valor_referencia_local=round(sum(x[2] for x in links_afetados), 2),
                    valor_esperado=round(sum(x[3] for x in links_afetados), 2),
                    diferenca=round(dif_total_cff, 2),
                    sugestao=r_cff_rule.sugestao.format(
                        celula=cel0, esperado=f"{sum(x[3] for x in links_afetados):.2f}"
                    ),
                    causa="cascata",
                    causa_raiz_id=",".join(sorted(raizes_cff)),
                    id=ocorrencia_id(med.id, r_cff_rule.id, ws.title, cel0, cp0),
                    versao_regra=r_cff_rule.versao,
                    formula_original=f0,
                    formula_esperada=f0,
                    por_que_aconteceu=(
                        f"A aba {ws.title} lê os totais de lotes do Resumo Medição ({', '.join(x[0] for x in links_afetados)}), "
                        f"propagando a diferença de {dif_total_cff:.2f} para os totais mensais e acumulados do cronograma."
                    ),
                    motivo_formula_ou_valor="A fórmula de vínculo do cronograma está correta; a diferença vem do resumo.",
                )
                o_cff.referencias = [(med.id, ws.title, x[0], "contexto") for x in links_afetados[1:]]
                extras.append(o_cff)

    return extras


def finalizar(occs: list[Ocorrencia], contratos: dict[str, float], meds: list[Medicao] | None = None) -> list[Ocorrencia]:
    """Calcula severidade, deduplica impacto financeiro sem sobreposição, popula dependentes e ordena."""
    med_por_id = {m.id: m for m in (meds or [])}

    for o in occs:
        r = catalog.get(o.regra)
        if o.causa == "primaria" and o.classe == "comprovado" and o.diferenca is not None:
            contrato = contratos.get(o.medicao, 0.0)
            if r.categoria == "aritmetica":
                o.severidade = severidade_por_impacto(o.diferenca, contrato, r.severidade)
            elif contrato and abs(o.diferenca) / contrato >= PARAMETROS["severidade_por_impacto"]["critica"]:
                o.severidade = "critica"

    # 1) No máximo uma candidata a impacto por (medição, aba, célula)
    grupos: dict[tuple, list[Ocorrencia]] = {}
    for o in occs:
        o.contabiliza_impacto = False
        if (
            o.causa == "primaria"
            and o.classe == "comprovado"
            and o.diferenca not in (None, 0)
            and abs(o.diferenca) > 0.005
        ):
            grupos.setdefault((o.medicao, o.aba, o.celula), []).append(o)

    candidatas: list[Ocorrencia] = []
    for g in grupos.values():
        g.sort(key=lambda o: PRIORIDADE_IMPACTO.get(catalog.get(o.regra).categoria, 9))
        candidatas.append(g[0])

    # 2) Evita dupla contagem quando uma primária ancestral/consolidada na mesma medição já engloba outra
    por_med: dict[str, list[Ocorrencia]] = defaultdict(list)
    for c in candidatas:
        por_med[c.medicao].append(c)

    for mid, lista in por_med.items():
        med = med_por_id.get(mid)
        for o1 in lista:
            englobada_por = None
            if med is not None and o1.aba == C.MAIN_SHEET and o1.codigo_item in med.linhas:
                for o2 in lista:
                    if o1 is o2 or o2.aba != C.MAIN_SHEET or o2.codigo_item not in med.linhas:
                        continue
                    if (o1.diferenca or 0.0) * (o2.diferenca or 0.0) <= 0:
                        continue
                    # Ancestral estrito na mesma coluna (ex.: M6:M10 -> M5; L91 -> L90 -> L131)
                    if o1.campo == o2.campo and _eh_ancestral(med, o2.codigo_item, o1.codigo_item):
                        englobada_por = o2
                        break
                    # Mesmo item ou ancestral em val_ac englobando val_ant/val_med (ex.: M91 -> L91; N5 -> L5/L131)
                    if o1.campo in ("val_ant", "val_med") and o2.campo == "val_ac" and (
                        o1.codigo_item == o2.codigo_item or _eh_ancestral(med, o2.codigo_item, o1.codigo_item)
                    ):
                        englobada_por = o2
                        break
            if englobada_por is not None:
                o1.contabiliza_impacto = False
                nota = f"Impacto financeiro consolidado em {englobada_por.celula} para evitar dupla contagem."
                if nota not in (o1.motivo_formula_ou_valor or ""):
                    o1.motivo_formula_ou_valor = (
                        f"{o1.motivo_formula_ou_valor.rstrip('.')} · {nota}"
                        if o1.motivo_formula_ou_valor
                        else nota
                    )
            else:
                o1.contabiliza_impacto = True

    # Ordena e garante IDs únicos
    occs.sort(key=lambda o: (o.medicao, SEV_ORDEM.get(o.severidade, 9), o.regra, o.aba, _chave_celula(o.celula), o.id))
    vistos: dict[str, int] = {}
    for o in occs:
        n = vistos.get(o.id, 0)
        vistos[o.id] = n + 1
        if n:
            o.id = f"{o.id}-{n + 1}"

    # Preenche células dependentes afetadas a partir das cascatas reais e vínculos entre medições
    por_id = {o.id: o for o in occs}
    deps: dict[str, list[str]] = defaultdict(list)
    for o in occs:
        if o.causa == "cascata" and o.causa_raiz_id:
            alvo_txt = f"{o.medicao} · {o.aba}!{o.celula}" if o.celula else f"{o.medicao} · {o.aba}"
            for rid in o.causa_raiz_id.split(","):
                if rid in por_id and alvo_txt not in deps[rid]:
                    deps[rid].append(alvo_txt)
        for ref_med, ref_aba, ref_cel, papel in o.referencias:
            if papel == "anterior":
                for op in occs:
                    if op.medicao == ref_med and op.aba == ref_aba and op.celula == ref_cel:
                        alvo_txt = f"{o.medicao} · {o.aba}!{o.celula}"
                        if alvo_txt not in deps[op.id]:
                            deps[op.id].append(alvo_txt)
    for oid, lista_d in deps.items():
        if not por_id[oid].celulas_dependentes:
            por_id[oid].celulas_dependentes = "; ".join(lista_d[:12]) + (
                f" (+{len(lista_d) - 12})" if len(lista_d) > 12 else ""
            )

    return occs


def audit(path, obra_id: str = "OBRA-1") -> Resultado:
    fonte = C.load(Path(path))
    return audit_medicoes([fonte], obra_id)


def audit_batch(paths, obra_id: str = "OBRA-1") -> Resultado:
    return audit_medicoes((C.load(p) for p in sorted(Path(x) for x in paths)), obra_id)


def audit_medicoes(fontes, obra_id: str = "OBRA-1") -> Resultado:
    """Executa auditoria completa sobre uma ou mais fontes (Excel ou Bronze reconstruída)."""
    lista_fontes = list(fontes)
    pares = [(f, build.construir(f, obra_id)) for f in lista_fontes]
    pares.sort(key=lambda par: par[1].numero)

    meds = [md for _, md in pares]
    fontes_por_id = {md.id: f for f, md in pares}

    # 1) Recálculo sequencial inicial para alimentar as regras entre medições
    for idx, md in enumerate(meds):
        ant = (
            meds[idx - 1]
            if idx > 0 and meds[idx - 1].obra_id == md.obra_id and md.numero == meds[idx - 1].numero + 1
            else None
        )
        recalc.calcular_valores(md, anterior=ant)

    # 2) Regras entre medições consecutivas (ex.: acumulado_anterior_descontinuo)
    occs_entre = compare.comparar_todas(meds)
    prim_entre_por_med: dict[str, dict[tuple[str, str], str]] = defaultdict(dict)
    for o in occs_entre:
        o.obra_id = obra_id
        if o.causa == "primaria" and o.classe == "comprovado" and o.codigo_item and o.campo:
            prim_entre_por_med[o.medicao][(o.codigo_item, o.campo)] = o.id

    # 3) Detectores estruturais/fórmulas + recálculo e cascatas intra/inter-medição
    occs: list[Ocorrencia] = list(occs_entre)
    for idx, (fonte, md) in enumerate(pares):
        ant = (
            meds[idx - 1]
            if idx > 0 and meds[idx - 1].obra_id == md.obra_id and md.numero == meds[idx - 1].numero + 1
            else None
        )
        o_rules = list(rules.run_all(fonte)[0])
        o_recalc = recalc.detectar(md, anterior=ant, primarias_externas=prim_entre_por_med.get(md.id))
        for o in o_rules + o_recalc:
            o.obra_id = obra_id
        occs.extend(o_rules)
        occs.extend(o_recalc)

    # 4) Consolidação de duplicatas na mesma célula + complemento de valores recalculados + reconciliação auxiliar
    occs = _consolidar_mesma_celula(occs)
    med_map = {md.id: md for md in meds}
    for o in occs:
        if o.aba == C.MAIN_SHEET and o.medicao in med_map and o.codigo_item in med_map[o.medicao].linhas and o.campo:
            ln = med_map[o.medicao].linhas[o.codigo_item]
            if o.campo in recalc.CAMPOS_CALC:
                if o.valor_original is None:
                    o.valor_original = ln.armazenado.get(o.campo) or 0.0
                if o.valor_referencia_local is None:
                    o.valor_referencia_local = ln.local.get(o.campo)
                if o.valor_esperado is None and ln.recalc.get(o.campo) is not None:
                    o.valor_esperado = ln.recalc.get(o.campo)
                if o.diferenca is None and o.valor_esperado is not None:
                    o.diferenca = (o.valor_original or 0.0) - o.valor_esperado
            elif o.campo in CAMPOS_PERCENTUAL and o.causa == "primaria" and o.valor_esperado is None:
                o.valor_esperado, motivo = _percentual_esperado(med_map[o.medicao], ln, o.formula_esperada)
                o.motivo_formula_ou_valor = " · ".join(x for x in (o.motivo_formula_ou_valor, motivo) if x)
    for o in occs:
        _preencher_recomendacao(o)
    occs.extend(_reconciliar_abas_auxiliares(fontes_por_id, meds, occs))
    contratos = {m.id: m.contrato_total() for m in meds}
    return Resultado(meds, finalizar(occs, contratos, meds))
