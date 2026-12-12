# 🏗️ DATABUILD: business intelligence for detecting and preventing errors in construction measurements

[![Category](https://img.shields.io/badge/Category-Data%20Portfolio-e0004d)](#) [![Stack](https://img.shields.io/badge/Stack-Airflow%20%7C%20SQL%20Server%20%7C%20Power%20BI-0078d4)](#) [![License](https://img.shields.io/badge/License-Proprietary-76b900)](LICENSE)

DataBuild is a portfolio project on processing and auditing data from public works. It takes two Excel measurement workbooks from a flooring project, **MED 01** and **MED 02**, and turns them into a Power BI dashboard. The pipeline validates the measurements, recalculates totals and traces discrepancies back to their source cells.

## From Excel to Power BI

```mermaid
flowchart LR
    A["MED 01 and MED 02 · Excel"] --> B["Apache Airflow · databuild_pipeline"]
    B --> C["Bronze · SQL Server"]
    C --> D["Silver · PySpark and SQL Server"]
    D --> E["Gold · SQL Server"]
    E --> F["Power BI Desktop · import"]
```

Apache Airflow runs six tasks in the `databuild_pipeline` DAG.

| Task | What it does |
|---|---|
| `identificar` | Discovers measurements and compares the SHA-256 of their original Excel bytes with the Bronze manifest. |
| `ingerir_bronze` | Records new inputs, their worksheets, formulas, cached values, error markers and cell addresses. Repeated content is skipped. |
| `promover_silver` | Rebuilds the measurement hierarchy, recalculates values and applies the 35 business rules. Findings carry their source location and distinguish primary issues from downstream effects. |
| `auditar_silver` | Checks the integrity of the Silver execution before publication. |
| `publicar_gold` | Publishes the verified execution as a star schema with dimensions and fact tables for reporting. |
| `reconciliar_gold` | Checks Gold against Bronze and Silver using the same execution identifier. |

Power BI imports Gold through a read-only SQL login. The dashboard compares recorded and recalculated totals, shows deviations and lets the reader trace individual findings. The semantic model and report can be generated from the code in [dashboard/](dashboard/).

## Public sample workbooks

- [MED 01.xlsx](examples/measurements/MED%2001.xlsx) and [MED 02.xlsx](examples/measurements/MED%2002.xlsx) open normally in Excel. Descriptions use generic terms such as *Placa* and *Piso*. The copies retain the numerical values and formulas and omit identifying text, identifying graphics and document metadata.
- The worksheets and workbook structure are password-protected against editing. Anyone can open the files and read their contents.
- Private originals can be stored as AES-256-GCM files in the ignored `data/` folder. The reader authenticates and decrypts those files in memory. Credentials, keys, backups, derived exports and Power BI files containing imported data are local.

## Run locally

The reference setup uses Python 3.14, SQL Server Express, ODBC Driver 18, an isolated Airflow environment on Linux or WSL 2, and Power BI Desktop. Airflow stores its orchestration metadata in PostgreSQL. SQL Server stores all three data layers.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-silver.txt
.venv/Scripts/python.exe database/setup/install_silver.py
.venv/Scripts/python.exe scripts/dbadmin.py init-env
.venv/Scripts/python.exe scripts/dbadmin.py migrate
.venv/Scripts/python.exe scripts/dbadmin.py provision
```

`requirements.txt` covers the core Python workflow. `requirements-silver.txt` includes it and adds PySpark and the SQL migration parser used by the test suite. The operating-system setup scripts are in [database/setup/](database/setup/) and [airflow/](airflow/).

Database creation lives in `000_create_database.sql`. The remaining versioned SQL steps are grouped in [schema.sql](database/migrations/schema.sql), with the original checksums kept for existing installations.

Use a separate demonstration database when importing the public copies into an existing installation. Point `DATABUILD_INPUT_DIR` at `examples/measurements` for the Airflow worker, using an absolute path in its operating system. In PowerShell you can test the public input reader directly.

```powershell
.venv/Scripts/python.exe scripts/ingest.py batch --pasta examples/measurements --dry-run --json
```

With Airflow configured, run the `databuild_pipeline` DAG. The local Windows launcher opens `http://127.0.0.1:8080`.

For private inputs, the default key path is `%LOCALAPPDATA%\DataBuild\measurement.key` on Windows and `~/.config/databuild/measurement.key` on Linux. To use a different path, set `DATABUILD_MEASUREMENT_KEY_FILE` outside the checkout. Keep a private backup of the key and the original names of the encrypted files.

After Gold has been published, generate the Power BI project, open it in Power BI Desktop and refresh with the reporting login.

```powershell
.venv/Scripts/python.exe -m dashboard.build --name Gold
Invoke-Item dashboard/local/Gold/DataBuild.pbip
```

Run `.venv/Scripts/python.exe -m unittest discover -s tests` to check the code. Tests that require private inputs or a configured database skip when the corresponding dependency is unavailable.

## Repository layout

| Path | Purpose |
|---|---|
| `scripts/` | Input protection, ingestion, recalculation, validation and publication |
| `database/` | SQL Server schema, migrations, roles and setup |
| `airflow/` | Orchestration, environment setup and local launchers |
| `dashboard/` | Power BI report and semantic model generators and reconciliation |
| `examples/measurements/` | Two readable, editing-protected sample workbooks |
| `tests/` | Unit and integration tests |

The standalone audit command writes optional exports under `.runtime/auditoria/`.

See the [proprietary license](LICENSE).
