# 🏗️ DATABUILD: business intelligence for detecting and preventing errors in construction measurements

A local data pipeline that finds formula, aggregation, financial-consistency and continuity errors in monthly construction measurement workbooks, and explains each one down to the cell.

[![Category](https://img.shields.io/badge/CATEGORY-ACADEMIC%20PROJECT-e0004d?style=for-the-badge)](#) [![UNIVAG](https://img.shields.io/badge/UNIVAG-PROJETO%20INTEGRADOR%20EXTENSIONISTA-00c8ff?style=for-the-badge)](#) [![License](https://img.shields.io/badge/LICENSE-PROPRIETARY-76b900?style=for-the-badge)](#)

---

## Overview

Monthly measurements of a construction job are kept in Excel workbooks full of hierarchical items, formulas and accumulated balances. A single missing term in a sum, a typed-over formula or a broken link silently distorts what is measured and invoiced. DataBuild detects these errors with generic, structure-based rules (not per-cell checks and not by trusting highlighted cells), recalculates the values independently and separates the cell that causes a problem from the cells that only inherit it.

**DataBuild** is the group and project name. It was developed for the *Projeto Integrador e Extensionista* (6th semester of Software Engineering, UNIVAG), theme *Implementação de Inteligência de Negócios*, under the title **Aplicação de Inteligência de Negócios na Detecção e Prevenção de Erros em Medições de Obras**. The case study is a floor-laying job of the fictitious company **Construtora Horizontes**.

The current scope is two consecutive measurements, **MED 01 and MED 02**.

---

## Deliverables

| What | Where |
|---|---|
| Workbook reader and standard data model | `scripts/reader.py`, `scripts/model.py`, `scripts/build.py` |
| Versioned rule catalog (35 rules) with explanations and examples | `scripts/catalog.py` |
| Structural, formula, reference and control detectors | `scripts/rules.py` |
| Independent sequential recalculation, primary errors and cascades | `scripts/recalc.py`, `scripts/engine.py` |
| Cross-measurement rules | `scripts/compare.py` |
| Local audit and CSV/JSON export | `scripts/audit.py`, `scripts/export.py` |
| SQL Server schema (`bronze`, `silver`, `gold`, roles) | `database/migrations/` |
| Environment installers | `database/setup/`, `airflow/install*.sh` |
| Connection layer and database administration | `scripts/db.py`, `scripts/dbadmin.py` |
| Bronze ingestion, Silver processing, Gold publication | `scripts/ingest.py`, `scripts/silver.py`, `scripts/gold.py` |
| Airflow DAG, Windows launchers and incremental intake | `airflow/`, `scripts/orquestrar.py` |
| Power BI project generator and reconciliation | `dashboard/` |
| Unit, integration, mutation and live SQL Server tests | `tests/` |

The repository is public, but the code is proprietary. Workbooks (`data/`), derived results (`outputs/`), extension records (`reference/`), the generated report (`dashboard/local/`), the operating guide, the presentation and credentials (`.env.local`) are kept locally and are never versioned. The company is identified publicly only as **Construtora Horizontes**.

---

## Architecture

```
Excel → Bronze → Silver → Gold → Power BI
             (orchestrated by Apache Airflow)
```

| Component | Role |
|---|---|
| Python, openpyxl | Read-only extraction of cells, formulas, cached values and error markers |
| Pandas, PySpark | Silver treatment: JDBC extraction, typed staging and normalization |
| SQL Server 2022 Express | `databuild` database with three schemas and two roles |
| Bronze | Raw workbook data and load history, deduplicated by SHA-256 |
| Silver | Typed values, independent recalculation, findings, causes and cascades; a published sequence is immutable |
| Gold | Star schema with dimensions, four facts and explanatory views |
| Apache Airflow 3.4.0 (WSL 2, Ubuntu 24.04, PostgreSQL 16 metadata) | Six-task DAG |
| Power BI Desktop (PBIP) | Six pages, import from Gold with a read-only login |

---

## Features

- Row classification by geometry (group, section, leaf item, total) instead of code prefixes.
- **Independent recalculation** from primary inputs (quantity, unit price, measured quantity, previous accumulated), carried from one measurement to the next. A missing required input stays unknown and is never read as zero without evidence.
- **Primary errors versus cascades**: a cascade links to its root causes and carries no financial impact.
- Four classes: proven error, suspicion, legitimate exception and *depends on contract validation*.
- Each finding exposes its location, original and expected formula, values, difference, causes, affected cells and review guidance, or states why an expected value cannot be determined.
- A new or changed workbook never overwrites a published sequence: the DAG stops at discovery until a candidate database is reviewed.

### Results on MED 01 and MED 02

77 findings: 25 proven primary errors, 42 cascades, 8 suspicions and 2 legitimate exceptions. The 25 primary errors match an independent audit cell by cell, including their expected values. This measures agreement with that audit; it does not claim that every possible error was found. Owner review of the reconciliation is pending before the results are treated as final. Values and detailed outputs stay local.

---

## Local Development

Windows 11 with Python 3.14, SQL Server 2022 Express, ODBC Driver 18, WSL 2 and Power BI Desktop. Run from the project folder in PowerShell.

### First-time setup

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-silver.txt
# elevated PowerShell, once: SQL Server 2022 Express and ODBC Driver 18
powershell -ExecutionPolicy Bypass -File database/setup/install_local_sqlserver.ps1
.venv/Scripts/python.exe database/setup/install_silver.py     # local JDK and JDBC under .runtime/
.venv/Scripts/python.exe scripts/dbadmin.py init-env          # creates .env.local with generated passwords
.venv/Scripts/python.exe scripts/dbadmin.py migrate
.venv/Scripts/python.exe scripts/dbadmin.py provision
.venv/Scripts/python.exe scripts/dbadmin.py check
# Airflow, once
wsl --install -d Ubuntu-24.04 --no-launch --web-download      # only if Ubuntu is absent
wsl -d Ubuntu-24.04 -u root --exec bash ./airflow/install-ubuntu.sh
wsl -d Ubuntu-24.04 -u databuild_airflow --exec bash ./airflow/install.sh
```

`.env.example` documents the variable names. Credentials live only in `.env.local`.

### Run the pipeline

Copy `MED 01 *.xlsx` and `MED 02 *.xlsx` into `data/`, then either start Airflow and trigger `databuild_pipeline`:

```powershell
airflow\start.bat     # API server, scheduler and DAG processor; opens http://localhost:8080
airflow\stop.bat      # stops only the DataBuild Airflow services
```

or run the layers directly:

```powershell
.venv/Scripts/python.exe scripts/orquestrar.py bronze
.venv/Scripts/python.exe scripts/silver.py run --json
.venv/Scripts/python.exe scripts/silver.py verify --json
.venv/Scripts/python.exe scripts/gold.py run --json
.venv/Scripts/python.exe scripts/gold.py verify --json
```

Re-running with the same files adds nothing. A local audit without a database is available through `scripts/audit.py audit --out <folder>`.

### Power BI

```powershell
.venv/Scripts/python.exe -m dashboard.build --name Gold     # refuses to overwrite an existing project
Invoke-Item dashboard/local/Gold/DataBuild.pbip             # then Refresh with the read-only reporting login
.venv/Scripts/python.exe -m dashboard.reconcile --baseline --port <local model port>
```

Pages: overview, financial analysis, findings, audit and decision, rule catalog and an occurrence detail. The financial page keeps the official totals recorded in the workbooks apart from the recalculated sum of the services (difference = official minus recalculated), for the period and for the last cut. The detail shows only one occurrence, chosen in a searchable single-select list or by drill-through from the findings register (the register carries the unique occurrence id); without a valid choice it shows only an instruction, and it states when the list and the clicked record disagree. Structural blanks (unit price and contracted quantity of group, lot and total rows) are shown as not applicable, not as pending data. For the self-signed local certificate, set `$env:PBI_SQL_TRUSTED_SERVERS = 'localhost'` before starting Desktop. Booked impact sums the difference of each primary cell; it is not the difference of the job grand total.

### Tests

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

SQL Server tests use synthetic data in disposable databases and skip when the server is unavailable.

---

## License

Proprietary. All rights reserved (see `LICENSE`). The repository is public for visibility only; the license is a deliberate exception to the academic MIT standard and the code is not open for reuse.
