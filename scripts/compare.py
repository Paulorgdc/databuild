"""Regras de consistência e continuidade contábil entre medições consecutivas.

Identificam cada serviço pelo código hierárquico do item. Mudanças de escopo ou cadastro
(serviço suprimido, incluído ou com parâmetros contratuais alterados) dependem de
validação contratual documental. Já a descontinuidade do acumulado anterior em serviço
de cadastro inalterado constitui inconsistência contábil comprovada frente ao acumulado
recalculado da medição precedente.
"""
from __future__ import annotations

import catalog
import reader as C
import recalc
from catalog import PARAMETROS
from model import Linha, Medicao, Ocorrencia, ocorrencia_id

TOL = PARAMETROS["tolerancia_item"]
CAMPOS_CADASTRO = (
    ("qtd_contrato", "quantidade contratada"),
    ("preco", "preço unitário"),
    ("valor_contrato", "valor de contrato"),
)


def _st(l: Linha, campo: str) -> float:
    return l.armazenado.get(campo) or 0.0


def _oc(
    med: Medicao,
    regra: str,
    l: Linha | None,
    campo: str,
    desc: str,
    evid: str,
    codigo: str,
    original=None,
    ref_local=None,
    esperado=None,
    dif=None,
    classe_override: str | None = None,
    por_que: str = "",
    motivo: str = "",
) -> Ocorrencia:
    r = catalog.get(regra)
    col = med.colunas.get(campo, "")
    cel = f"{col}{l.row}" if l is not None and col else ""
    f_orig = (l.formula.get(campo) or "") if l is not None else ""
    return Ocorrencia(
        medicao=med.id,
        obra_id=med.obra_id,
        aba=C.MAIN_SHEET,
        celula=cel,
        codigo_item=codigo,
        regra=regra,
        classe=classe_override or r.classe,
        severidade=r.severidade,
        descricao=desc,
        evidencia=evid,
        campo=campo,
        valor_original=original,
        valor_referencia_local=ref_local,
        valor_esperado=esperado,
        diferenca=dif,
        sugestao=r.sugestao.format(celula=cel or codigo, esperado="" if esperado is None else f"{esperado:.2f}"),
        causa="primaria",
        id=ocorrencia_id(med.id, regra, C.MAIN_SHEET, cel or codigo, campo + ":" + codigo),
        versao_regra=r.versao,
        formula_original=f_orig,
        formula_esperada="",
        por_que_aconteceu=por_que or desc,
        motivo_formula_ou_valor=motivo,
    )


def _anterior(o: Ocorrencia, med: Medicao, linha: Linha, campos):
    o.referencias.extend(
        (med.id, C.MAIN_SHEET, f"{med.colunas[campo]}{linha.row}", "anterior")
        for campo in campos
        if campo in med.colunas
    )
    return o


def comparar(ant: Medicao, atu: Medicao) -> list[Ocorrencia]:
    """Compara `atu` contra a medição imediatamente anterior `ant`."""
    if not any(l.recalc for l in ant.folhas()):
        recalc.calcular_valores(ant)
    fa = {l.codigo: l for l in ant.folhas()}
    fb = {l.codigo: l for l in atu.folhas()}
    out: list[Ocorrencia] = []

    for cod in sorted(set(fa) - set(fb), key=lambda c: fa[c].row):
        x = fa[cod]
        pai = atu.linhas.get(x.pai) if x.pai else None
        mant = None
        if pai is not None and pai.filhos is not None:
            mant = _st(pai, "val_ant") - sum(_st(atu.linhas[c], "val_ant") for c in pai.filhos if c in atu.linhas)
        a_ac = x.recalc.get("val_ac") if x.recalc.get("val_ac") is not None else _st(x, "val_ac")
        ev = f"{ant.id}: {x.descricao[:40]} | contrato={_st(x, 'valor_contrato'):.2f} acumulado={a_ac:.2f}"
        if mant is not None and abs(mant) > TOL:
            ev += f" | AC ANTERIOR do grupo {pai.codigo} excede em {mant:.2f} a soma dos serviços restantes"
        o = _oc(
            atu,
            "item_removido_entre_medicoes",
            pai,
            "val_ant",
            f"Serviço {cod} existia em {ant.id} e não consta em {atu.id}",
            ev,
            cod,
            original=a_ac,
            dif=mant,
            por_que=f"O serviço {cod} constava em {ant.id} e foi suprimido em {atu.id}.",
            motivo="Depende de validação documental de termo aditivo ou supressão contratual.",
        )
        out.append(_anterior(o, ant, x, ("val_ac", "valor_contrato")))

    for cod in sorted(set(fb) - set(fa), key=lambda c: fb[c].row):
        y = fb[cod]
        o = _oc(
            atu,
            "item_incluido_entre_medicoes",
            y,
            "valor_contrato",
            f"Serviço {cod} incluído em {atu.id} sem constar em {ant.id}",
            f"{y.descricao[:40]} | contrato={_st(y, 'valor_contrato'):.2f}",
            cod,
            original=_st(y, "valor_contrato"),
            por_que=f"O serviço {cod} aparece em {atu.id} sem existir na planilha {ant.id}.",
            motivo="Depende de confirmação de termo aditivo contratual para inclusão de novo serviço.",
        )
        out.append(o)

    for cod in sorted(set(fa) & set(fb), key=lambda c: fb[c].row):
        x, y = fa[cod], fb[cod]
        mud = []
        for campo, nome in CAMPOS_CADASTRO:
            a, b = x.armazenado.get(campo), y.armazenado.get(campo)
            if a is not None and b is not None and abs(a - b) > 1e-6:
                mud.append((campo, f"{nome}: {a:g} → {b:g}"))
        if x.unidade != y.unidade:
            mud.append(("qtd_contrato", f"unidade: {x.unidade!r} → {y.unidade!r}"))
        if x.servico != y.servico:
            mud.append(("qtd_contrato", f"código de serviço: {x.servico!r} → {y.servico!r}"))
        if mud:
            o = _oc(
                atu,
                "cadastro_alterado_entre_medicoes",
                y,
                mud[0][0],
                f"Parâmetros contratuais do serviço {cod} mudaram entre {ant.id} e {atu.id}",
                "; ".join(t for _, t in mud),
                cod,
                por_que=f"Foram alterados atributos contratuais do serviço {cod} desde {ant.id} ({'; '.join(t for _, t in mud)}).",
                motivo="Depende de validação de termo aditivo ou apostilamento contratual.",
            )
            out.append(_anterior(o, ant, x, dict(mud)))

        a_st = _st(x, "val_ac")
        a_rec = x.recalc.get("val_ac")
        alvo = a_rec if a_rec is not None else a_st
        b_m = _st(y, "val_ant")
        if abs(alvo - b_m) > TOL:
            cls_ov = "depende_validacao_contratual" if mud else None
            cel_ant = f"{ant.colunas.get('val_ac', 'L')}{x.row}"
            cel_atu = f"{atu.colunas.get('val_ant', 'M')}{y.row}"
            if y.armazenado.get("val_ant") is None and abs(a_st) <= TOL and alvo > TOL:
                por_que = (
                    f"Na {ant.id}, o serviço {cod} apurou acumulado recalculado de {alvo:.2f} "
                    f"(embora {cel_ant} estivesse vazia/zerada); ao abrir a {atu.id}, {cel_atu} ficou em branco, "
                    f"suprimindo {alvo:.2f} do histórico acumulado."
                )
            else:
                por_que = (
                    f"O acumulado anterior informado em {cel_atu} na {atu.id} ({b_m:.2f}) difere do acumulado final "
                    f"apurado para {cod} na {ant.id} ({alvo:.2f}), gerando diferença de {b_m - alvo:.2f}."
                )
            motivo = (
                "Como o acumulado anterior é dado transportado entre boletins (sem fórmula intra-planilha), "
                f"o valor esperado ({alvo:.2f}) vem do acumulado recalculado de {ant.id}!{cel_ant}."
            )
            evid = (
                f"{ant.id} acumulado_armazenado={a_st:.2f} acumulado_recalculado={alvo:.2f} | "
                f"{atu.id} anterior={b_m:.2f}"
            )
            o = _oc(
                atu,
                "acumulado_anterior_descontinuo",
                y,
                "val_ant",
                f"Acumulado anterior de {cod} na {atu.id} difere do acumulado final da {ant.id}",
                evid,
                cod,
                original=b_m,
                ref_local=a_st,
                esperado=alvo,
                dif=b_m - alvo,
                classe_override=cls_ov,
                por_que=por_que,
                motivo=motivo,
            )
            out.append(_anterior(o, ant, x, ("val_ac",)))
    return out


def comparar_todas(meds: list[Medicao]) -> list[Ocorrencia]:
    meds_ord = sorted(meds, key=lambda m: m.numero)
    for idx, med in enumerate(meds_ord):
        ant = meds_ord[idx - 1] if idx > 0 and meds_ord[idx - 1].obra_id == med.obra_id and med.numero == meds_ord[idx - 1].numero + 1 else None
        recalc.calcular_valores(med, anterior=ant)
    out: list[Ocorrencia] = []
    for a, b in zip(meds_ord, meds_ord[1:]):
        if a.obra_id == b.obra_id:
            out.extend(comparar(a, b))
    return out
