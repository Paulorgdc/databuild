"""Detectores estruturais, de fórmula, de referência e de controle financeiro.

Princípios:
* nenhum endereço fixo de célula: toda estrutura é descoberta pelos cabeçalhos,
  pela presença de unidade e pelos códigos hierárquicos dos itens;
* cada ocorrência registra localização, problema, por que aconteceu, fórmula original
  e fórmula esperada derivada da estrutura real quando determinável;
* marcações visuais em vermelho nas planilhas nunca são usadas para detectar erros.
"""
from __future__ import annotations

import collections
import re

import catalog
import reader as C
from catalog import PARAMETROS
from model import Ocorrencia, ocorrencia_id

TOL = PARAMETROS["tolerancia_item"]
TOL_GROUP = PARAMETROS["tolerancia_grupo"]
DOM = PARAMETROS["limiar_dominante"]

AGG_RANGE = re.compile(r"^=(SUM|SUBTOTAL)\((?:9,)?\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?\)$", re.I)
REF_SUM = re.compile(r"^=\$?[A-Z]+\$?\d+(?:\+\$?[A-Z]+\$?\d+)*$", re.I)
REF_ONE = re.compile(r"\$?([A-Z]+)\$?(\d+)", re.I)
LITERAL = re.compile(r"(?<![A-Z$\d.])(\d+(?:\.\d+)?%?)(?![\d(A-Z])")
MED_ROW = re.compile(r"^\s*\d+\s*\S*\s*medi", re.I)
LINK = re.compile(r"^='?(\[\d+\])?([^'!]+)'?!\$?([A-Z]+)\$?(\d+)$")


class _Safe(dict):
    def __missing__(self, k):
        return "(ver evidência)"


def Finding(
    arquivo,
    aba,
    celula,
    codigo_item,
    regra,
    classe,
    severidade,
    descricao,
    evidencia="",
    impacto=None,
    causa="",
    campo="",
    esperado=None,
    original=None,
    ref_local=None,
    formula_original="",
    formula_esperada="",
    por_que="",
    motivo="",
):
    """Cria uma Ocorrencia a partir do catálogo versionado."""
    r = catalog.get(regra)
    cls = classe if regra == "fórmula_ausente_ou_divergente" else r.classe
    sug = r.sugestao.format_map(
        _Safe(
            celula=celula,
            esperado=("{:.2f}".format(esperado) if esperado is not None else "(ver evidência)"),
        )
    )
    return Ocorrencia(
        medicao=arquivo,
        aba=aba,
        celula=celula,
        codigo_item=codigo_item,
        regra=regra,
        classe=cls,
        severidade=severidade or r.severidade,
        descricao=descricao,
        evidencia=evidencia,
        campo=campo,
        valor_original=original,
        valor_referencia_local=ref_local,
        valor_esperado=esperado,
        diferenca=impacto,
        sugestao=sug,
        causa="cascata" if causa == "cascata" else "primaria",
        id=ocorrencia_id(arquivo, regra, aba, celula, campo),
        versao_regra=r.versao,
        formula_original=formula_original,
        formula_esperada=formula_esperada,
        por_que_aconteceu=por_que or descricao,
        motivo_formula_ou_valor=motivo,
    )


# ---------------------------------------------------------------- geometria
def classify_rows(m: C.Med):
    """folha = linha de item com unidade; seção = grupo seguido de folha; lote = grupo seguido de grupo."""
    ucol = m.cols.get("unid", "E")
    ordered = sorted(m.items.values(), key=lambda i: i.row)
    kind = {}
    for it in ordered:
        unit = m.f(f"{ucol}{it.row}")
        kind[it.row] = "folha" if unit not in (None, "") else "grupo"
    for idx, it in enumerate(ordered):
        if kind[it.row] != "grupo":
            continue
        nxt = ordered[idx + 1] if idx + 1 < len(ordered) else None
        kind[it.row] = "secao" if (nxt and kind[nxt.row] == "folha") else "lote"
    leaves_of: dict[int, list[int]] = {}
    sections_of: dict[int, list[int]] = {}
    cur_lote = None
    cur_sec = None
    for it in ordered:
        k = kind[it.row]
        if k == "lote":
            cur_lote, cur_sec = it.row, None
            sections_of[cur_lote] = []
            leaves_of[cur_lote] = []
        elif k == "secao":
            cur_sec = it.row
            leaves_of[cur_sec] = []
            if cur_lote is not None:
                sections_of[cur_lote].append(cur_sec)
        else:
            if cur_sec is not None:
                leaves_of[cur_sec].append(it.row)
            if cur_lote is not None:
                leaves_of[cur_lote].append(it.row)
    lotes = [r for r, k in kind.items() if k == "lote"]
    return kind, leaves_of, sections_of, lotes


def code_at(m: C.Med, row: int) -> str:
    if m.total_row and row == m.total_row:
        return "TOTAL"
    v = m.f(f"{m.cols.get('item', 'A')}{row}")
    return str(v) if v is not None else ""


def val(m: C.Med, col: str, row: int) -> float:
    return C.num(m.v(f"{col}{row}")) or 0.0


def agg_rows(formula, col):
    """Linhas somadas por uma fórmula agregadora; None se não reconhecida."""
    if not C.is_formula(formula):
        return None
    f = formula.replace(" ", "")
    mm = AGG_RANGE.match(f)
    if mm:
        c1, r1, c2, r2 = mm.group(2).upper(), int(mm.group(3)), mm.group(4), mm.group(5)
        if c2 is None:
            return {r1}, c1
        return set(range(r1, int(r2) + 1)), c1
    if REF_SUM.match(f):
        refs = REF_ONE.findall(f)
        cols = {c.upper() for c, _ in refs}
        if len(cols) == 1:
            return {int(r) for _, r in refs}, cols.pop()
    return None


def _is_subtotal(f) -> bool:
    return isinstance(f, str) and f.replace(" ", "").upper().startswith("=SUBTOTAL(")


def _formula_soma_esperada(f_atual: str | None, col: str, kind_row: str, direct_rows: list[int], leaf_rows: list[int]) -> str:
    direct = sorted(direct_rows)
    leaves = sorted(leaf_rows)
    if _is_subtotal(f_atual) or (f_atual is None and kind_row == "secao"):
        if not leaves:
            return ""
        return f"=SUBTOTAL(9,{col}{leaves[0]})" if len(leaves) == 1 else f"=SUBTOTAL(9,{col}{leaves[0]}:{col}{leaves[-1]})"
    if not direct:
        return ""
    if len(direct) > 1 and direct == list(range(direct[0], direct[-1] + 1)):
        return f"=SUM({col}{direct[0]}:{col}{direct[-1]})"
    return "=" + "+".join(f"{col}{r}" for r in direct)


# ---------------------------------------------------------------- detectores
def d_error_tokens(m: C.Med):
    for ws in m.wb.worksheets:
        wsv = m.wv[ws.title]
        hidden = ws.sheet_state != "visible"
        n_f = n_v = 0
        first = None
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if v is None:
                    continue
                bad_f = C.is_formula(v) and any(t in v.upper() for t in C.ERROR_TOKENS)
                cv = wsv[c.coordinate].value
                bad_v = isinstance(cv, str) and cv.strip().upper() in C.ERROR_TOKENS
                if not (bad_f or bad_v):
                    continue
                if hidden:
                    n_f += bad_f
                    n_v += bad_v
                    first = first or c.coordinate
                    continue
                yield Finding(
                    m.label,
                    ws.title,
                    c.coordinate,
                    "",
                    "erro_de_fórmula",
                    "comprovado",
                    "alta",
                    "Fórmula ou valor armazenado apresenta erro nativo do Excel",
                    f"fórmula={str(v)[:60]} | valor={str(cv)[:20]}",
                    formula_original=str(v) if C.is_formula(v) else "",
                    por_que=f"A célula {c.coordinate} na aba {ws.title} contém referência ou expressão inválida ({str(v)[:60]}).",
                    motivo="A fórmula esperada depende da referência original que foi removida ou corrompida.",
                )
        if hidden and (n_f or n_v):
            yield Finding(
                m.label,
                ws.title,
                first or "A1",
                "",
                "erro_em_aba_oculta",
                "suspeita",
                "baixa",
                "Aba oculta contém erros nativos do Excel",
                f"{n_f} fórmulas e {n_v} valores com erro",
                por_que=f"A aba oculta {ws.title} preserva {n_f} fórmulas e {n_v} valores com erro.",
                motivo="Não afeta os totais oficiais desde que nenhuma aba visível dependa desta aba oculta.",
            )


def d_hidden_dependencies(m: C.Med):
    hidden = [ws.title for ws in m.wb.worksheets if ws.sheet_state != "visible"]
    for ws in m.wb.worksheets:
        if ws.title in hidden:
            continue
        for row in ws.iter_rows():
            for c in row:
                if C.is_formula(c.value):
                    if any(f"'{h}'!" in c.value or f"{h}!" in c.value for h in hidden):
                        yield Finding(
                            m.label,
                            ws.title,
                            c.coordinate,
                            "",
                            "dependência_de_aba_oculta",
                            "suspeita",
                            "media",
                            "Fórmula em aba visível busca valor em aba oculta",
                            c.value[:70],
                            formula_original=c.value,
                            por_que=f"A fórmula em {c.coordinate} depende de uma aba oculta não visível na conferência padrão.",
                        )
                    if re.search(r"\[\d+\]", c.value) and ws.title != C.FIN_SHEET:
                        yield Finding(
                            m.label,
                            ws.title,
                            c.coordinate,
                            "",
                            "vínculo_externo",
                            "suspeita",
                            "media",
                            "Fórmula aponta para arquivo externo fora desta medição",
                            c.value[:70],
                            formula_original=c.value,
                            por_que=f"A célula {c.coordinate} referencia outro arquivo externo ({c.value[:70]}).",
                        )


def d_aggregation(m: C.Med, kind, leaves_of, sections_of, lotes):
    """Cobertura direta dos somatórios (SUM / lista de referências / SUBTOTAL)."""
    cols = m.cols
    rev_cols = {v: k for k, v in cols.items()}
    money_cols = [cols[k] for k in ("valor_contrato", "val_ant", "val_med", "val_ac", "saldo") if k in cols]
    ratio_cols = [cols[k] for k in ("qtd_ac", "qtd_ant") if k in cols]
    exp_direct, exp_leaves = {}, {}
    for r, k in kind.items():
        if k == "secao":
            exp_direct[r] = set(leaves_of[r])
            exp_leaves[r] = set(leaves_of[r])
        elif k == "lote":
            exp_direct[r] = set(sections_of[r])
            exp_leaves[r] = set(leaves_of[r])
    if m.total_row:
        exp_direct[m.total_row] = set(lotes)
        exp_leaves[m.total_row] = {r for r, k in kind.items() if k == "folha"}

    ratio_hits = collections.defaultdict(list)
    ratio_short = collections.defaultdict(list)
    for row in sorted(exp_direct):
        k_row = "total" if row == m.total_row else kind.get(row, "secao")
        for col in money_cols + ratio_cols:
            f = m.f(f"{col}{row}")
            parsed = agg_rows(f, col)
            if parsed is None:
                continue
            got, src_col = parsed
            campo = rev_cols.get(col, "")
            if col in ratio_cols:
                ratio_hits[col].append((row, f))
                if _is_subtotal(f):
                    miss_r = sorted(exp_leaves[row] - {r for r in got if kind.get(r) == "folha"})
                else:
                    miss_r = sorted(exp_direct[row] - got)
                if miss_r:
                    ratio_short[col].append(f"{col}{row} omite linhas {miss_r}")
                continue

            f_esp = _formula_soma_esperada(f, col, k_row, list(exp_direct[row]), list(exp_leaves[row]))
            if src_col != col:
                yield Finding(
                    m.label,
                    m.ws.title,
                    f"{col}{row}",
                    code_at(m, row),
                    "agregação_coluna_trocada",
                    "comprovado",
                    "alta",
                    f"Fórmula agregadora em {col}{row} soma a coluna {src_col} em vez de {col}",
                    f,
                    campo=campo,
                    formula_original=f,
                    formula_esperada=f_esp,
                    por_que=f"A expressão {f} em {col}{row} referencia células da coluna {src_col}, misturando grandezas distintas.",
                )
                continue

            if _is_subtotal(f):
                leaf_cov = {r for r in got if kind.get(r) == "folha"}
                dup = sorted(
                    r for r in got if kind.get(r) in ("secao", "lote") and not _is_subtotal(m.f(f"{col}{r}"))
                )
                miss = sorted(exp_leaves[row] - leaf_cov)
                extra = sorted(leaf_cov - exp_leaves[row])
            else:
                miss = sorted(exp_direct[row] - got)
                extra = sorted(r for r in got - exp_direct[row] if r in kind)
                dup = []

            if miss or extra or dup:
                v_orig = C.num(m.v(f"{col}{row}"))
                alvo_rows = exp_leaves[row] if _is_subtotal(f) else exp_direct[row]
                tem_cache = any(C.num(m.v(f"{col}{r}")) is not None for r in alvo_rows)
                soma_esp = round(sum(val(m, col, r) for r in alvo_rows), 2) if (v_orig is not None or tem_cache) else None
                dif = round((v_orig or 0.0) - soma_esp, 2) if (v_orig is not None and soma_esp is not None) else None
                omitidos_txt = ", ".join(f"{code_at(m, r)} (linha {r})" for r in miss) or "nenhum"
                por_que = (
                    f"O grupo {code_at(m, row)} abrange {len(alvo_rows)} itens subordinados, mas a fórmula {f} "
                    f"em {col}{row} deixou fora: {omitidos_txt}"
                    + (f"; itens indevidos: {extra}" if extra else "")
                    + (f"; subtotais duplicados: {dup}" if dup else "")
                    + "."
                )
                yield Finding(
                    m.label,
                    m.ws.title,
                    f"{col}{row}",
                    code_at(m, row),
                    "agregação_incompleta",
                    "comprovado",
                    "alta",
                    f"Somatório de {code_at(m, row)} não abrange todos os itens subordinados "
                    f"(omitidos: {[code_at(m, r) or r for r in miss]})",
                    f"{f} ; esperado {len(alvo_rows)} itens -> {f_esp}",
                    impacto=dif,
                    causa="raiz",
                    campo=campo,
                    esperado=soma_esp,
                    original=v_orig,
                    ref_local=soma_esp,
                    formula_original=f,
                    formula_esperada=f_esp,
                    por_que=por_que,
                )
            elif _is_subtotal(f):
                far = [
                    r
                    for r in got
                    if r in kind
                    and kind[r] != "folha"
                    and r not in sections_of.get(row, [])
                    and r != row
                    and _is_subtotal(m.f(f"{col}{r}"))
                    and r not in exp_leaves[row]
                    and r > max(exp_leaves[row] | {row})
                ]
                if far:
                    v_orig = val(m, col, row)
                    yield Finding(
                        m.label,
                        m.ws.title,
                        f"{col}{row}",
                        code_at(m, row),
                        "faixa_invade_grupo_vizinho",
                        "suspeita",
                        "baixa",
                        f"Faixa do SUBTOTAL em {col}{row} alcança o cabeçalho do grupo seguinte (linha {far[0]})",
                        f,
                        impacto=0.0,
                        causa="raiz",
                        campo=campo,
                        esperado=v_orig,
                        original=v_orig,
                        ref_local=v_orig,
                        formula_original=f,
                        formula_esperada=f_esp,
                        por_que=(
                            f"A fórmula {f} estende-se além do último serviço do grupo {code_at(m, row)} "
                            f"e inclui a linha {far[0]}. Embora SUBTOTAL ignore outro SUBTOTAL, torna a planilha frágil."
                        ),
                    )

    for col, hits in ratio_hits.items():
        campo = rev_cols.get(col, "")
        r0, f0 = hits[0]
        num_col = cols.get("val_ac" if campo == "qtd_ac" else "val_ant", "")
        den_col = cols.get("valor_contrato", "")
        f_esp_r0 = f"={num_col}{r0}/{den_col}{r0}" if (num_col and den_col) else ""
        extra_short = f" | faixas curtas adicionais: {', '.join(ratio_short[col])}" if ratio_short[col] else ""
        o = Finding(
            m.label,
            m.ws.title,
            f"{col}{r0}",
            code_at(m, r0),
            "soma_de_razões",
            "suspeita",
            "baixa",
            f"Coluna percentual ({col}) somada com SUM/SUBTOTAL em {len(hits)} linhas de grupo",
            f"{len(hits)} linhas de grupo; ex.: {f0} -> {val(m, col, r0):.4f}{extra_short}",
            campo=campo,
            formula_original=f0,
            formula_esperada=f_esp_r0,
            por_que=(
                f"Em {len(hits)} categorias da coluna {col}, os percentuais dos serviços foram somados diretamente "
                f"(ex.: {col}{r0} = {f0}), o que pode superar 100% por somar pesos contratuais diferentes"
                + (f" ({'; '.join(ratio_short[col])})." if ratio_short[col] else ".")
            ),
            motivo="Percentual de categoria deve ser calculado pela razão entre o acumulado e o contrato do próprio grupo.",
        )
        o.referencias = [(m.label, m.ws.title, f"{col}{r}", "contexto") for r, _ in hits[1:]]
        yield o


def column_templates(m: C.Med, kind):
    """Template dominante por (tipo de linha, coluna)."""
    dom = {}
    for k in ("folha", "secao", "lote"):
        rows = [r for r, kk in kind.items() if kk == k]
        for col in "ABCDEFGHIJKLMNOPQ":
            ci = C.column_index_from_string(col)
            tpl = collections.Counter()
            for r in rows:
                v = m.f(f"{col}{r}")
                if C.is_formula(v):
                    tpl[C.normalize_formula(v, r, ci)] += 1
                elif v is None:
                    tpl["<vazio>"] += 1
                else:
                    tpl["<constante>"] += 1
            if rows:
                top, n = tpl.most_common(1)[0]
                dom[(k, col)] = (top, n / len(rows), tpl)
    return dom


def d_templates(m: C.Med, kind, leaves_of, sections_of):
    """Célula vazia/constante/divergente onde os pares ou a estrutura hierárquica exigem fórmula."""
    dom = column_templates(m, kind)
    cols = m.cols
    rev_cols = {v: k for k, v in cols.items()}
    chk = [
        cols[k]
        for k in ("valor_contrato", "qtd_ac", "qtd_ant", "val_ac", "val_med", "saldo", "saldo_pct")
        if k in cols
    ]
    emitidas_grupo = set()

    for (k, col), (top, share, tpl) in dom.items():
        if col not in chk or (not top.startswith("=") and not top.startswith("R")):
            continue
        if top in ("<vazio>", "<constante>") or share < DOM:
            continue
        if "SUM(" in top or "SUBTOTAL(" in top or top.count("+") >= 2:
            continue
        campo = rev_cols.get(col, "")
        ci = C.column_index_from_string(col)
        for r in [r for r, kk in kind.items() if kk == k]:
            v = m.f(f"{col}{r}")
            cur = "<vazio>" if v is None else ("<constante>" if not C.is_formula(v) else C.normalize_formula(v, r, ci))
            if cur == top:
                continue
            f_esp = C.denormalize_formula(top, r, ci) or ""
            if k == "folha" and isinstance(v, str) and v.upper().startswith(("=SUM(", "=SUBTOTAL(")):
                v_st = val(m, col, r)
                yield Finding(
                    m.label,
                    m.ws.title,
                    f"{col}{r}",
                    code_at(m, r),
                    "folha_com_somatório",
                    "comprovado",
                    "alta",
                    f"Serviço {code_at(m, r)} calculado por somatório ({v}) em vez da fórmula padrão da coluna",
                    f"padrão={top} | atual={v} | valor armazenado={v_st:.2f}",
                    impacto=v_st,
                    causa="raiz",
                    campo=campo,
                    esperado=0.0 if v_st == 0.0 else None,
                    original=v_st,
                    formula_original=v,
                    formula_esperada=f_esp,
                    por_que=(
                        f"A linha {r} ({code_at(m, r)}) é um serviço individual com unidade, mas {col}{r} "
                        f"utiliza {v} em vez de {f_esp}, o que provoca dupla contagem quando houver medição nas linhas somadas."
                    ),
                )
                continue
            if cur == "<vazio>":
                cls, why = "comprovado", f"Célula {col}{r} sem fórmula onde {share:.0%} das linhas equivalentes possuem {f_esp}"
            elif cur == "<constante>":
                cls, why = "comprovado", f"Valor constante digitado em {col}{r} onde {share:.0%} das linhas equivalentes possuem {f_esp}"
            else:
                if k != "folha":
                    continue
                cls, why = "suspeita", f"Fórmula em {col}{r} ({v}) difere do padrão dominante da coluna ({f_esp})"
            act = (
                (val(m, cols.get("val_ant", "M"), r) != 0)
                or (val(m, cols.get("val_med", "N"), r) != 0)
                or (C.num(m.v(f"{cols.get('qtd_med', 'K')}{r}")) not in (None, 0))
            )
            sev = "alta" if act else "media"
            v_num = C.num(m.v(f"{col}{r}"))
            if k != "folha":
                emitidas_grupo.add(f"{col}{r}")
            yield Finding(
                m.label,
                m.ws.title,
                f"{col}{r}",
                code_at(m, r),
                "fórmula_ausente_ou_divergente",
                cls,
                sev,
                why,
                f"padrão={top} ({share:.0%} das {k}s) | atual={v if v is not None else '(vazio)'} | linha com atividade={act}",
                causa="raiz",
                campo=campo,
                original=v_num,
                formula_original=str(v) if C.is_formula(v) else ("" if v is None else str(v)),
                formula_esperada=f_esp,
                por_que=why,
            )

    # Verifica omissão de fórmula em grupos na coluna val_ac mesmo quando >20% dos grupos estão vazios
    col_ac = cols.get("val_ac")
    if col_ac and dom.get(("folha", col_ac), ("", 0, None))[1] >= DOM:
        irmas = [cols[c] for c in ("valor_contrato", "val_med", "saldo") if c in cols]
        grupos_calculam = all(
            sum(C.is_formula(m.f(f"{ic}{r}")) for r, kk in kind.items() if kk in ("secao", "lote"))
            >= DOM * max(1, sum(1 for kk in kind.values() if kk in ("secao", "lote")))
            for ic in irmas
        )
        if grupos_calculam:
            inativos = []
            for r in sorted(r for r, kk in kind.items() if kk in ("secao", "lote")):
                cel = f"{col_ac}{r}"
                if cel in emitidas_grupo or m.f(cel) is not None:
                    continue
                kk = kind[r]
                f_esp = _formula_soma_esperada(
                    None,
                    col_ac,
                    kk,
                    sections_of.get(r, []) if kk == "lote" else leaves_of.get(r, []),
                    leaves_of.get(r, []),
                )
                folhas_g = leaves_of.get(r, [])
                ativo = any(
                    val(m, cols.get("val_ant", "M"), lf) != 0
                    or val(m, cols.get("val_med", "N"), lf) != 0
                    or (C.num(m.v(f"{cols.get('qtd_med', 'K')}{lf}")) not in (None, 0))
                    for lf in folhas_g
                )
                if ativo:
                    yield Finding(
                        m.label,
                        m.ws.title,
                        cel,
                        code_at(m, r),
                        "fórmula_ausente_ou_divergente",
                        "comprovado",
                        "alta",
                        f"Subtotal de acumulado atual ausente no grupo ativo {code_at(m, r)} ({cel} vazia)",
                        f"grupo ativo sem fórmula em {cel} | esperado={f_esp}",
                        causa="raiz",
                        campo="val_ac",
                        original=0.0,
                        formula_original="",
                        formula_esperada=f_esp,
                        por_que=(
                            f"O grupo {code_at(m, r)} possui medição ativa nos itens subordinados, mas {cel} "
                            f"está em branco em vez de conter {f_esp}, interrompendo a soma do acumulado."
                        ),
                    )
                else:
                    inativos.append((r, cel, f_esp))
            if inativos:
                r0, cel0, f_esp0 = inativos[0]
                o = Finding(
                    m.label,
                    m.ws.title,
                    cel0,
                    code_at(m, r0),
                    "fórmula_ausente_ou_divergente",
                    "suspeita",
                    "baixa",
                    f"{len(inativos)} categorias sem medição no período estão sem fórmula em {col_ac} (ex.: {cel0})",
                    f"{len(inativos)} grupos inativos sem fórmula em {col_ac}: {[c for _, c, _ in inativos[:8]]}",
                    causa="raiz",
                    campo="val_ac",
                    original=0.0,
                    esperado=0.0,
                    impacto=0.0,
                    formula_original="",
                    formula_esperada=f_esp0,
                    por_que=(
                        f"{len(inativos)} cabeçalhos de categoria/lote sem medição no período estão com a coluna "
                        f"{col_ac} em branco (valor 0,00 atual, mas exigiriam fórmula caso recebessem avanço)."
                    ),
                    motivo="Omissão estrutural preventiva sem impacto financeiro no período (todos os itens subordinados têm valor zero).",
                )
                o.referencias = [(m.label, m.ws.title, c, "contexto") for _, c, _ in inativos[1:]]
                yield o


def d_missing_inputs(m: C.Med, kind):
    """Coluna de entrada (constante dominante) em branco numa folha."""
    c = m.cols
    leaves = [r for r, k in kind.items() if k == "folha"]
    if not leaves:
        return
    for key in ("qtd_contrato", "preco", "val_ant"):
        col = c.get(key)
        if not col:
            continue
        const = [r for r in leaves if m.f(f"{col}{r}") is not None and not C.is_formula(m.f(f"{col}{r}"))]
        if len(const) / len(leaves) < DOM:
            continue
        for r in leaves:
            if m.f(f"{col}{r}") is None:
                yield Finding(
                    m.label,
                    m.ws.title,
                    f"{col}{r}",
                    code_at(m, r),
                    "entrada_ausente",
                    "suspeita",
                    "alta",
                    f"Parâmetro de entrada ({key}) em branco em {col}{r} onde {len(const)}/{len(leaves)} serviços possuem valor",
                    f"{len(const)}/{len(leaves)} folhas preenchidas na coluna {col}",
                    causa="raiz",
                    campo=key,
                    por_que=(
                        f"A célula de entrada {col}{r} do serviço {code_at(m, r)} está vazia, enquanto "
                        f"{len(const)} de {len(leaves)} serviços equivalentes estão preenchidos."
                    ),
                    motivo="Campo primário de entrada (não calculado por fórmula interna); requer conferência documental ou da medição anterior.",
                )


def d_embedded_constants(m: C.Med, kind):
    seen = collections.defaultdict(list)
    formulas_ex = {}
    for row in m.ws.iter_rows(min_row=m.first_row, max_row=(m.total_row or 400)):
        for c in row:
            v = c.value
            if not C.is_formula(v) or c.row not in kind:
                continue
            f = re.sub(r"SUBTOTAL\(9,", "SUBTOTAL(", v, flags=re.I)
            f = re.sub(r",\s*2\)", ")", f)
            f = re.sub(r"\$?[A-Z]{1,3}\$?\d+", "R", f)
            lit = [x for x in LITERAL.findall(f) if x not in ("0", "1")]
            if lit:
                seen[tuple(lit)].append(c.coordinate)
                formulas_ex.setdefault(tuple(lit), v)
    for lit, cells in seen.items():
        c0 = cells[0]
        r0 = int(re.search(r"\d+", c0).group(0))
        o = Finding(
            m.label,
            m.ws.title,
            c0,
            code_at(m, r0),
            "constante_embutida_em_fórmula",
            "suspeita",
            "media",
            f"Constante numérica literal {list(lit)} embutida em {len(cells)} célula(s) de fórmula (ex.: {c0})",
            f"literal={list(lit)} em {len(cells)} células (ex.: {cells[:4]})",
            formula_original=formulas_ex[lit],
            por_que=(
                f"A fórmula {formulas_ex[lit]} em {c0} (e mais {len(cells) - 1} célula(s)) utiliza o divisor/fator "
                f"fixo {list(lit)} diretamente no texto da expressão sem apontar para célula de parâmetro."
            ),
            motivo=(
                "Prática usual em rateio mensal de canteiro/prazo, mas reduz rastreabilidade caso o prazo da obra mude. "
                "Valor esperado indeterminável: depende de confirmar o fator de rateio."
            ),
        )
        o.referencias = [(m.label, m.ws.title, c, "contexto") for c in cells[1:]]
        yield o


def d_group_constants(m: C.Med, kind, leaves_of):
    """Coluna de acumulado anterior com constantes manuais coerentes em linhas de grupo."""
    M_ = m.cols.get("val_ant")
    if not M_:
        return
    refs = []
    for r, k in sorted(kind.items()):
        if k == "folha":
            continue
        raw = m.f(f"{M_}{r}")
        if raw is None or C.is_formula(raw):
            continue
        soma_folhas = sum(val(m, M_, lf) for lf in leaves_of.get(r, []))
        if abs(val(m, M_, r) - soma_folhas) <= TOL_GROUP:
            refs.append(f"{M_}{r}")
    if refs:
        r0 = int(re.search(r"\d+", refs[0]).group(0))
        v0 = m.f(refs[0])
        o = Finding(
            m.label,
            m.ws.title,
            refs[0],
            code_at(m, r0),
            "acumulado_anterior_digitado_em_grupos",
            "excecao_legitima",
            "baixa",
            f"Acumulado anterior informado como constante numérica coerente em {len(refs)} linhas de grupo",
            f"{len(refs)} linhas de grupo com constante coerente (ex.: {refs[:6]})",
            campo="val_ant",
            formula_original=str(v0),
            por_que=(
                f"{len(refs)} cabeçalhos de categoria/lote trazem o acumulado anterior colado como número fixo "
                f"igual à soma dos serviços (ex.: {refs[0]} = {v0}); constitui exceção legítima."
            ),
            motivo="Exceção legítima porque os valores coincidem com os serviços; grupos divergentes são auditados separadamente.",
        )
        o.referencias = [(m.label, m.ws.title, c, "contexto") for c in refs]
        yield o


def d_repeated_codes(m: C.Med, kind):
    """Mesmo código de serviço com preço ou unidade distintos na mesma medição."""
    c = m.cols
    if "preco" not in c or "unid" not in c:
        return
    seen = collections.defaultdict(list)
    for r, k in kind.items():
        if k != "folha":
            continue
        code = m.f(f"B{r}")
        if code in (None, ""):
            continue
        seen[(str(code), str(m.f(f"C{r}")))].append((r, C.num(m.v(f"{c['preco']}{r}")), m.f(f"{c['unid']}{r}")))
    for (code, src), rows in seen.items():
        prices = {round(p, 4) for _, p, _ in rows if p is not None}
        units = {u for _, _, u in rows}
        if len(prices) > 1 or len(units) > 1:
            r0 = rows[0][0]
            yield Finding(
                m.label,
                m.ws.title,
                f"{c['preco']}{r0}",
                code_at(m, r0) or str(code),
                "mesmo_serviço_preço_ou_unidade_diferente",
                "suspeita",
                "media",
                f"Código de referência {code} aparece em {len(rows)} linhas com preço ou unidade distintos",
                f"preços={sorted(prices)} unidades={sorted(map(str, units))} linhas={[r for r, _, _ in rows]}",
                campo="preco",
                por_que=f"O código de serviço {code} ({src}) repete-se nas linhas {[r for r, _, _ in rows]} com variações de preço ou unidade.",
                motivo="Requer confirmação na planilha contratual para validar composições distintas.",
            )


def d_total_row(m: C.Med, kind, lotes):
    if not m.total_row:
        return
    c = m.cols
    # Descobre a ordem de soma dos lotes a partir de uma coluna irmã na linha TOTAL (ex.: H131)
    ordem_lotes = sorted(lotes)
    for irm in ("valor_contrato", "val_med", "saldo"):
        col_irm = c.get(irm)
        f_irm = m.f(f"{col_irm}{m.total_row}") if col_irm else None
        if isinstance(f_irm, str) and REF_SUM.match(f_irm.replace(" ", "")):
            extraidas = [int(rn) for _, rn in REF_ONE.findall(f_irm)]
            if set(extraidas) == set(lotes):
                ordem_lotes = extraidas
                break

    for key in ("valor_contrato", "val_ac", "val_ant", "val_med", "saldo", "saldo_pct"):
        col = c.get(key)
        if col and m.f(f"{col}{m.total_row}") is None:
            if key == "saldo_pct" and "saldo" in c and "valor_contrato" in c:
                f_esp = f"={c['saldo']}{m.total_row}/{c['valor_contrato']}{m.total_row}"
            elif ordem_lotes:
                f_esp = "=" + "+".join(f"{col}{lr}" for lr in ordem_lotes)
            else:
                f_esp = ""
            yield Finding(
                m.label,
                m.ws.title,
                f"{col}{m.total_row}",
                "TOTAL",
                "total_sem_fórmula",
                "comprovado",
                "alta",
                f"Linha de total geral da obra sem fórmula na coluna {col} ({key})",
                f"coluna {key} vazia na linha {m.total_row} | esperado={f_esp}",
                causa="raiz",
                campo=key,
                original=0.0 if key != "saldo_pct" else None,
                formula_original="",
                formula_esperada=f_esp,
                por_que=(
                    f"Na linha {m.total_row} (total geral da obra), a célula {col}{m.total_row} foi deixada "
                    f"em branco enquanto as demais colunas totalizam os lotes da planilha."
                ),
            )


def fin_rows(m: C.Med):
    ws = m.wb[C.FIN_SHEET]
    return ws, [
        r
        for r in range(1, ws.max_row + 1)
        if isinstance(ws[f"C{r}"].value, str) and MED_ROW.match(ws[f"C{r}"].value)
    ]


def _j_acum_formula_valida(f_j, row: int, first_row: int, prev_row: int | None) -> bool:
    if not isinstance(f_j, str) or not f_j.startswith("="):
        return False
    limpa = re.sub(r"[\s$]", "", f_j.upper())
    if row == first_row:
        return limpa in {f"=I{row}", f"=SUM(I{row})"}
    if prev_row is not None:
        return limpa in {
            f"=I{row}+J{prev_row}",
            f"=J{prev_row}+I{row}",
            f"=SUM(I{first_row}:I{row})",
        }
    return False


def d_financial_control(m: C.Med, kind):
    """Controle financeiro: períodos, vínculos com o resumo e integridade própria da aba."""
    if C.FIN_SHEET not in m.wb.sheetnames:
        return
    ws, rows = fin_rows(m)
    wsv = m.wv[C.FIN_SHEET]
    cols = m.cols
    tot = m.total_row

    prev = None
    for r in rows:
        d0, d1 = ws[f"D{r}"].value, ws[f"F{r}"].value
        if hasattr(d0, "year") and hasattr(d1, "year"):
            if prev and (d0, d1) == prev[1]:
                yield Finding(
                    m.label,
                    C.FIN_SHEET,
                    f"D{r}",
                    ws[f"C{r}"].value,
                    "período_repetido",
                    "comprovado",
                    "alta",
                    "Período da medição repetido integralmente em relação à medição anterior",
                    f"{d0:%d/%m/%Y}–{d1:%d/%m/%Y} repetido nas linhas {prev[0]} e {r}",
                    por_que=f"As datas {d0:%d/%m/%Y} a {d1:%d/%m/%Y} na linha {r} repetem exatamente a linha {prev[0]}.",
                )
            elif prev and d0 <= prev[1][1]:
                yield Finding(
                    m.label,
                    C.FIN_SHEET,
                    f"D{r}",
                    ws[f"C{r}"].value,
                    "período_sobreposto",
                    "comprovado",
                    "alta",
                    "Data inicial do período começa antes ou no encerramento da medição anterior",
                    f"{d0:%d/%m/%Y} ≤ {prev[1][1]:%d/%m/%Y}",
                    por_que=f"O período iniciado em {d0:%d/%m/%Y} sobrepõe-se ao término anterior ({prev[1][1]:%d/%m/%Y}).",
                )
            elif prev and (d0 - prev[1][1]).days > 1:
                yield Finding(
                    m.label,
                    C.FIN_SHEET,
                    f"D{r}",
                    ws[f"C{r}"].value,
                    "lacuna_entre_períodos",
                    "suspeita",
                    "media",
                    "Intervalo de dias sem cobertura entre medições consecutivas",
                    f"{(d0 - prev[1][1]).days - 1} dias sem cobertura",
                    por_que=f"Há um intervalo de {(d0 - prev[1][1]).days - 1} dia(s) entre {prev[1][1]:%d/%m/%Y} e {d0:%d/%m/%Y}.",
                    motivo="Confirmar se houve paralisação formal ou erro de digitação da data.",
                )
            prev = (r, (d0, d1))

    # Vínculos da coluna I com o resumo
    link_ultima_valido = False
    for r in rows:
        f = ws[f"I{r}"].value
        if isinstance(f, str) and f.startswith("="):
            mm = LINK.match(f)
            if mm:
                ext, sheet, col, rr = mm.groups()
                rr = int(rr)
                f_esp = f"='{C.MAIN_SHEET}'!{cols.get('val_med', 'N')}{tot}" if tot else ""
                if ext:
                    yield Finding(
                        m.label,
                        C.FIN_SHEET,
                        f"I{r}",
                        ws[f"C{r}"].value,
                        "vínculo_externo_controle",
                        "comprovado",
                        "alta",
                        "Valor da medição no controle financeiro aponta para arquivo externo",
                        f,
                        formula_original=f,
                        formula_esperada=f_esp if r == rows[-1] else "",
                        por_que=f"A célula I{r} busca o valor da medição em pasta externa ({f}) em vez desta planilha.",
                    )
                elif sheet == C.MAIN_SHEET and tot and (rr != tot or col != cols.get("val_med")):
                    v_atual = C.num(m.v(f"{col}{rr}")) or 0.0
                    v_tot = val(m, cols["val_med"], tot)
                    yield Finding(
                        m.label,
                        C.FIN_SHEET,
                        f"I{r}",
                        ws[f"C{r}"].value,
                        "vínculo_para_linha_errada",
                        "comprovado",
                        "alta",
                        f"Vínculo em I{r} aponta para {col}{rr}, mas o total medido está em {cols.get('val_med')}{tot}",
                        f,
                        impacto=v_atual - v_tot,
                        esperado=v_tot,
                        original=v_atual,
                        formula_original=f,
                        formula_esperada=f_esp,
                        por_que=f"A fórmula {f} em I{r} referencia {col}{rr} em vez da linha de total geral {cols.get('val_med')}{tot}.",
                    )
                elif sheet == C.MAIN_SHEET and tot and rr == tot and col == cols.get("val_med") and r == rows[-1]:
                    link_ultima_valido = True

    # Só acusa erro primário próprio no controle se a fórmula de I_last ou J_last estiver ausente/errada.
    # Quando I_last e J_last têm fórmulas válidas mas divergem por erros na aba Resumo, engine.py registra como cascata!
    if rows and tot:
        last = rows[-1]
        prev_r = rows[-2] if len(rows) >= 2 else None
        i_last = C.num(wsv[f"I{last}"].value)
        n_tot = val(m, cols["val_med"], tot)
        if not link_ultima_valido and i_last is not None and abs(i_last - n_tot) > TOL_GROUP:
            f_i = ws[f"I{last}"].value
            yield Finding(
                m.label,
                C.FIN_SHEET,
                f"I{last}",
                ws[f"C{last}"].value,
                "controle_vs_resumo",
                "comprovado",
                "alta",
                "Valor da medição no controle financeiro difere do total medido no resumo",
                f"controle={i_last:.2f} | resumo={n_tot:.2f}",
                impacto=i_last - n_tot,
                esperado=n_tot,
                original=i_last,
                formula_original=str(f_i or ""),
                formula_esperada=f"='{C.MAIN_SHEET}'!{cols['val_med']}{tot}",
                por_que=f"I{last} registra {i_last:.2f} sem vínculo íntegro com o total medido {cols['val_med']}{tot} ({n_tot:.2f}).",
            )
        j_last = C.num(wsv[f"J{last}"].value)
        l_tot = val(m, cols["val_ac"], tot)
        f_j = ws[f"J{last}"].value
        j_ok = _j_acum_formula_valida(f_j, last, rows[0], prev_r)
        if not j_ok and j_last is not None and abs(j_last - l_tot) > TOL_GROUP:
            f_esp_j = f"=I{last}" if last == rows[0] else f"=I{last}+J{prev_r}"
            yield Finding(
                m.label,
                C.FIN_SHEET,
                f"J{last}",
                ws[f"C{last}"].value,
                "acumulado_controle_vs_resumo",
                "comprovado",
                "alta",
                "Acumulado do controle financeiro sem fórmula válida e divergente do resumo",
                f"controle={j_last:.2f} | resumo={l_tot:.2f}",
                impacto=j_last - l_tot,
                esperado=l_tot,
                original=j_last,
                formula_original=str(f_j or ""),
                formula_esperada=f_esp_j,
                por_que=f"J{last} ({j_last:.2f}) não utiliza fórmula acumulada padrão ({f_esp_j}) e diverge do resumo ({l_tot:.2f}).",
            )

    # Contrato do controle x contrato do resumo
    cv = None
    r_cv = None
    for r in range(1, 12):
        v = ws[f"J{r}"].value
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            cv = float(v)
            r_cv = r
            break
    if cv is not None and tot and "valor_contrato" in cols:
        h_tot = val(m, cols["valor_contrato"], tot)
        if abs(cv - h_tot) > TOL_GROUP:
            yield Finding(
                m.label,
                C.FIN_SHEET,
                f"J{r_cv}",
                "",
                "contrato_controle_vs_resumo",
                "depende_validacao_contratual",
                "alta",
                "Valor contratual do controle financeiro difere do total contratado no resumo",
                f"controle={cv:.2f} | resumo={h_tot:.2f}",
                impacto=cv - h_tot,
                esperado=h_tot,
                original=cv,
                por_que=f"O contrato em J{r_cv} ({cv:.2f}) difere do total contratado no resumo ({h_tot:.2f}).",
                motivo="Depende de confirmação documental de termo aditivo ou supressão contratual.",
            )

    # Templates por coluna nas linhas de medição do controle (quando >= 4 linhas)
    for col in "GHJMNO":
        ci = C.column_index_from_string(col)
        tpl = {}
        for r in rows:
            v = ws[f"{col}{r}"].value
            tpl[r] = "<vazio>" if v is None else "<const>" if not C.is_formula(v) else C.normalize_formula(v, r, ci)
        cnt = collections.Counter(tpl.values())
        if not cnt:
            continue
        top, n = cnt.most_common(1)[0]
        if len(rows) >= 4 and n / len(rows) >= 0.6 and (top.startswith("=") or top.startswith("R")):
            for r, t in tpl.items():
                if t != top and not (col in "HJ" and r == rows[0]):
                    f_esp = C.denormalize_formula(top, r, ci) or ""
                    yield Finding(
                        m.label,
                        C.FIN_SHEET,
                        f"{col}{r}",
                        ws[f"C{r}"].value,
                        "fórmula_ausente_ou_divergente",
                        "suspeita",
                        "media",
                        "Linha de medição no controle financeiro com fórmula diferente do padrão",
                        f"padrão={top} | atual={ws[f'{col}{r}'].value}",
                        formula_original=str(ws[f"{col}{r}"].value or ""),
                        formula_esperada=f_esp,
                    )


def run_all(m: C.Med):
    kind, leaves_of, sections_of, lotes = classify_rows(m)
    out = []
    for gen in (
        d_error_tokens(m),
        d_hidden_dependencies(m),
        d_aggregation(m, kind, leaves_of, sections_of, lotes),
        d_templates(m, kind, leaves_of, sections_of),
        d_missing_inputs(m, kind),
        d_embedded_constants(m, kind),
        d_group_constants(m, kind, leaves_of),
        d_repeated_codes(m, kind),
        d_financial_control(m, kind),
        d_total_row(m, kind, lotes),
    ):
        out.extend(gen)
    return out, (kind, leaves_of, sections_of, lotes)
