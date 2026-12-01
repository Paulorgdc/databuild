"""Reconcile Gold and a refreshed Power BI Desktop model. Print no case values."""
import argparse
import json
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from dashboard.build import ROOT
from dashboard.model import DETAIL_MEASURES, INSTRUCAO, MEASURES, SELECAO
from scripts.db import carregar_env, conectar

# MED 01 e MED 02, catálogo de 35 regras. Os 160 campos sem valor na origem são preço e quantidade
# contratada de linhas de seção, lote e total: não se aplicam, logo não há pendência real.
REPORT_BASELINE = (2, 77, 25, 42, 8, 2, 0, 4, 0, 0, 0, 160, 160)
COUNT_COLUMNS = (
    "Medições", "Total de ocorrências", "Erros primários", "Cascatas", "Suspeitas",
    "Exceções legítimas", "Validações contratuais", "Impactos contabilizados",
    "Campos pendentes", "Aguardando dados", "Aguardando contrato", "Campos não aplicáveis",
    "Campos sem valor na origem",
)
NAO_APLICA = "tipo <> 'folha' AND campo IN ('preco', 'qtd_contrato') AND situacao = 'pendente_dados'"


def sql_expected(connection, med=None, date=None, parent=None, service=None, issue_class=None):
    args = (med, date, parent, service, issue_class)
    metrics = {
        "Medições": "SELECT COUNT(*) FROM Summary",
        "Medido oficial": "SELECT CASE WHEN COUNT(valor_medido_mes) = COUNT(*) THEN SUM(valor_medido_mes) END FROM Summary",
        "Itens de serviço": "SELECT COUNT(*) FROM Services",
        "Serviços sem par medido": "SELECT COUNT(*) FROM Services WHERE val_med IS NULL OR val_med_recalc IS NULL",
        "Total de ocorrências": "SELECT COUNT(*) FROM Issues",
        "Erros primários": "SELECT COUNT(*) FROM Issues WHERE classe = 'comprovado' AND causa = 'primaria'",
        "Cascatas": "SELECT COUNT(*) FROM Issues WHERE causa = 'cascata'",
        "Suspeitas": "SELECT COUNT(*) FROM Issues WHERE classe = 'suspeita'",
        "Exceções legítimas": "SELECT COUNT(*) FROM Issues WHERE classe = 'excecao_legitima'",
        "Validações contratuais": "SELECT COUNT(*) FROM Issues WHERE classe = 'depende_validacao_contratual'",
        "Impactos contabilizados": "SELECT COUNT(*) FROM Booked",
        "Impacto financeiro comprovado": "SELECT SUM(impacto_contabilizado) FROM Booked",
        "Primários críticos ou altos": """SELECT COUNT(*) FROM Issues WHERE classe = 'comprovado'
            AND causa = 'primaria' AND severidade IN ('critica', 'alta')""",
        "Campos sem valor na origem": "SELECT COUNT(*) FROM Pending",
        "Aguardando dados": f"SELECT COUNT(*) FROM Pending WHERE situacao = 'pendente_dados' AND NOT ({NAO_APLICA})",
        "Aguardando contrato": "SELECT COUNT(*) FROM Pending WHERE situacao = 'pendente_contratual'",
        "Campos não aplicáveis": f"SELECT COUNT(*) FROM Pending WHERE {NAO_APLICA}",
        "Total medido recalculado": """SELECT CASE WHEN COUNT(val_med_recalc) = COUNT(*)
            THEN SUM(val_med_recalc) END FROM AllServices""",
        "Acumulado recalculado no corte": """SELECT CASE WHEN COUNT(val_ac_recalc) = COUNT(*)
            THEN SUM(val_ac_recalc) END FROM AllServicesAtCut""",
    }
    for label, column in (("Contrato", "contrato_total"), ("Acumulado", "valor_acumulado"), ("Saldo", "saldo")):
        metrics[f"{label} oficial no corte"] = f"""SELECT CASE WHEN COUNT({column}) = COUNT(*)
            THEN SUM({column}) END FROM Summary WHERE numero = (SELECT MAX(numero) FROM Summary)"""
    for label, column in (("Contrato", "valor_contrato"), ("Medido", "val_med"),
                          ("Acumulado", "val_ac"), ("Saldo", "saldo")):
        scope = "Services" if column == "val_med" else "ServicesAtCut"
        for kind, field in (("original", column), ("recalculado", column + "_recalc")):
            metrics[f"{label} {kind}"] = f"SELECT CASE WHEN COUNT({field}) = COUNT(*) THEN SUM({field}) END FROM {scope}"
        metrics[f"Δ {label.lower()}"] = f"""SELECT CASE WHEN COUNT({column}) = COUNT(*) AND
            COUNT({column}_recalc) = COUNT(*) THEN SUM({column} - {column}_recalc) END FROM {scope}"""
    temps = ",\n".join(f"({query}) AS [{name}]" for name, query in metrics.items())
    row = connection.execute(f"""
        WITH Filters AS (
            SELECT CAST(? AS int) med, CAST(? AS int) date_key, CAST(? AS nvarchar(40)) parent,
                   CAST(? AS int) service, CAST(? AS nvarchar(40)) issue_class
        ), Measurements AS (
            SELECT m.medicao_key, m.numero FROM gold.dim_medicao m CROSS JOIN Filters f
            WHERE (f.med IS NULL OR m.numero = f.med)
              AND (f.date_key IS NULL OR m.periodo_fim_key = f.date_key)
        ), Items AS (
            SELECT i.item_key, i.tipo FROM gold.dim_item i CROSS JOIN Filters f
            WHERE (f.service IS NULL OR i.item_key = f.service)
              AND (f.parent IS NULL OR (i.tipo = 'folha' AND i.codigo_pai = f.parent)
                   OR (i.tipo IN ('secao','lote') AND i.codigo = f.parent))
        ), Summary AS (
            SELECT m.numero, r.* FROM gold.fact_medicao r JOIN Measurements m ON m.medicao_key = r.medicao_key
        ), Services AS (
            SELECT m.numero, v.* FROM gold.fact_valor_item v
            JOIN Measurements m ON m.medicao_key = v.medicao_key
            JOIN Items i ON i.item_key = v.item_key WHERE i.tipo = 'folha'
        ), ServicesAtCut AS (
            SELECT * FROM Services WHERE numero = (
                SELECT MAX(m.numero) FROM gold.fact_valor_item v
                JOIN Measurements m ON m.medicao_key = v.medicao_key)
        ), AllServices AS (
            SELECT m.numero, v.* FROM gold.fact_valor_item v
            JOIN Measurements m ON m.medicao_key = v.medicao_key
            JOIN gold.dim_item i ON i.item_key = v.item_key WHERE i.tipo = 'folha'
        ), AllServicesAtCut AS (
            SELECT * FROM AllServices WHERE numero = (
                SELECT MAX(m.numero) FROM gold.fact_valor_item v
                JOIN Measurements m ON m.medicao_key = v.medicao_key)
        ), Issues AS (
            SELECT o.*, c.classe, a.causa, s.severidade FROM gold.fact_ocorrencia o
            JOIN Measurements m ON m.medicao_key = o.medicao_key JOIN Items i ON i.item_key = o.item_key
            JOIN gold.dim_classe c ON c.classe_key = o.classe_key
            JOIN gold.dim_causa a ON a.causa_key = o.causa_key
            JOIN gold.dim_severidade s ON s.severidade_key = o.severidade_key
            CROSS JOIN Filters f WHERE f.issue_class IS NULL OR c.classe = f.issue_class
        ), Booked AS (
            SELECT * FROM Issues WHERE contabiliza_impacto = 1 AND classe = 'comprovado' AND causa = 'primaria'
        ), Pending AS (
            SELECT p.*, i.tipo FROM gold.fact_pendencia_valor p
            JOIN Measurements m ON m.medicao_key = p.medicao_key JOIN Items i ON i.item_key = p.item_key
        )
        SELECT {temps}
    """, args).fetchone()
    result = dict(zip(metrics, row, strict=True))

    def difference(official, recalculated):
        return None if official is None or recalculated is None else official - recalculated

    result["Campos pendentes"] = result["Aguardando dados"] + result["Aguardando contrato"]
    result["Diferença do total medido"] = difference(result["Medido oficial"], result["Total medido recalculado"])
    result["Diferença do acumulado no corte"] = difference(
        result["Acumulado oficial no corte"], result["Acumulado recalculado no corte"])
    if result["Medições"] == 0:
        priority = None
    elif result["Primários críticos ou altos"]:
        priority = "Alta · erro comprovado"
    elif result["Validações contratuais"] or result["Aguardando contrato"]:
        priority = "Revisar contrato"
    elif result["Campos pendentes"]:
        priority = "Completar dados"
    elif result["Total de ocorrências"] > result["Exceções legítimas"]:
        priority = "Revisar ocorrências"
    else:
        priority = "Sem ação prioritária"
    result["Prioridade de revisão"] = priority
    return result


def dax_string(value):
    return '"' + str(value).replace('"', '""') + '"'


def dax_query(scopes, names):
    rows = []
    for index, filters in enumerate(scopes):
        fields = []
        for name in names:
            value = f"[{name}]"
            if filters:
                value = f"CALCULATE({value}, {', '.join(filters)})"
            fields.extend((dax_string(name), value))
        rows.append(f'ROW("Context", {index}, {", ".join(fields)})')
    return "EVALUATE UNION(\n" + ",\n".join(rows) + "\n)"


def audit_coverage(connection, baseline):
    row = connection.execute("""
        SELECT (SELECT COUNT(*) FROM gold.fact_ocorrencia),
               (SELECT COUNT(*) FROM gold.dim_regra),
               (SELECT COUNT(explicacao) FROM gold.vw_catalogo_regra),
               COUNT(*), COUNT(DISTINCT ocorrencia_id), COUNT(inconsistencia), COUNT(recomendacao),
               COUNT(arquivo), COUNT(linha), COUNT(formula_original), COUNT(formula_para_revisao),
               COUNT(valor_recalculado), COUNT(causas_raiz), COUNT(efeitos_cascata)
        FROM gold.vw_detalhe_ocorrencia
    """).fetchone()
    facts, rules, explanations, details, unique, descriptions, recommendations, *coverage = row
    if facts != details or facts != unique:
        raise ValueError("The audit view differs from the occurrence grain.")
    if baseline and (rules, explanations, descriptions, recommendations) != (35, 35, facts, facts):
        raise ValueError("The audited sequence has incomplete rule descriptions or occurrence guidance.")
    print(f"SQL audit: {details} distinct occurrence details and {explanations}/{rules} explained rules.")
    return [rules, explanations, details, unique, descriptions, recommendations, *coverage]


def desktop_rows(dax, port, desktop_bin):
    with TemporaryDirectory(prefix="databuild-dax-") as temp:
        dax_path = Path(temp) / "audit.dax"
        dax_path.write_text(dax, encoding="utf-8")
        command = ["powershell.exe", "-NoProfile", "-File", str(ROOT / "query-desktop.ps1"),
                   "-Port", str(port), "-QueryFile", str(dax_path)]
        if desktop_bin:
            command.extend(("-DesktopBin", desktop_bin))
        result = subprocess.run(command, capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError("The local Desktop DAX query failed. Verify the port and the refreshed model.")
    return json.loads(result.stdout.decode("utf-8", errors="replace"))


def reconcile(connection, port, desktop_bin, baseline):
    measurements = connection.execute("""
        SELECT m.numero, m.rotulo, m.periodo_fim_key FROM gold.fact_medicao f
        JOIN gold.dim_medicao m ON m.medicao_key = f.medicao_key ORDER BY m.numero
    """).fetchall()
    args = [{}]
    filters = [[]]
    for number, label, _ in measurements:
        args.append({"med": number})
        filters.append([f"TREATAS({{{dax_string(label)}}}, 'Medição'[Medição])"])
    if measurements:
        date = measurements[-1][2]
        args.append({"date": date})
        filters.append([f"TREATAS({{{date}}}, 'Calendário'[data_key])"])
    item = connection.execute("""
        SELECT TOP (1) i.item_key, i.codigo_pai, CONCAT(i.codigo_pai, N' · ', i.descricao_pai),
               CONCAT(i.codigo, N' · ', i.descricao)
        FROM gold.dim_item i
        WHERE i.tipo = 'folha' AND i.codigo_pai IS NOT NULL AND EXISTS (
            SELECT 1 FROM gold.fact_valor_item v WHERE v.item_key = i.item_key)
        ORDER BY i.item_key
    """).fetchone()
    if item:
        args.extend(({"parent": item[1]}, {"service": item[0]}))
        filters.extend((
            [f"TREATAS({{{dax_string(item[2])}}}, 'Item'[Categoria])"],
            [f"TREATAS({{{dax_string(item[3])}}}, 'Item'[Serviço])"],
        ))
    args.extend(({"issue_class": "suspeita"}, {"issue_class": "comprovado"}, {"med": -32768}))
    filters.extend((
        ['TREATAS({"suspeita"}, \'Classe\'[classe_codigo])'],
        ['TREATAS({"comprovado"}, \'Classe\'[classe_codigo])'],
        ["TREATAS({-32768}, 'Medição'[numero])"],
    ))
    expected = [sql_expected(connection, **arg) for arg in args]
    names = list(expected[0])
    if set(names) != {name for measures in MEASURES.values() for name in measures}:
        raise ValueError("Reconciliation does not cover all measures.")
    if baseline and tuple(expected[0][name] for name in COUNT_COLUMNS) != REPORT_BASELINE:
        raise ValueError("The two-measurement SQL baseline differs from the audited counts.")
    invalid = connection.execute("""
        SELECT COUNT(*) FROM gold.fact_ocorrencia o
        JOIN gold.dim_classe c ON c.classe_key = o.classe_key
        JOIN gold.dim_causa a ON a.causa_key = o.causa_key
        WHERE o.contabiliza_impacto = 1 AND (c.classe <> 'comprovado' OR a.causa <> 'primaria')
    """).fetchone()[0]
    if invalid:
        raise ValueError("Gold contains a booked impact outside proven primary findings.")
    for index, (number, _, _) in enumerate(measurements, 1):
        row = connection.execute("""
            SELECT ocorrencias, comprovadas, cascatas, suspeitas, excecoes, contratuais,
                   impactos_contabilizados, valores_pendentes_dados, valores_pendentes_contrato
            FROM gold.vw_qualidade_medicao WHERE numero = ?
        """, number).fetchone()
        original = expected[index]
        checks = (original["Total de ocorrências"], original["Erros primários"] + original["Cascatas"],
                  *(original[n] for n in COUNT_COLUMNS[3:8]),
                  original["Aguardando dados"] + original["Campos não aplicáveis"], original["Aguardando contrato"])
        if row is None or tuple(row) != checks:
            raise ValueError("A measurement differs from the Gold quality view.")
    print(f"SQL: {len(measurements)} measurements, {len(names)} measures, {len(args)} contexts.")
    coverage = audit_coverage(connection, baseline)
    if port is None:
        return
    actual = desktop_rows(dax_query(filters, names), port, desktop_bin)
    indexed = {int(row[0]): row[1:] for row in actual}
    if set(indexed) != set(range(len(expected))) or len(actual) != len(expected):
        raise ValueError("Unexpected context count in the Desktop response.")
    if expected[0]["Medições"] and indexed[0][names.index("Medições")] == "0":
        raise ValueError("The Desktop model is empty. Refresh the Gold source before reconciling.")
    differences = []
    for index, wanted in enumerate(expected):
        for name, got in zip(names, indexed[index], strict=True):
            value = wanted[name]
            if isinstance(value, (int, Decimal)) and got is not None:
                got = Decimal(got)
            if value != got:
                differences.append(f"{index}/{name}")
    if differences:
        raise ValueError(f"DAX differs from SQL ({len(differences)}): {', '.join(differences)}")
    print(f"Desktop: {len(names) * len(args)} DAX results match SQL, including blanks and zeroes.")
    columns = ("Problema encontrado", "Como revisar", "Arquivo", "Linha", "Fórmula original",
               "Fórmula esperada", "Recálculo independente", "Causas raiz", "Efeitos em cascata")
    counts = ['COUNTROWS(\'Regra\')', 'COUNTA(\'Regra\'[O que verifica])', 'COUNTROWS(\'Ocorrências\')',
              'DISTINCTCOUNT(\'Ocorrências\'[Ocorrência])',
              *(f"COUNTA('Ocorrências'[{column}])" for column in columns)]
    query = "EVALUATE ROW(" + ", ".join(f'"C{i}", COALESCE({count}, 0)' for i, count in enumerate(counts)) + ")"
    if desktop_rows(query, port, desktop_bin) != [[str(value) for value in coverage]]:
        raise ValueError("The Desktop audit coverage differs from Gold.")
    print(f"Desktop audit: {len(coverage)} coverage counts match Gold.")
    reconcile_detail(connection, port, desktop_bin)


def detail_query(names):
    selected = ", ".join(f'"s{i}", CALCULATE([{n}], TREATAS({{[id]}}, \'{SELECAO}\'[ocorrencia_id]))'
                         for i, n in enumerate(names))
    drilled = ", ".join(f'"d{i}", CALCULATE([{n}], TREATAS({{[id]}}, \'Ocorrências\'[Ocorrência]))'
                        for i, n in enumerate(names))
    return ("EVALUATE VAR Ids = SELECTCOLUMNS('Ocorrências', \"id\", 'Ocorrências'[Ocorrência])\n"
            f"RETURN ADDCOLUMNS(Ids, {selected}, {drilled})")


def reconcile_detail(connection, port, desktop_bin):
    """Seletor, drill-through e Gold devem mostrar a mesma ocorrência; sem seleção válida, só a instrução."""
    todos = list(DETAIL_MEASURES[SELECAO])
    names = [n for n in todos if n != "Ocorrência exibida"]
    raw = {row[0]: row[1:] for row in connection.execute(
        "SELECT ocorrencia_id, localizacao, inconsistencia, por_que_aconteceu, recomendacao "
        "FROM gold.vw_detalhe_ocorrencia")}
    rows = desktop_rows(detail_query(names), port, desktop_bin)
    if len(rows) != len(raw) or {row[0] for row in rows} != set(raw):
        raise ValueError("The Desktop detail does not cover every occurrence.")
    columns = {"Localização": 0, "Problema encontrado": 1, "Por que aconteceu": 2, "Como revisar": 3}
    for row in rows:
        selected, drilled = row[1:1 + len(names)], row[1 + len(names):]
        if selected != drilled:
            raise ValueError("The selector and the drill-through show different occurrence details.")
        for name, position in columns.items():
            wanted = raw[row[0]][position]
            if selected[names.index(name)] != (wanted if wanted is not None else "—"):
                raise ValueError(f"The detail {name} differs from Gold.")
    blank = desktop_rows("EVALUATE ROW(" + ", ".join(f'"c{i}", [{n}]' for i, n in enumerate(todos)) + ")",
                         port, desktop_bin)[0]
    two = desktop_rows("EVALUATE ROW(" + ", ".join(
        f'"c{i}", CALCULATE([{n}], TREATAS(TOPN(2, VALUES(\'Ocorrências\'[Ocorrência])), \'Ocorrências\'[Ocorrência]))'
        for i, n in enumerate(todos)) + ")", port, desktop_bin)[0]
    for label, empty in (("no selection", blank), ("two occurrences", two)):
        for name, value in zip(todos, empty, strict=True):
            wanted = INSTRUCAO if name == "Localização" else None
            if name == "Ocorrência exibida":
                if value != "Escolha ou pesquise: medição · aba · célula · regra.":
                    raise ValueError(f"The detail source must invite a selection ({label}).")
            elif value != (wanted or "—"):
                raise ValueError(f"With {label} the detail must show only the instruction.")
    print(f"Desktop detail: {len(rows)} occurrences identical via selector, drill-through and Gold; "
          f"{len(todos)} elements show only the instruction with no selection or with two occurrences.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="Local Analysis Services port of the refreshed Desktop project")
    parser.add_argument("--desktop-bin", help="Power BI Desktop installation bin directory")
    parser.add_argument("--baseline", action="store_true", help="Require the audited two-measurement counts")
    args = parser.parse_args()
    carregar_env()
    conn = None
    try:
        conn = conectar("powerbi", autocommit=True)
        reconcile(conn, args.port, args.desktop_bin, args.baseline)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    except Exception as exc:
        parser.exit(1, f"Reconciliation could not finish ({type(exc).__name__}).\n")
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()
