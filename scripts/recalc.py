"""Recálculo independente completo, equivalência de fórmulas de grupo e rastreio de cascatas.

Distingue quatro estados para cada célula financeira (H contrato, M anterior,
N medição atual, L acumulado atual, O saldo contratual):

1. `armazenado`   : valor efetivamente gravado pelo Excel na célula (`None` se vazia).
2. `local`        : referência parcial obtida aplicando a identidade local válida da
                    própria célula aos operandos armazenados (respeitando em grupos tanto
                    a soma dos filhos diretos quanto as identidades horizontais equivalentes
                    `L = M + N` e `O = H − L`).
3. `recalc`       : recálculo independente completo a partir das entradas primárias das
                    folhas (com propagação sequencial do acumulado entre medições consecutivas
                    e zero comprovado na 1ª medição ou em serviços sem medição no período).
4. `None` + motivo: quando falta entrada obrigatória que não pode ser inferida com certeza
                    (nunca transforma parâmetro desconhecido em zero sem comprovação).
"""
from __future__ import annotations

import math
import re
from decimal import Decimal, ROUND_DOWN
from operator import add, sub

import catalog
import model as M
import reader as C
from catalog import PARAMETROS
from model import Linha, Medicao, Ocorrencia, ocorrencia_id

CAMPOS_CALC = ("valor_contrato", "val_ant", "val_med", "val_ac", "saldo")
TOL_ITEM = PARAMETROS["tolerancia_item"]
TOL_GRUPO = PARAMETROS["tolerancia_grupo"]

_NOMES = {
    "valor_contrato": "contrato",
    "val_ant": "acumulado anterior",
    "val_med": "medição atual",
    "val_ac": "acumulado atual",
    "saldo": "saldo contratual",
}


def trunc2(x: float) -> float:
    return float(Decimal(str(round(x, 8))).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def _st(l: Linha, campo: str) -> float:
    return l.armazenado.get(campo) or 0.0


def _tol(l: Linha) -> float:
    return TOL_ITEM if l.tipo == "folha" else TOL_GRUPO


def _ordem(med: Medicao) -> list[Linha]:
    """Pós-ordem: filhos antes dos pais."""
    out, seen = [], set()

    def visita(cod):
        if cod in seen or cod not in med.linhas:
            return
        seen.add(cod)
        for f in med.linhas[cod].filhos:
            visita(f)
        out.append(med.linhas[cod])

    if M.TOTAL in med.linhas:
        visita(M.TOTAL)
    for cod in med.linhas:
        visita(cod)
    return out


def formula_grupo_horizontal(med: Medicao, l: Linha, campo: str) -> str | None:
    """Identifica se um grupo/total usa identidade horizontal válida (`L=M+N` ou `O=H-L`)."""
    if l.tipo == "folha":
        return None
    raw = l.formula.get(campo)
    if not isinstance(raw, str) or not raw.startswith("="):
        return None
    limpa = re.sub(r"[\s$]", "", raw.upper())
    r = l.row
    if campo == "val_ac":
        cm, cn = med.colunas.get("val_ant"), med.colunas.get("val_med")
        if cm and cn:
            validas = {
                f"={cm}{r}+{cn}{r}",
                f"={cn}{r}+{cm}{r}",
                f"=SUM({cm}{r},{cn}{r})",
                f"=SUM({cn}{r},{cm}{r})",
                f"=SUM({cm}{r}:{cn}{r})",
                f"=SUM({cn}{r}:{cm}{r})",
            }
            if limpa in validas:
                return "M+N"
    elif campo == "saldo":
        ch, cl = med.colunas.get("valor_contrato"), med.colunas.get("val_ac")
        if ch and cl and limpa == f"={ch}{r}-{cl}{r}":
            return "H-L"
    return None


def _cadastro_inalterado(ant_l: Linha, atu_l: Linha) -> bool:
    for campo in ("qtd_contrato", "preco", "valor_contrato"):
        a, b = ant_l.armazenado.get(campo), atu_l.armazenado.get(campo)
        if a is not None and b is not None and abs(float(a) - float(b)) > 1e-6:
            return False
    return ant_l.unidade == atu_l.unidade and ant_l.servico == atu_l.servico


def _eh_primeira_medicao(med: Medicao, entradas_exatas, anterior: Medicao | None) -> bool:
    if med.numero != 1 or anterior is not None:
        return False
    folhas = med.folhas()
    if not folhas:
        return False
    for f in folhas:
        src = entradas_exatas[f.codigo] if entradas_exatas is not None else f.armazenado
        v = src.get("val_ant")
        if v not in (None, 0, 0.0, Decimal(0)):
            return False
    if med.total is not None:
        src_t = entradas_exatas[M.TOTAL] if entradas_exatas is not None and M.TOTAL in entradas_exatas else med.total.armazenado
        if src_t.get("val_ant") not in (None, 0, 0.0, Decimal(0)):
            return False
    return True


def calcular_valores(
    med: Medicao,
    entradas_exatas=None,
    anterior: Medicao | None = None,
    ant_recalc_exato: dict[str, dict[str, Decimal | None]] | None = None,
) -> None:
    """Calcula `local`, `local_filhos`, `recalc` e `motivo_valor` (em float ou Decimal exato)."""
    exato = entradas_exatas is not None
    zero = Decimal("0.00") if exato else 0.0
    eh_primeira = _eh_primeira_medicao(med, entradas_exatas, anterior)
    tem_anterior = (
        anterior is not None
        and anterior.obra_id == med.obra_id
        and med.numero == anterior.numero + 1
    )

    def combinar(a, b, operacao):
        if exato and (a is None or b is None):
            return None
        return operacao(a if a is not None else zero, b if b is not None else zero)

    def soma_recalc(valores):
        if exato and any(v is None for v in valores):
            return None
        return sum((v if v is not None else zero for v in valores), zero)

    def soma_armazenados(valores):
        return sum((v if v is not None else zero for v in valores), zero)

    def truncar(v):
        return v.quantize(Decimal("0.01"), rounding=ROUND_DOWN) if exato else trunc2(v)

    for l in _ordem(med):
        loc, loc_f, rec, motivos = {}, {}, {}, {}
        origem = entradas_exatas.get(l.codigo, {}) if exato else l.armazenado
        if l.tipo == "folha":
            F, G, K = (origem.get(k) for k in ("qtd_contrato", "preco", "qtd_med"))
            if F is not None and G is not None:
                H = truncar(F * G)
            else:
                H = None
                motivos["valor_contrato"] = "Quantidade contratada ou preço unitário ausente no serviço."

            if G is None:
                N = None
                motivos["val_med"] = "Preço unitário ausente no serviço."
            elif K is not None:
                N = truncar(K * G)
            elif (not exato) or origem.get("val_med") in (0, 0.0, Decimal(0)) or l.formula.get("val_med"):
                N = zero
                motivos["val_med"] = "Serviço sem medição no período (quantidade medida em branco; valor medido zero)."
            else:
                N = None
                motivos["val_med"] = "Quantidade medida e fórmula de medição ausentes no serviço."

            Mi_orig = origem.get("val_ant")
            if Mi_orig is not None:
                Mi_loc = Mi_orig
            elif eh_primeira:
                Mi_loc = zero
                motivos["val_ant"] = "1ª Medição (sem medição anterior): acumulado anterior comprovadamente igual a zero."
            elif not exato:
                Mi_loc = 0.0
            else:
                Mi_loc = None
                motivos["val_ant"] = "Acumulado anterior em branco sem medição anterior disponível para conferência."

            Mi_rec = Mi_loc
            if tem_anterior and l.codigo in anterior.linhas and _cadastro_inalterado(anterior.linhas[l.codigo], l):
                ant_val = (
                    ant_recalc_exato.get(l.codigo, {}).get("val_ac")
                    if (exato and ant_recalc_exato is not None)
                    else anterior.linhas[l.codigo].recalc.get("val_ac")
                )
                if ant_val is not None:
                    Mi_rec = Decimal(str(ant_val)) if (exato and not isinstance(ant_val, Decimal)) else ant_val
                    if Mi_orig is None or abs(float(Mi_orig) - float(Mi_rec)) > TOL_ITEM:
                        motivos["val_ant"] = (
                            f"Acumulado anterior obtido da continuidade recalculada da {anterior.id}."
                        )

            loc["valor_contrato"], loc["val_med"], loc["val_ant"] = H, N, Mi_loc
            rec["valor_contrato"] = H if exato or H is not None else origem.get("valor_contrato")
            rec["val_med"] = N if exato or N is not None else origem.get("val_med")
            rec["val_ant"] = Mi_rec

            val_med_st = origem.get("val_med")
            if val_med_st is None and not exato:
                val_med_st = 0.0
            loc["val_ac"] = combinar(Mi_loc, val_med_st, add)

            val_con_st = origem.get("valor_contrato")
            val_ac_st = origem.get("val_ac")
            if val_ac_st is None and (not exato or l.formula.get("saldo")):
                val_ac_st = zero
            loc["saldo"] = combinar(val_con_st, val_ac_st, sub)

            rec["val_ac"] = combinar(Mi_rec, rec["val_med"], add)
            rec["saldo"] = combinar(rec["valor_contrato"], rec["val_ac"], sub)
            if rec["val_ac"] is None:
                motivos["val_ac"] = motivos.get("val_ant") or motivos.get("val_med") or "Entradas insuficientes para calcular o acumulado."
            elif eh_primeira and Mi_orig is None:
                motivos["val_ac"] = "Calculado com acumulado anterior igual a zero (1ª Medição)."
            if rec["saldo"] is None:
                motivos["saldo"] = motivos.get("valor_contrato") or motivos.get("val_ac") or "Entradas insuficientes para calcular o saldo."
        else:
            ch = [med.linhas[c] for c in l.filhos if c in med.linhas]
            for campo in CAMPOS_CALC:
                armazenados = [(entradas_exatas.get(c.codigo, {}) if exato else c.armazenado).get(campo) for c in ch]
                sf = soma_armazenados(armazenados)
                loc_f[campo] = sf
                modo_h = formula_grupo_horizontal(med, l, campo)
                if modo_h == "M+N":
                    loc[campo] = (origem.get("val_ant") or zero) + (origem.get("val_med") or zero)
                elif modo_h == "H-L":
                    loc[campo] = (origem.get("valor_contrato") or zero) - (origem.get("val_ac") or zero)
                else:
                    loc[campo] = sf
                rec[campo] = soma_recalc([c.recalc.get(campo) for c in ch])
                if rec[campo] is None:
                    motivos[campo] = "Valor indeterminado porque ao menos um serviço subordinado possui parâmetro pendente."
                elif eh_primeira and campo == "val_ant" and origem.get("val_ant") is None:
                    motivos[campo] = "1ª Medição (sem medição anterior): acumulado anterior comprovadamente igual a zero."
        l.local, l.local_filhos, l.recalc, l.motivo_valor = loc, loc_f, rec, motivos


def dependencias_celula(med: Medicao, l: Linha, campo: str) -> list[tuple[str, str]]:
    """Arestas reais de precedência da célula `(l.codigo, campo)` dentro da medição."""
    if l.tipo == "folha":
        if campo == "val_ac":
            return [(l.codigo, "val_ant"), (l.codigo, "val_med")]
        if campo == "saldo":
            return [(l.codigo, "valor_contrato"), (l.codigo, "val_ac")]
        return []
    modo_h = formula_grupo_horizontal(med, l, campo)
    if modo_h == "M+N":
        return [(l.codigo, "val_ant"), (l.codigo, "val_med")]
    if modo_h == "H-L":
        return [(l.codigo, "valor_contrato"), (l.codigo, "val_ac")]
    return [(c, campo) for c in l.filhos if c in med.linhas]


def formula_esperada_item(med: Medicao, l: Linha, campo: str) -> str:
    """Deriva a fórmula esperada a partir das colunas descobertas e da hierarquia real."""
    col = med.colunas.get(campo)
    if not col:
        return ""
    r = l.row
    if l.tipo == "folha":
        if campo == "valor_contrato" and "qtd_contrato" in med.colunas and "preco" in med.colunas:
            return f"=TRUNC({med.colunas['qtd_contrato']}{r}*{med.colunas['preco']}{r},2)"
        if campo == "val_med" and "qtd_med" in med.colunas and "preco" in med.colunas:
            return f"=TRUNC({med.colunas['qtd_med']}{r}*{med.colunas['preco']}{r},2)"
        if campo == "val_ac" and "val_ant" in med.colunas and "val_med" in med.colunas:
            return f"={med.colunas['val_ant']}{r}+{med.colunas['val_med']}{r}"
        if campo == "saldo" and "valor_contrato" in med.colunas and "val_ac" in med.colunas:
            return f"={med.colunas['valor_contrato']}{r}-{med.colunas['val_ac']}{r}"
        return ""
    modo_h = formula_grupo_horizontal(med, l, campo)
    if modo_h == "M+N":
        return f"={med.colunas['val_ant']}{r}+{med.colunas['val_med']}{r}"
    if modo_h == "H-L":
        return f"={med.colunas['valor_contrato']}{r}-{med.colunas['val_ac']}{r}"
    filhos = [med.linhas[c].row for c in l.filhos if c in med.linhas]
    if not filhos:
        return ""
    filhos_ord = sorted(filhos)
    # Verifica se outra coluna da mesma linha usa SUBTOTAL(9,...)
    usa_subtotal = any(
        isinstance(f, str) and f.replace(" ", "").upper().startswith("=SUBTOTAL(9,")
        for f in l.formula.values()
    )
    if l.tipo == "secao" and usa_subtotal:
        if len(filhos_ord) == 1:
            return f"=SUBTOTAL(9,{col}{filhos_ord[0]})"
        return f"=SUBTOTAL(9,{col}{filhos_ord[0]}:{col}{filhos_ord[-1]})"
    if filhos_ord == list(range(filhos_ord[0], filhos_ord[-1] + 1)) and len(filhos_ord) > 1:
        return f"=SUM({col}{filhos_ord[0]}:{col}{filhos_ord[-1]})"
    return "=" + "+".join(f"{col}{ rw }" for rw in filhos_ord)


def _regra_primaria(l: Linha, campo: str) -> str:
    if l.tipo == "folha":
        return "valor_contrato_incoerente" if campo == "valor_contrato" else "identidade_quebrada"
    return "divergência_financeira_agregada"


def _celula(med: Medicao, l: Linha, campo: str) -> str:
    return f"{med.colunas[campo]}{l.row}"


def _descricao_primaria(l: Linha, campo: str, regra: str) -> str:
    n = _NOMES[campo]
    if regra == "valor_contrato_incoerente":
        return "Valor contratado armazenado difere de quantidade contratada × preço unitário"
    if l.tipo == "folha":
        return {
            "val_med": "Medição atual armazenada difere de quantidade medida × preço unitário",
            "val_ac": "Acumulado atual armazenado difere de acumulado anterior + medição atual",
            "saldo": "Saldo contratual armazenado difere de valor contratado − acumulado atual",
        }.get(campo, f"Valor de {n} fora da identidade aritmética da linha")
    quem = "total geral da obra" if l.tipo == "total" else f"grupo {l.codigo}"
    return f"Valor de {n} no {quem} difere da soma dos itens subordinados"


def detectar(
    med: Medicao,
    anterior: Medicao | None = None,
    primarias_externas: dict[tuple[str, str], str] | None = None,
) -> list[Ocorrencia]:
    """Detecta ocorrências aritméticas primárias, efeitos em cascata e exceções/pendências contratuais."""
    calcular_valores(med, anterior=anterior)
    aba = C.MAIN_SHEET
    out: list[Ocorrencia] = []
    primarias: dict[tuple[str, str], Ocorrencia] = {}
    primarias_ids: dict[tuple[str, str], str] = dict(primarias_externas or {})
    ordem = _ordem(med)

    # 1) Erros primários: a célula viola sua própria identidade local
    for l in ordem:
        for campo in CAMPOS_CALC:
            if campo not in med.colunas or (l.codigo, campo) in primarias_ids:
                continue
            ref_local = l.local.get(campo)
            if ref_local is None:
                continue
            dif_local = _st(l, campo) - ref_local
            if abs(dif_local) <= _tol(l):
                continue
            esperado = l.recalc.get(campo)
            if esperado is None:
                esperado = ref_local
            dif = _st(l, campo) - esperado
            regra = _regra_primaria(l, campo)
            r = catalog.get(regra)
            cel = _celula(med, l, campo)
            f_orig = l.formula.get(campo) or ""
            f_esp = formula_esperada_item(med, l, campo)
            evid = f"armazenado={_st(l, campo):.2f} | ref_local={ref_local:.2f} | recalculado={esperado:.2f}"
            por_que = (
                f"A célula {cel} ({_NOMES[campo]}) apresenta {_st(l, campo):.2f}, enquanto a avaliação local "
                f"dos seus operandos indica {ref_local:.2f}"
                + (
                    f" e o recálculo independente completo resulta em {esperado:.2f} (contemplando também "
                    f"os ajustes das células precedentes)."
                    if abs(esperado - ref_local) > 0.005
                    else "."
                )
            )
            motivo_fv = (
                f"Referência parcial com operandos atuais: {ref_local:.2f}; recálculo independente completo: {esperado:.2f}."
                if abs(esperado - ref_local) > 0.005
                else (l.motivo_valor.get(campo, ""))
            )
            o = Ocorrencia(
                medicao=med.id,
                obra_id=med.obra_id,
                aba=aba,
                celula=cel,
                codigo_item=l.codigo,
                regra=regra,
                classe=r.classe,
                severidade=r.severidade,
                descricao=_descricao_primaria(l, campo, regra),
                evidencia=evid,
                campo=campo,
                valor_original=_st(l, campo),
                valor_referencia_local=ref_local,
                valor_esperado=esperado,
                diferenca=dif,
                sugestao=r.sugestao.format(celula=cel, esperado=f"{esperado:.2f}"),
                causa="primaria",
                id=ocorrencia_id(med.id, regra, aba, cel, campo),
                versao_regra=r.versao,
                formula_original=f_orig,
                formula_esperada=f_esp,
                por_que_aconteceu=por_que,
                motivo_formula_ou_valor=motivo_fv,
            )
            primarias[(l.codigo, campo)] = o
            primarias_ids[(l.codigo, campo)] = o.id
            out.append(o)

    # Grafo completo de raízes primárias: percorre precedentes mesmo através de primárias intermediárias
    memo: dict[tuple[str, str], list[str]] = {}

    def raizes(cod: str, campo: str) -> list[str]:
        k = (cod, campo)
        if k in memo:
            return memo[k]
        memo[k] = []
        ids: list[str] = []
        if k in primarias_ids:
            ids.append(primarias_ids[k])
        if cod in med.linhas:
            for d in dependencias_celula(med, med.linhas[cod], campo):
                ids.extend(raizes(*d))
        memo[k] = sorted(set(ids))
        return memo[k]

    # 2) Cascatas: fórmula/identidade local íntegra, porém valor difere do recálculo completo
    r_cas = catalog.get("valor_armazenado_diverge_do_recalculo")
    r_tot = catalog.get("total_vs_soma_das_folhas")
    for l in ordem:
        for campo in CAMPOS_CALC:
            if campo not in med.colunas or (l.codigo, campo) in primarias_ids:
                continue
            rec = l.recalc.get(campo)
            if rec is None:
                continue
            dif = _st(l, campo) - rec
            if abs(dif) <= _tol(l):
                continue
            raiz = raizes(l.codigo, campo)
            if not raiz:
                continue
            cel = _celula(med, l, campo)
            f_orig = l.formula.get(campo) or ""
            # Na linha TOTAL em contrato/anterior/medição, usa a regra específica sem duplicar ocorrência
            eh_total_folhas = l.tipo == "total" and campo in ("valor_contrato", "val_ant", "val_med")
            reg_obj = r_tot if eh_total_folhas else r_cas
            desc = (
                f"Total geral de {_NOMES[campo]} difere da soma recalculada de todos os serviços"
                if eh_total_folhas
                else f"Valor de {_NOMES[campo]} difere do recálculo independente por efeito de erro precedente"
            )
            por_que = (
                f"A fórmula de {cel} ({f_orig or 'soma local'}) está coerente com seus operandos imediatos, "
                f"mas recebe valores alterados pelas células de origem e resulta em {_st(l, campo):.2f} "
                f"em vez de {rec:.2f}."
            )
            ref_loc = (
                l.local_filhos.get(campo)
                if l.tipo != "folha" and l.local_filhos.get(campo) is not None
                else l.local.get(campo)
            )
            motivo_fv = (
                "A fórmula original desta célula está correta; a diferença decorre exclusivamente dos valores dependentes."
                if f_orig
                else "O valor coincide com a soma imediata armazenada, mas reflete divergência herdada de itens subordinados."
            )
            o = Ocorrencia(
                medicao=med.id,
                obra_id=med.obra_id,
                aba=aba,
                celula=cel,
                codigo_item=l.codigo,
                regra=reg_obj.id,
                classe=reg_obj.classe,
                severidade=reg_obj.severidade,
                descricao=desc,
                evidencia=f"armazenado={_st(l, campo):.2f} | recalculado={rec:.2f}",
                campo=campo,
                valor_original=_st(l, campo),
                valor_referencia_local=ref_loc,
                valor_esperado=rec,
                diferenca=dif,
                sugestao=reg_obj.sugestao.format(celula=cel, esperado=f"{rec:.2f}"),
                causa="cascata",
                causa_raiz_id=",".join(raiz),
                id=ocorrencia_id(med.id, reg_obj.id, aba, cel, campo),
                versao_regra=reg_obj.versao,
                formula_original=f_orig,
                formula_esperada=f_orig or formula_esperada_item(med, l, campo),
                por_que_aconteceu=por_que,
                motivo_formula_ou_valor=motivo_fv,
            )
            out.append(o)

    out.extend(_contrato_e_excecoes(med, aba))
    return out


def _contrato_e_excecoes(med: Medicao, aba: str) -> list[Ocorrencia]:
    out: list[Ocorrencia] = []
    H, L, O = (med.colunas.get(k) for k in ("valor_contrato", "val_ac", "saldo"))
    if not (H and L and O):
        return out

    def mk(regra, l, campo, desc, evid, dif, esperado=None, por_que="", motivo=""):
        r = catalog.get(regra)
        cel = f"{med.colunas[campo]}{l.row}"
        f_orig = l.formula.get(campo) or ""
        return Ocorrencia(
            medicao=med.id,
            obra_id=med.obra_id,
            aba=aba,
            celula=cel,
            codigo_item=l.codigo,
            regra=regra,
            classe=r.classe,
            severidade=r.severidade,
            descricao=desc,
            evidencia=evid,
            campo=campo,
            valor_original=_st(l, campo),
            valor_referencia_local=l.local.get(campo),
            valor_esperado=esperado,
            diferenca=dif,
            sugestao=r.sugestao.format(celula=cel, esperado=("" if esperado is None else f"{esperado:.2f}")),
            id=ocorrencia_id(med.id, regra, aba, cel, campo),
            versao_regra=r.versao,
            formula_original=f_orig,
            formula_esperada=f_orig,
            por_que_aconteceu=por_que or desc,
            motivo_formula_ou_valor=motivo,
        )

    for l in med.linhas.values():
        if l.tipo not in ("folha", "total"):
            continue
        h, ac, sd = _st(l, "valor_contrato"), _st(l, "val_ac"), _st(l, "saldo")
        if ac - h > TOL_ITEM:
            quem = "da obra" if l.tipo == "total" else f"do serviço {l.codigo}"
            out.append(
                mk(
                    "medido_acima_do_contrato",
                    l,
                    "val_ac",
                    f"Valor acumulado medido {quem} supera o valor contratado",
                    f"acumulado={ac:.2f} > contratado={h:.2f}",
                    ac - h,
                    h,
                    por_que=f"O acumulado medido ({ac:.2f}) ultrapassa o valor contratado vigente ({h:.2f}) em {ac - h:.2f}.",
                    motivo="Exige verificação de termo aditivo contratual antes de confirmar erro ou aprovar pagamento.",
                )
            )
        elif l.tipo == "folha" and h and ac and 0.005 <= abs(sd) <= TOL_ITEM:
            out.append(
                mk(
                    "resíduo_de_truncamento",
                    l,
                    "saldo",
                    "Saldo residual de centavo decorrente de truncamento em serviço 100% medido",
                    f"saldo={sd:.2f}",
                    None,
                    por_que=f"O serviço encontra-se integralmente medido e o saldo residual ({sd:.2f}) decorre do truncamento em duas casas decimais.",
                    motivo="Exceção legítima de arredondamento por TRUNC; não requer alteração.",
                )
            )
    return out
