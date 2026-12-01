"""Build the Gold semantic model. All list entries describe schema, never case data."""
from pathlib import Path

# Semantic column name -> (source column, TMDL type). Identifiers stay hidden.
K = "int64"
T = "string"
M = "decimal"
D = "dateTime"
B = "boolean"
TABLES = {
    "Obra": ("dim_obra", {"obra_key": ("obra_key", K)}),
    "Calendário": ("dim_data", {"data_key": ("data_key", K),
                                "Data": ("data_relatorio", D)}),
    "Medição": ("dim_medicao", {
        "medicao_key": ("medicao_key", K), "obra_key": ("obra_key", K),
        "periodo_fim_key": ("periodo_fim_key", K), "numero": ("numero", K),
        "Medição": ("rotulo", T),
    }),
    "Item": ("dim_item", {
        "item_key": ("item_key", K), "tipo": ("tipo", T), "Código": ("codigo", T),
        "Categoria": ("categoria_relatorio", T),
        "Serviço": ("servico_relatorio", T),
    }),
    "Regra": ("vw_catalogo_regra", {
        "regra_key": ("regra_key", K), "Regra": ("regra_id", T), "Título": ("titulo", T),
        "Versão": ("versao", T), "Tipo de verificação": ("categoria_relatorio", T),
        "O que verifica": ("explicacao", T), "Como funciona": ("como_funciona", T),
        "Por que é importante": ("por_que_importa", T), "Exemplo prático": ("exemplo_pratico", T),
        "Classe padrão": ("classe_padrao", T),
        "Severidade padrão": ("severidade_padrao", T), "Usa recálculo": ("usa_recalculo", B),
    }),
    "Classe": ("dim_classe", {"classe_key": ("classe_key", K), "classe_codigo": ("classe", T),
                              "Classe": ("rotulo", T)}),
    "Severidade": ("dim_severidade", {"severidade_key": ("severidade_key", K),
                                      "severidade_codigo": ("severidade", T), "Severidade": ("rotulo", T)}),
    "Causa": ("dim_causa", {"causa_key": ("causa_key", K), "causa_codigo": ("causa", T),
                            "Causa": ("rotulo", T)}),
    "Resumo": ("fact_medicao", {
        "medicao_key": ("medicao_key", K), "valor_medido_mes": ("valor_medido_mes", M),
        "valor_acumulado": ("valor_acumulado", M), "saldo": ("saldo", M),
        "contrato_total": ("contrato_total", M),
    }),
    "Valores": ("fact_valor_item", {
        "medicao_key": ("medicao_key", K), "item_key": ("item_key", K),
        **{c: (c, M) for c in ("valor_contrato", "val_med", "val_ac", "saldo",
                               "valor_contrato_recalc", "val_med_recalc", "val_ac_recalc", "saldo_recalc")},
    }),
    "Ocorrências": ("vw_detalhe_ocorrencia", {
        **{f"{k}_key": (f"{k}_key", K) for k in
           ("medicao", "item", "regra", "classe", "severidade", "causa")},
        "Ocorrência": ("ocorrencia_id", T), "Campo": ("campo", T), "Célula": ("celula", T),
        "Arquivo": ("arquivo", T), "Aba": ("aba", T), "Linha": ("linha", K),
        "Item na medição": ("codigo_item", T), "Código de serviço": ("codigo_servico_ref", T),
        "Categoria na medição": ("categoria_item", T), "Descrição do item": ("descricao_item", T),
        "Problema encontrado": ("inconsistencia", T), "Como revisar": ("recomendacao", T),
        "Fórmula original": ("formula_original", T), "Fórmula esperada": ("formula_para_revisao", T),
        "Base da fórmula esperada": ("base_formula", T),
        "Valor original": ("valor_original", M), "Original não numérico": ("original_nao_numerico", T),
        "Recálculo independente": ("valor_recalculado", M), "Referência da regra": ("referencia_regra", M),
        "Divergência financeira": ("divergencia_financeira", M), "Impacto contabilizado": ("impacto_auditado", M),
        "Causas raiz": ("causas_raiz", T), "Efeitos em cascata": ("efeitos_cascata", T),
        "Outras origens": ("outras_origens", T),
        "contabiliza_impacto": ("contabiliza_impacto", B),
        "impacto_contabilizado": ("impacto_contabilizado", M),
        "Localização": ("localizacao", T), "Por que aconteceu": ("por_que_aconteceu", T),
        "Fórmula na célula": ("formula_exibida", T), "Fórmula para revisão": ("formula_esperada_exibida", T),
        "Observação sobre fórmula e valor": ("motivo_exibido", T),
        "Valor na planilha": ("original_exibido", T), "Valor esperado": ("esperado_exibido", T),
        "Diferença (original − esperado)": ("diferenca_exibida", T),
        "Origem do problema": ("causas_exibidas", T), "Células afetadas": ("efeitos_exibidos", T),
    }),
    "Pendências": ("fact_pendencia_valor", {
        "medicao_key": ("medicao_key", K), "item_key": ("item_key", K),
        "Campo": ("campo", T), "situacao": ("situacao", T),
    }),
}

ESPERADO = "([valor_recalculado] ?? [referencia_regra])"


def _valor(expressao):
    """Texto M em pt-BR conforme o campo: percentual, reais ou número."""
    return f'''if List.Contains({{"qtd_ac", "qtd_ant", "saldo_pct"}}, [campo])
        then Number.ToText({expressao}, "P2", "pt-BR")
        else if [campo] <> null and (Text.StartsWith([campo], "val") or [campo] = "saldo")
        then "R$ " & Number.ToText({expressao}, "N2", "pt-BR")
        else Number.ToText({expressao}, "N2", "pt-BR")'''


REPORT_COLUMNS = {
    # Textos de leitura; os valores numéricos continuam no modelo para a reconciliação.
    "Ocorrências": (
        ("formula_exibida", '[formula_original] ?? "Sem fórmula na célula (valor digitado ou vazio)"', "text"),
        ("formula_esperada_exibida",
         '[formula_para_revisao] ?? "Não há fórmula esperada determinável: veja a observação"', "text"),
        ("original_exibido", f'''if [valor_original] <> null then ({_valor("[valor_original]")})
            else ([original_nao_numerico] ?? "Sem valor na célula")''', "text"),
        ("esperado_exibido", f'''if {ESPERADO} = null then "Indeterminável: veja a observação"
            else ({_valor(ESPERADO)})''', "text"),
        ("diferenca_exibida", '''if [divergencia_financeira] <> null
            then "R$ " & Number.ToText([divergencia_financeira], "N2", "pt-BR")
            else "Sem diferença financeira calculável"''', "text"),
        ("motivo_exibido", f'''[motivo_formula_ou_valor] ??
            (if [formula_para_revisao] = null or {ESPERADO} = null then [por_que_aconteceu]
             else "Compare a fórmula e o valor esperados com a planilha.")''', "text"),
        ("causas_exibidas", '''if [causas_raiz] = null then "Esta célula é a origem do problema."
            else Text.Combine(List.Transform(
                List.Select(Lines.FromText([causas_raiz]), each Text.Trim(_) <> ""),
                each let p = Text.Split(_, " · ") in
                    if List.Count(p) >= 4 then p{1} & " · " & List.Last(p) & " — " & p{2} else _), "#(lf)")''', "text"),
        ("efeitos_exibidos", '''if [celulas_dependentes] <> null
            then Text.Replace([celulas_dependentes], "; ", "#(lf)")
            else if [efeitos_cascata] <> null then Text.Combine(List.Transform(
                List.Select(Lines.FromText([efeitos_cascata]), each Text.Trim(_) <> ""),
                each let p = Text.Split(_, " · ") in
                    if List.Count(p) >= 4 then p{1} & " · " & List.Last(p) else _), "#(lf)")
            else "Nenhuma outra célula afetada registrada."''', "text"),
    ),
    "Calendário": (("data_relatorio", "if [data_key] = 0 then null else [data]", "nullable date"),),
    "Item": (
        ("categoria_relatorio", '''if [tipo] = "folha" and [codigo_pai] <> null then
            [codigo_pai] & " · " & ([descricao_pai] ?? "")
            else if List.Contains({"secao", "lote"}, [tipo]) then
            [codigo] & " · " & ([descricao] ?? "") else "Sem categoria"''', "text"),
        ("servico_relatorio", '''if [tipo] = "folha" then
            [codigo] & " · " & ([descricao] ?? "") else null''', "nullable text"),
    ),
    "Regra": (("categoria_relatorio", '''Record.FieldOrDefault(
        [estrutura = "Estrutura", formula = "Fórmulas", aritmetica = "Aritmética",
         referencia = "Referências", controle = "Controle financeiro",
         entre_medicoes = "Entre medições", contrato = "Contrato"], [categoria], [categoria])''', "text"),),
}

RELATIONSHIPS = (
    ("Medição", "obra_key", "Obra", "obra_key"),
    ("Medição", "periodo_fim_key", "Calendário", "data_key"),
    *((t, "medicao_key", "Medição", "medicao_key")
      for t in ("Resumo", "Valores", "Ocorrências", "Pendências")),
    *((t, "item_key", "Item", "item_key") for t in ("Valores", "Ocorrências", "Pendências")),
    *(("Ocorrências", c, t, c) for t, c in (
        ("Regra", "regra_key"), ("Classe", "classe_key"),
        ("Severidade", "severidade_key"), ("Causa", "causa_key"))),
)

# Gold and DAX retain four decimal places. Only the display rounds to cents.
MONEY = '"R$ "#,0.00;-"R$ "#,0.00;"R$ "0.00'
COUNT = "#,0"
MEASURES = {
    "Resumo": {
        "Medições": ("COALESCE(COUNTROWS('Resumo'), 0)", COUNT),
        "Medido oficial": ("""IF(COUNT('Resumo'[valor_medido_mes]) = COUNTROWS('Resumo'),
            SUM('Resumo'[valor_medido_mes]))""", MONEY),
    },
    "Valores": {
        "Itens de serviço": ("COALESCE(CALCULATE(COUNTROWS('Valores'), KEEPFILTERS('Item'[tipo] = \"folha\")), 0)", COUNT),
    },
    "Ocorrências": {
        "Total de ocorrências": ("COALESCE(COUNTROWS('Ocorrências'), 0)", COUNT),
        "Erros primários": ("""CALCULATE([Total de ocorrências],
            KEEPFILTERS('Classe'[classe_codigo] = "comprovado"), KEEPFILTERS('Causa'[causa_codigo] = "primaria"))""", COUNT),
        "Cascatas": ('CALCULATE([Total de ocorrências], KEEPFILTERS(\'Causa\'[causa_codigo] = "cascata"))', COUNT),
        **{display: (f'CALCULATE([Total de ocorrências], KEEPFILTERS(\'Classe\'[classe_codigo] = "{value}"))', COUNT)
           for display, value in (("Suspeitas", "suspeita"), ("Exceções legítimas", "excecao_legitima"),
                                   ("Validações contratuais", "depende_validacao_contratual"))},
        "Impactos contabilizados": ("""CALCULATE([Total de ocorrências],
            KEEPFILTERS('Ocorrências'[contabiliza_impacto] = TRUE()),
            KEEPFILTERS('Classe'[classe_codigo] = "comprovado"), KEEPFILTERS('Causa'[causa_codigo] = "primaria"))""", COUNT),
        "Impacto financeiro comprovado": ("""CALCULATE(SUM('Ocorrências'[impacto_contabilizado]),
            KEEPFILTERS('Ocorrências'[contabiliza_impacto] = TRUE()),
            KEEPFILTERS('Classe'[classe_codigo] = "comprovado"), KEEPFILTERS('Causa'[causa_codigo] = "primaria"))""", MONEY),
        "Primários críticos ou altos": ("""CALCULATE([Erros primários],
            KEEPFILTERS('Severidade'[severidade_codigo] IN {"critica", "alta"}))""", COUNT),
    },
    "Pendências": {
        "Campos sem valor na origem": ("COALESCE(COUNTROWS('Pendências'), 0)", COUNT),
        "Aguardando dados": ('CALCULATE([Campos sem valor na origem], KEEPFILTERS(\'Pendências\'[Situação] = "Aguardando dados"))', COUNT),
        "Aguardando contrato": ('CALCULATE([Campos sem valor na origem], KEEPFILTERS(\'Pendências\'[Situação] = "Aguardando contrato"))', COUNT),
        "Campos não aplicáveis": ('CALCULATE([Campos sem valor na origem], KEEPFILTERS(\'Pendências\'[Situação] = "Não se aplica"))', COUNT),
        "Campos pendentes": ("[Aguardando dados] + [Aguardando contrato]", COUNT),
        "Prioridade de revisão": ("""IF([Medições] = 0, BLANK(),
            SWITCH(TRUE(), [Primários críticos ou altos] > 0, "Alta · erro comprovado",
                [Validações contratuais] + [Aguardando contrato] > 0, "Revisar contrato",
                [Campos pendentes] > 0, "Completar dados",
                [Total de ocorrências] > [Exceções legítimas], "Revisar ocorrências", "Sem ação prioritária"))""", None),
    },
}

for name, field in (("Contrato oficial no corte", "contrato_total"),
                    ("Acumulado oficial no corte", "valor_acumulado"), ("Saldo oficial no corte", "saldo")):
    MEASURES["Resumo"][name] = (f"""VAR Corte = MAXX(FILTER('Resumo', TRUE()), RELATED('Medição'[numero]))
        VAR NoCorte = FILTER('Resumo', RELATED('Medição'[numero]) = Corte)
        RETURN IF(COUNTROWS(FILTER(NoCorte, NOT ISBLANK('Resumo'[{field}]))) = COUNTROWS(NoCorte),
            SUMX(NoCorte, 'Resumo'[{field}]))""", MONEY)

for label, column in (("Contrato", "valor_contrato"), ("Medido", "val_med"),
                      ("Acumulado", "val_ac"), ("Saldo", "saldo")):
    for kind, field in (("original", column), ("recalculado", column + "_recalc")):
        # For snapshots use the last measurement in the selected scope. A missing
        # amount in its scope suppresses the total instead of imputing zero.
        cut = ("VAR Corte = CALCULATE(MAXX('Valores', RELATED('Medição'[numero])), "
               "REMOVEFILTERS('Item'))\nVAR Selecao = FILTER('Valores', RELATED('Medição'[numero]) = Corte)\n"
               if column != "val_med" else "VAR Selecao = 'Valores'\n")
        MEASURES["Valores"][f"{label} {kind}"] = (cut + f"""VAR Servicos = FILTER(Selecao, RELATED('Item'[tipo]) = "folha")
            RETURN IF(COUNTROWS(FILTER(Servicos, NOT ISBLANK('Valores'[{field}]))) = COUNTROWS(Servicos),
                SUMX(Servicos, 'Valores'[{field}]))""", MONEY)
    MEASURES["Valores"][f"Δ {label.lower()}"] = (f"""IF(NOT ISBLANK([{label} original]) &&
        NOT ISBLANK([{label} recalculado]), [{label} original] - [{label} recalculado])""", MONEY)

# Totais oficiais (linhas de total das planilhas) x soma independente dos serviços. Os filtros de
# categoria e serviço não se aplicam: o total oficial não existe por serviço.
MEASURES["Valores"]["Total medido recalculado"] = (
    "CALCULATE([Medido recalculado], REMOVEFILTERS('Item'))", MONEY)
MEASURES["Valores"]["Diferença do total medido"] = ("""IF(NOT ISBLANK([Medido oficial]) &&
    NOT ISBLANK([Total medido recalculado]), [Medido oficial] - [Total medido recalculado])""", MONEY)
MEASURES["Valores"]["Acumulado recalculado no corte"] = (
    "CALCULATE([Acumulado recalculado], REMOVEFILTERS('Item'))", MONEY)
MEASURES["Valores"]["Diferença do acumulado no corte"] = ("""IF(NOT ISBLANK([Acumulado oficial no corte]) &&
    NOT ISBLANK([Acumulado recalculado no corte]), [Acumulado oficial no corte] - [Acumulado recalculado no corte])""", MONEY)

MEASURES["Valores"]["Serviços sem par medido"] = ("""COALESCE(COUNTROWS(FILTER('Valores',
    RELATED('Item'[tipo]) = "folha" &&
    (ISBLANK('Valores'[val_med]) || ISBLANK('Valores'[val_med_recalc])))), 0)""", COUNT)


# Seletor de ocorrência (tabela desconectada) e medidas do detalhe. A ocorrência exibida é a escolhida no
# seletor; sem escolha, a única ocorrência do filtro (drill-through). Qualquer outro caso mostra a instrução.
SELECAO = "Seleção de ocorrência"
INSTRUCAO = "Selecione uma ocorrência no seletor ou use o drill-through da página Inconsistências."
ORIGEM_DAX = """VAR Escolha = SELECTEDVALUE('Seleção de ocorrência'[ocorrencia_id])
VAR Registro = IF(COUNTROWS('Ocorrências') = 1, MAX('Ocorrências'[Ocorrência]))
RETURN SWITCH(TRUE(),
    NOT ISBLANK(Escolha) && NOT ISBLANK(Registro) && Escolha <> Registro,
        "Seletor ativo, diferente do registro clicado: limpe o seletor (borracha) para ver o registro.",
    NOT ISBLANK(Escolha), "Exibindo a ocorrência escolhida no seletor.",
    NOT ISBLANK(Registro), "Exibindo a ocorrência do registro (drill-through).",
    "Escolha ou pesquise: medição · aba · célula · regra.")"""
SELECAO_DAX = """VAR Base = ADDCOLUMNS(
    SELECTCOLUMNS('Ocorrências', "id", 'Ocorrências'[Ocorrência], "loc", 'Ocorrências'[Localização],
        "tit", RELATED('Regra'[Título])),
    "rot", [loc] & " · " & [tit])
RETURN SELECTCOLUMNS(Base, "ocorrencia_id", [id],
    "Ocorrência", [rot] & IF(COUNTROWS(FILTER(Base, [rot] = EARLIER([rot]))) > 1, " · " & RIGHT([id], 4), ""))"""


def _detalhe(expressao, vazio='"—"'):
    return f"""VAR Escolha = SELECTEDVALUE('{SELECAO}'[ocorrencia_id])
RETURN IF(NOT ISBLANK(Escolha),
    COALESCE(MAXX(FILTER(ALL('Ocorrências'), 'Ocorrências'[Ocorrência] = Escolha), {expressao}), {vazio}),
    IF(COUNTROWS('Ocorrências') = 1, COALESCE(MAXX('Ocorrências', {expressao}), {vazio}), {vazio}))"""


DETAIL_MEASURES = {SELECAO: {
    "Localização": (_detalhe("'Ocorrências'[Localização]", f'"{INSTRUCAO}"'), None),
    "Descrição do item": (_detalhe("'Ocorrências'[Descrição do item]"), None),
    "Regra aplicada": (_detalhe("RELATED('Regra'[Título])"), None),
    "Classe da ocorrência": (_detalhe("RELATED('Classe'[Classe])"), None),
    "Causa da ocorrência": (_detalhe("RELATED('Causa'[Causa])"), None),
    "Severidade da ocorrência": (_detalhe("RELATED('Severidade'[Severidade])"), None),
    **{name: (_detalhe(f"'Ocorrências'[{name}]"), None) for name in (
        "Problema encontrado", "Por que aconteceu", "Fórmula na célula", "Fórmula para revisão",
        "Observação sobre fórmula e valor", "Valor na planilha", "Valor esperado",
        "Diferença (original − esperado)", "Origem do problema", "Células afetadas", "Como revisar")},
    "Ocorrência exibida": (ORIGEM_DAX, None),
}}
# Rótulo curto no cabeçalho das tabelas; o nome da medida segue único no modelo.
DISPLAY_NAMES = {"Classe da ocorrência": "Classe", "Causa da ocorrência": "Causa",
                 "Severidade da ocorrência": "Severidade"}
ALL_MEASURES = {t: {**MEASURES.get(t, {}), **DETAIL_MEASURES.get(t, {})} for t in {*MEASURES, *DETAIL_MEASURES}}

CALCULATED_COLUMNS = {"Pendências": (("Situação", """VAR Tipo = RELATED('Item'[tipo])
RETURN SWITCH(TRUE(),
    'Pendências'[situacao] = "pendente_contratual", "Aguardando contrato",
    'Pendências'[situacao] = "pendente_dados" && Tipo <> "folha" &&
        'Pendências'[Campo] IN {"preco", "qtd_contrato"}, "Não se aplica",
    'Pendências'[situacao] = "pendente_dados", "Aguardando dados")"""),)}


def write_model(root: Path, server: str, database: str, write_json):
    root.mkdir()
    definition = root / "definition"
    tables = definition / "tables"
    tables.mkdir(parents=True)
    write_json(root / "definition.pbism", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {},
    })
    (definition / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1604\n", encoding="utf-8")
    refs = "".join(f"\nref table '{table}'" for table in (*TABLES, SELECAO))
    (definition / "model.tmdl").write_text(
        "model Model\n\tculture: pt-BR\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: pt-BR\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n"
        + refs + "\n", encoding="utf-8")
    relationships = []
    for number, (fact, key, dim, target) in enumerate(RELATIONSHIPS, 1):
        relationships.append(
            f"relationship 19378efe-e3ba-4045-a54c-{number:012d}\n"
            f"\tfromColumn: '{fact}'.{key}\n\ttoColumn: '{dim}'.{target}\n")
    (definition / "relationships.tmdl").write_text("\n".join(relationships), encoding="utf-8")

    def m_text(value):
        return '"' + value.replace('"', '""') + '"'

    for table, (source, columns) in TABLES.items():
        elements = [f"table '{table}'"]
        for name, (dax, fmt) in ALL_MEASURES.get(table, {}).items():
            expression = "\n".join("\t\t\t" + line.strip() for line in dax.splitlines())
            elements.append(f"\tmeasure '{name}' =\n{expression}" + (f"\n\t\tformatString: {fmt}" if fmt else ""))
        for name, (_, dtype) in columns.items():
            text = f"\tcolumn '{name}'\n\t\tdataType: {dtype}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {name}"
            if name == "Medição":
                text += "\n\t\tsortByColumn: numero"
            if name == "Data":
                text += "\n\t\tformatString: dd/MM/yyyy"
            if name in {"Divergência financeira", "Impacto contabilizado"}:
                text += f"\n\t\tformatString: {MONEY}"
            if name in {"Valor original", "Recálculo independente", "Referência da regra"}:
                text += "\n\t\tformatString: #,0.####"
            if name == name.lower():
                text += "\n\t\tisHidden"
            elements.append(text)
        for name, dax in CALCULATED_COLUMNS.get(table, ()):
            expression = "\n".join("\t\t\t" + line.strip() for line in dax.splitlines())
            elements.append(f"\tcolumn '{name}' =\n{expression}\n\t\tdataType: string\n\t\tsummarizeBy: none")
        steps = [f"Source = Sql.Database({m_text(server)}, {m_text(database)}, [CreateNavigationProperties = false])",
                 f'Gold = Source{{[Schema = "gold", Item = {m_text(source)}]}}[Data]']
        previous = "Gold"
        for index, (name, expression, m_type) in enumerate(REPORT_COLUMNS.get(table, ())):
            step = f"Derived{index}"
            steps.append(f"{step} = Table.AddColumn({previous}, {m_text(name)}, "
                         f"each {' '.join(expression.split())}, type {m_type})")
            previous = step
        selected = ", ".join(m_text(original) for original, _ in columns.values())
        steps.append(f"Columns = Table.SelectColumns({previous}, {{{selected}}})")
        previous = "Columns"
        renames = ", ".join(f"{{{m_text(original)}, {m_text(name)}}}"
                            for name, (original, _) in columns.items() if original != name)
        if renames:
            steps.append(f"Aliased = Table.RenameColumns(Columns, {{{renames}}})")
            previous = "Aliased"
        currency = ", ".join(f"{{{m_text(name)}, Currency.Type}}"
                             for name, (_, dtype) in columns.items() if dtype == M)
        if currency:
            steps.append(f"Amounts = Table.TransformColumnTypes({previous}, {{{currency}}})")
            previous = "Amounts"
        m = ",\n\t\t\t    ".join(steps)
        elements.append(f"\tpartition '{table}' = m\n\t\tmode: import\n\t\tsource =\n"
                        f"\t\t\tlet {m}\n\t\t\tin {previous}")
        (tables / f"{table}.tmdl").write_text("\n\n".join(elements) + "\n", encoding="utf-8")

    elements = [f"table '{SELECAO}'"]
    for name, (dax, _) in DETAIL_MEASURES[SELECAO].items():
        expression = "\n".join("\t\t\t" + line.strip() for line in dax.splitlines())
        elements.append(f"\tmeasure '{name}' =\n{expression}")
    elements.append("\tcolumn ocorrencia_id\n\t\tdataType: string\n\t\tsummarizeBy: none\n\t\tisHidden"
                    "\n\t\tsourceColumn: ocorrencia_id")
    elements.append("\tcolumn 'Ocorrência'\n\t\tdataType: string\n\t\tsummarizeBy: none"
                    "\n\t\tsourceColumn: Ocorrência")
    expression = "\n".join("\t\t\t" + line.strip() for line in SELECAO_DAX.splitlines())
    elements.append(f"\tpartition '{SELECAO}' = calculated\n\t\tmode: import\n\t\tsource =\n{expression}")
    (tables / f"{SELECAO}.tmdl").write_text("\n\n".join(elements) + "\n", encoding="utf-8")
