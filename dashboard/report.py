"""Author the PBIR pages from presentation metadata and field bindings."""
import hashlib

from dashboard.model import ALL_MEASURES as MEASURES, DISPLAY_NAMES, MONEY, SELECAO

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report"
NAVY = "#122640"
INK = "#162C47"
TEAL = "#087F78"
BLUE = "#225E9C"
AMBER = "#A85B13"
PLUM = "#755287"
RED = "#A63A3A"
MUTED = "#4B647B"
PAPER = "#EDF3F7"
WHITE = "#FFFFFF"
EDGE = "#D5E0E9"
W, H = 1360, 820

PAGES = (
    ("overview", "Visão geral", "Medições publicadas e qualidade dos dados"),
    ("finance", "Análise financeira", "Totais oficiais das planilhas × soma recalculada dos serviços • diferença = oficial menos recalculado"),
    ("findings", "Inconsistências", "Erros comprovados, efeitos em cascata e casos que exigem revisão"),
    ("review", "Auditoria e decisão", "Priorize erros de alta severidade e acompanhe o que ainda depende de validação"),
    ("catalog", "Catálogo de regras", "Consulte o que cada regra verifica e filtre pelo tipo de verificação"),
    ("detail", "Detalhe da ocorrência", "Localize a evidência na planilha e confira o que precisa ser revisado"),
)
NAVIGATION = PAGES[:-1]


def ident(value):
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def expr(value):
    if isinstance(value, bool):
        value = str(value).lower()
    elif isinstance(value, int):
        value = f"{value}D"
    else:
        value = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": value}}}


def color(value):
    return {"solid": {"color": expr(value)}}


def style(**properties):
    return [{"properties": properties}]


def schema(kind, version="1.0.0"):
    return f"{SCHEMA}/definition/{kind}/{version}/schema.json"


def field(table, name):
    return (table, name)


def projection(binding, source=None):
    table, name = binding
    kind = "Measure" if name in MEASURES.get(table, {}) else "Column"
    ref = {"Entity": table} if source is None else {"Source": source}
    shown = {"displayName": DISPLAY_NAMES[name]} if kind == "Measure" and name in DISPLAY_NAMES else {}
    return {
        "field": {kind: {"Expression": {"SourceRef": ref}, "Property": name}},
        "queryRef": f"{table}.{name}", "nativeQueryRef": name, **shown,
    }


class Page:
    def __init__(self, root, key, title, description, write_json):
        self.root = root
        self.key = key
        self.write_json = write_json
        self.index = 0
        page = {
            "$schema": schema("page"), "name": ident(key), "displayName": title,
            "displayOption": "FitToPage", "width": W, "height": H,
            "objects": {"background": style(color=color(PAPER), transparency=expr(0))},
        }
        if key == "detail":
            binding = projection(("Ocorrências", "Ocorrência"))["field"]
            filter_name = ident("detail/drill-filter")
            page.update({
                "visibility": "HiddenInViewMode",
                "filterConfig": {"filters": [{
                    "name": filter_name, "field": binding, "type": "Categorical", "howCreated": "Drillthrough",
                }]},
                "pageBinding": {
                    "name": ident("detail/drill"), "type": "Drillthrough", "acceptsFilterContext": "None",
                    "parameters": [{"name": ident("detail/occurrence"), "boundFilter": filter_name,
                                    "fieldExpr": binding, "asAggregation": False}],
                },
            })
        write_json(root / "page.json", page)
        self.banner("header", (0, 0, W, 120), NAVY, [
            ("DataBuild  /  Construtora Horizontes", 15, "#A5DCD5"),
            (title, 31, WHITE), (description, 15, "#D7E5EF"),
        ])
        if key == "detail":
            self.navigation(0, "findings", "← Voltar ao registro", action_type="Back")
            self.visual("selector", "slicer", (288, 128, 1048, 42), query={"Values": [(SELECAO, "Ocorrência")]},
                        alt="Selecionar ocorrência por medição, aba, célula e regra",
                        objects={"data": style(mode=expr("Dropdown")),
                                 "header": style(show=expr(False)),
                                 "selection": style(singleSelect=expr(True), selectAllCheckboxEnabled=expr(False)),
                                 "general": style(selfFilterEnabled=expr(True))})
        else:
            for index, (target, label, _) in enumerate(NAVIGATION):
                self.navigation(index, target, label)

    def visual(self, key, kind, bounds, *, title=None, query=None, objects=None,
               chrome=True, background=WHITE, alt=None, descending=None, require_rows=None, action=None):
        name = ident(f"{self.key}/{key}")
        self.index += 1
        x, y, w, h = bounds
        visual = {"visualType": kind}
        if query:
            visual["query"] = {"queryState": {
                role: {"projections": [projection(b) for b in bindings]} for role, bindings in query.items()
            }}
            if descending:
                visual["query"]["sortDefinition"] = {
                    "sort": [{"field": projection(descending)["field"], "direction": "Descending"}],
                    "isDefaultSort": False,
                }
        if objects:
            visual["objects"] = objects
        container = {
            "background": style(show=expr(chrome), color=color(background), transparency=expr(0)),
            "border": style(show=expr(chrome and background == WHITE), color=color(EDGE), radius=expr(6)),
            "padding": style(**{side: expr(8 if kind == "slicer" else 12 if chrome else 4)
                               for side in ("top", "bottom", "left", "right")}),
        }
        if title:
            container["title"] = style(show=expr(True), text=expr(title), fontColor=color(INK),
                                        fontFamily=expr("Segoe UI Semibold"), fontSize=expr(12))
        if alt or title:
            container["general"] = style(altText=expr(alt or title))
        if action:
            container["visualLink"] = action
        visual["visualContainerObjects"] = container
        payload = {
            "$schema": schema("visualContainer", "2.9.0"), "name": name,
            "position": {"x": x, "y": y, "z": self.index * 1000, "width": w, "height": h,
                         "tabOrder": self.index * 1000},
            "visual": visual,
        }
        if require_rows:
            payload["filterConfig"] = {"filters": [{
                "name": "Filter" + name, "field": projection(require_rows)["field"],
                "type": "Advanced", "howCreated": "User", "isHiddenInViewMode": True,
                "filter": {"Version": 2, "From": [{"Name": "f", "Entity": require_rows[0], "Type": 0}],
                           "Where": [{"Condition": {"Comparison": {
                               "ComparisonKind": 1,
                               "Left": projection(require_rows, source="f")["field"],
                               "Right": {"Literal": {"Value": "0D"}},
                           }}}]},
            }]}
        self.write_json(self.root / "visuals" / name / "visual.json", payload)

    def navigation(self, index, target, label, action_type="PageNavigation"):
        active = self.key == target
        width = (W - 48 - 12 * (len(NAVIGATION) - 1)) // len(NAVIGATION)
        text = {"show": expr(True), "text": expr(label), "fontSize": expr(12),
                "fontFamily": expr("Segoe UI Semibold"), "fontColor": color(WHITE if active else INK),
                "horizontalAlignment": expr("center")}
        fill = {"show": expr(True), "fillColor": color(TEAL if active else WHITE)}
        shape = {"tileShape": expr("rectangleRounded"), "roundEdge": expr(6)}
        icon = {"show": expr(False), "placement": expr("left")}
        action = {"show": expr(True), "type": expr(action_type), "tooltip": expr(label)}
        if action_type == "PageNavigation":
            action["navigationSection"] = expr(ident(target))
        self.visual(f"nav-{target}", "actionButton", (24 + index * (width + 12), 128, width, 42),
                    alt=label, chrome=False, action=style(**action), objects={
                        key: [{"properties": properties}, {"properties": properties,
                              "selector": {"id": "default"}}]
                        for key, properties in (("text", text), ("fill", fill), ("shape", shape), ("icon", icon))
                    })

    def banner(self, key, bounds, background, lines):
        self.visual(key, "textbox", bounds, background=background, objects={
            "general": style(paragraphs=[{"textRuns": [{"value": text, "textStyle": {
                "fontFamily": "Segoe UI Semibold", "fontSize": f"{size}px", "color": fg,
            }}]} for text, size, fg in lines]),
        })

    def filters(self, *columns, per_row=6):
        slots = min(len(columns), per_row)
        width = (W - 48 - 12 * (slots - 1)) // slots
        height = 80 if len(columns) <= per_row else 70
        for index, binding in enumerate(columns):
            row, col = divmod(index, per_row)
            self.visual(f"filter-{index}", "slicer",
                        (24 + col * (width + 12), 180 + row * (height + 6), width, height),
                        query={"Values": [binding]}, alt=f"Filtrar por {binding[1]}",
                        objects={"data": style(mode=expr("Dropdown")),
                                 "header": style(show=expr(True), fontColor=color(INK))})

    def cards(self, *measures, y=274, height=104, colors=(), tag="card"):
        width = (W - 48 - 12 * (len(measures) - 1)) // len(measures)
        for index, (binding, label) in enumerate(measures):
            currency = MEASURES[binding[0]][binding[1]][1] == MONEY
            shade = colors[index] if colors else TEAL
            labels = {"color": color(shade), "fontSize": expr(22 if currency else 24),
                      "labelDisplayUnits": expr(1)}
            if currency:
                labels["labelPrecision"] = expr(2)
            self.visual(f"{tag}-{index}", "card", (24 + index * (width + 12), y, width, height),
                        title=label, query={"Values": [binding]}, objects={
                            "labels": style(**labels),
                            "categoryLabels": style(show=expr(False)),
                        })

    def table(self, key, bounds, title, *columns, descending=None, require_rows=None, widths=(), size=11,
              plain=False, bare=False):
        # plain: sem título; o cabeçalho da coluna vira o rótulo do campo, para sobrar espaço ao texto.
        header = (WHITE, WHITE, 8) if bare else (WHITE, MUTED, 10) if plain else (NAVY, WHITE, 11)
        self.visual(key, "tableEx", bounds, title=None if plain or bare else title, alt=title,
                    query={"Values": columns},
                    descending=descending, require_rows=require_rows, objects={
                        "columnHeaders": style(autoSizeColumnWidth=expr(not widths), wordWrap=expr(bool(widths)),
                                               columnAdjustment=expr("growToFit"),
                                               backColor=color(header[0]), fontColor=color(header[1]),
                                               fontSize=expr(header[2])),
                        "values": style(backColorPrimary=color(WHITE), backColorSecondary=color("#F3F7FA"),
                                        fontColorPrimary=color(INK), fontColorSecondary=color(INK),
                                        fontSize=expr(size),
                                        wordWrap=expr(bool(widths))),
                        **({"total": style(totals=expr(False)), "columnWidth": [
                            {"properties": {"value": expr(width)},
                             "selector": {"metadata": projection(binding)["queryRef"]}}
                            for binding, width in zip(columns, widths, strict=True)
                        ]} if widths else {}),
                    })

    def chart(self, key, kind, bounds, title, category, *series, colors, descending=None, require_rows,
              compact=False):
        # compact: barras finas e sem eixo de valores, para todas as categorias caberem sem rolagem.
        axis = {"showAxisTitle": expr(False)}
        if compact:
            axis.update(preferredCategoryWidth=expr(20), innerPadding=expr(10))
        if len(series) == 1:
            points = style(defaultColor=color(colors[0]))
        else:
            points = [
                {"properties": {"fill": color(shade)}, "selector": {"metadata": projection(binding)["queryRef"]}}
                for binding, shade in zip(series, colors, strict=True)
            ]
        self.visual(key, kind, bounds, title=title, query={"Category": [category], "Y": series},
                    descending=descending, require_rows=require_rows, objects={
                        "categoryAxis": style(**axis),
                        "valueAxis": style(show=expr(not compact), showAxisTitle=expr(False),
                                           labelDisplayUnits=expr(1)),
                        **({"labels": style(show=expr(True), labelDisplayUnits=expr(1))} if compact else {}),
                        "legend": style(show=expr(len(series) > 1)),
                        "dataPoint": points,
                    })


def write_report(root, write_json):
    write_json(root / "definition.pbir", {
        "$schema": f"{SCHEMA}/definitionProperties/2.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": "../DataBuild.SemanticModel"}},
    })
    definition = root / "definition"
    write_json(definition / "version.json", {"$schema": schema("versionMetadata"), "version": "2.0.0"})
    write_json(definition / "report.json", {
        "$schema": schema("report"), "layoutOptimization": "None", "themeCollection": {
            "baseTheme": {"name": "CY24SU06", "reportVersionAtImport": "5.55", "type": "SharedResources"},
        },
    })
    pages = definition / "pages"
    order = [ident(key) for key, _, _ in PAGES]
    write_json(pages / "pages.json", {"$schema": schema("pagesMetadata"), "pageOrder": order, "activePageName": order[0]})
    overview, finance, findings, review, catalog, detail = [
        Page(pages / ident(key), key, title, desc, write_json) for key, title, desc in PAGES
    ]
    med = field("Medição", "Medição")
    date = field("Calendário", "Data")
    category = field("Item", "Categoria")
    service = field("Item", "Serviço")
    code = field("Item", "Código")
    class_ = field("Classe", "Classe")
    sev = field("Severidade", "Severidade")
    rule = field("Regra", "Regra")
    title = field("Regra", "Título")
    rule_type = field("Regra", "Tipo de verificação")
    explanation = field("Regra", "O que verifica")
    cause = field("Causa", "Causa")

    def summary(name): return field("Resumo", name)
    def values(name): return field("Valores", name)
    def issue(name): return field("Ocorrências", name)
    def pending(name): return field("Pendências", name)

    total = issue("Total de ocorrências")
    primary = issue("Erros primários")
    cascades = issue("Cascatas")
    contract = issue("Validações contratuais")
    impacts = issue("Impactos contabilizados")
    financial_impact = issue("Impacto financeiro comprovado")
    measurements = summary("Medições")
    service_count = values("Itens de serviço")
    pending_count = pending("Campos pendentes")
    pending_count_all = pending("Campos sem valor na origem")

    overview.filters(med, date)
    overview.cards((summary("Medições"), "Medições publicadas"),
                   (summary("Medido oficial"), "Medido oficial no período"),
                   (total, "Ocorrências registradas"), (primary, "Erros primários"),
                   (impacts, "Impactos contabilizados"), colors=(TEAL, TEAL, INK, RED, RED))
    overview.chart("volume", "clusteredColumnChart", (24, 396, 508, 378),
                   "Primários e cascatas por medição", med, primary, cascades,
                   colors=(RED, AMBER), require_rows=measurements)
    overview.table("rollup", (544, 396, 792, 378), "Resumo por medição",
                   med, summary("Medido oficial"), summary("Acumulado oficial no corte"),
                   summary("Saldo oficial no corte"), total, pending_count, require_rows=measurements,
                   widths=(75, 135, 150, 140, 115, 110))

    location = issue("Localização")

    finance.filters(med, category, service)
    finance.cards((summary("Medido oficial"), "Total medido oficial (planilhas)"),
                  (values("Total medido recalculado"), "Total medido recalculado"),
                  (values("Diferença do total medido"), "Diferença do total (oficial − recalculado)"),
                  (summary("Acumulado oficial no corte"), "Acumulado oficial no último corte"),
                  (values("Acumulado recalculado no corte"), "Acumulado recalculado no último corte"),
                  (values("Diferença do acumulado no corte"), "Diferença no acumulado (oficial − recalculado)"),
                  y=262, height=100, colors=(TEAL, BLUE, RED, TEAL, BLUE, RED))
    finance.cards((values("Medido original"), "Soma dos serviços · planilha"),
                  (values("Medido recalculado"), "Soma dos serviços · recalculada"),
                  (values("Δ medido"), "Diferença (original − recalc.)"),
                  (values("Serviços sem par medido"), "Serviços sem par"),
                  y=368, height=66, colors=(INK, INK, INK, INK), tag="service-card")
    flow_widths = (70, 500, 118, 118, 112, 118, 118, 112)
    finance.table("flows", (24, 440, 1312, 168), "Medido e contrato por serviço",
                  med, service, values("Medido original"), values("Medido recalculado"),
                  values("Δ medido"), values("Contrato original"), values("Contrato recalculado"),
                  values("Δ contrato"), require_rows=service_count, widths=flow_widths)
    finance.table("snapshots", (24, 614, 1312, 160), "Acumulado e saldo no último corte do filtro",
                  med, service, values("Acumulado original"), values("Acumulado recalculado"),
                  values("Δ acumulado"), values("Saldo original"), values("Saldo recalculado"), values("Δ saldo"),
                  require_rows=service_count, widths=flow_widths)
    finance.banner("nulls", (24, 780, 1312, 32), PAPER, [
        ("Cartões superiores: totais oficiais × soma dos serviços recalculada (ignoram categoria e serviço). "
         "Em branco = não comparável por falta de dado, não é zero.", 12, MUTED),
    ])

    findings.filters(med, issue("Aba"), issue("Célula"), category, service, class_, sev, title, per_row=4)
    findings.cards((primary, "Erros primários"), (cascades, "Cascatas"), (issue("Suspeitas"), "Suspeitas"),
                   (issue("Exceções legítimas"), "Exceções legítimas"), (contract, "Validações contratuais"),
                   y=338, height=86, colors=(RED, AMBER, PLUM, TEAL, BLUE))
    findings.chart("severity", "clusteredBarChart", (24, 436, 334, 168),
                   "Ocorrências por severidade", sev, total, colors=(PLUM,), descending=total, require_rows=total,
                   compact=True)
    findings.table("rules", (24, 616, 334, 158), "Ocorrências por regra", title, total,
                   descending=total, require_rows=total, widths=(195, 105))
    findings.table("register", (370, 436, 966, 338), "Registro de ocorrências · botão direito para detalhar",
                   location, title, class_, cause, sev, issue("Ocorrência"), widths=(250, 340, 110, 95, 60, 111),
                   require_rows=total)
    findings.banner("drill-help", (370, 780, 966, 32), PAPER, [
        ("Clique com o botão direito em uma linha → Detalhar → Detalhe da ocorrência (a coluna Ocorrência é o identificador).",
         13, MUTED),
    ])

    review.filters(med, category, service, pending("Situação"))
    review.cards((primary, "Erros primários identificados"),
                 (impacts, "Impactos contabilizados (ocorrências)"),
                 (financial_impact, "Soma dos impactos por célula"),
                 (values("Diferença do total medido"), "Divergência consolidada · total medido"),
                 (values("Diferença do acumulado no corte"), "Divergência consolidada · acumulado no corte"),
                 (pending_count, "Campos realmente pendentes"),
                 y=264, height=96, colors=(RED, RED, RED, BLUE, BLUE, AMBER))
    review.table("priorities", (24, 372, 1312, 124), "Prioridade por medição",
                 med, pending("Prioridade de revisão"), issue("Primários críticos ou altos"), impacts,
                 contract, pending("Aguardando dados"), pending("Campos não aplicáveis"), require_rows=measurements,
                 widths=(110, 300, 190, 190, 170, 150, 160))
    review.table("impact", (24, 506, 760, 268), "Revisar primeiro · erros com impacto (botão direito para detalhar)",
                 location, sev, issue("Impacto contabilizado"), issue("Ocorrência"), require_rows=impacts,
                 widths=(320, 100, 140, 160))
    review.table("open-fields", (796, 506, 540, 268), "Campos sem valor na origem · pendências e não aplicáveis",
                 pending("Campo"), pending("Situação"), pending("Campos sem valor na origem"),
                 require_rows=pending_count_all, widths=(150, 190, 160))
    review.banner("impact-help", (24, 780, 1312, 32), PAPER, [
        ("Erros = ocorrências primárias. Impacto = diferença de uma célula primária (original − esperado), sem dupla "
         "contagem; a soma mistura mês e acumulado. Divergência consolidada = total oficial − recalculado.", 12, MUTED),
    ])

    catalog.filters(rule_type, title)
    catalog.table("rules", (24, 274, 1312, 180), "Regras · selecione uma para ler a explicação abaixo",
                  title, rule_type, field("Regra", "Classe padrão"), field("Regra", "Severidade padrão"),
                  widths=(620, 240, 270, 140))
    for key, bounds, label, column in (
        ("what", (24, 466, 650, 150), "O que verifica", explanation),
        ("how", (686, 466, 650, 150), "Como funciona", field("Regra", "Como funciona")),
        ("why", (24, 624, 650, 150), "Por que é importante", field("Regra", "Por que é importante")),
        ("example", (686, 624, 650, 150), "Exemplo prático", field("Regra", "Exemplo prático")),
    ):
        catalog.table(key, bounds, label, title, column, widths=(200, 405))
    catalog.banner("defaults", (24, 780, 1312, 32), PAPER, [
        ("As regras identificam e sinalizam inconsistências; elas não alteram a planilha.", 13, MUTED),
    ])

    def sel(name): return field(SELECAO, name)

    def box(key, bounds, column, size=11):
        detail.table(key, bounds, column, sel(column), widths=(bounds[2] - 40,), size=size, plain=True)

    detail.table("where", (24, 176, 1312, 108), "Onde está", sel("Localização"), sel("Descrição do item"),
                 sel("Regra aplicada"), sel("Classe da ocorrência"), sel("Causa da ocorrência"),
                 sel("Severidade da ocorrência"), sel("Ocorrência exibida"),
                 widths=(215, 190, 225, 100, 100, 80, 327), plain=True)
    box("problem", (24, 290, 650, 90), "Problema encontrado")
    box("why", (686, 290, 650, 90), "Por que aconteceu")
    box("formula", (24, 386, 429, 80), "Fórmula na célula", 12)
    box("expected-formula", (465, 386, 429, 80), "Fórmula para revisão", 12)
    box("note", (906, 386, 430, 80), "Observação sobre fórmula e valor", 10)
    box("value", (24, 472, 429, 84), "Valor na planilha", 15)
    box("expected-value", (465, 472, 429, 84), "Valor esperado", 15)
    box("difference", (906, 472, 430, 84), "Diferença (original − esperado)", 15)
    box("causes", (24, 562, 650, 124), "Origem do problema")
    box("effects", (686, 562, 650, 124), "Células afetadas")
    box("review", (24, 692, 1312, 84), "Como revisar", 12)
    detail.banner("detail-help", (24, 780, 1312, 32), PAPER, [
        ("Abra a medição, a aba e a célula indicadas em \"Onde está\". Não salve o arquivo original.", 13, MUTED),
    ])
