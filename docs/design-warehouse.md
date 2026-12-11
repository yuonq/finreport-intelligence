# Design: data warehouse layer (Parquet + DuckDB + dbt)

Status: draft for approval, 2026-12-11.

## Intent

The project is going on a CV for data-engineering internships. Today it shows ingestion (raw cache → build scripts),
pandas data-quality gates and a SQLite analysis layer. It does not show the tools a data-engineering job ad usually
names: columnar storage, a layered warehouse, SQL transformations managed as code, and declarative data tests.
This adds that layer on top of the data already committed, so every claim on the CV has working code behind it.

## Goals

- Land every committed real dataset as Parquet in a bronze layer, with lineage columns.
- Build silver (typed, conformed, unioned) and gold (star schema + marts) layers in DuckDB with dbt.
- Express data quality as dbt tests: keys, relationships, accepted values, and the accounting identities already
  checked in `finreport/metrics.validate()`.
- Run the whole thing in CI from committed data, with no network access.
- Generate dbt docs (lineage graph) and add a short README section and a CV bullet that match what was built.

## Non-goals

- Orchestration (Dagster, Prefect, Airflow), scheduling, Docker, cloud. (Option 2/3, not chosen.)
- Incremental loads: the data is small (about 20 MB of CSV), full refresh is the honest choice.
- Changing the engine, the app, or how the app reads data.
- Re-fetching from the APIs.

## Anti-goals (a failure even if it works)

- Any change to files whose hashes are registered (`tools/verify_hashes.py`) or to any published result.
- Breaking the existing CI jobs or the 113 unit tests / 7 suites.
- Committing generated binaries (`.duckdb`, Parquet) to the repository.
- README or CV text that claims more than the code does.

## Constraints

- Python 3.11–3.13, Windows and Linux. The warehouse must build on the author's Windows machine and in CI.
- Runs fully offline from the committed CSVs.
- Warehouse dependencies stay optional: the app's `requirements.txt` does not change.

## Approaches considered

1. **Parquet + DuckDB + dbt (chosen).** Most common stack in internship ads, light on Windows, runs in CI.
2. Option 1 + Dagster/Prefect orchestration and incremental loads. Fuller CV line, about twice the work. Not chosen now.
3. Option 2 + Docker + Airflow. Heaviest, poor fit for a nearly full C: drive. Not chosen.

## Data in scope

| Source dataset | Companies | Years | Origin |
|---|---|---|---|
| `datapack_real/` | 279 | 2022–2025 | Vietstock/KBS (received cleaned) |
| `datapack_history/` | same 279 | 2016–2021 | VNDirect API (fetched by this project) |
| `datapack_universe/` | 1,031 other | 2016–2024 | VNDirect API (fetched by this project) |
| `datapack_real/quarterly/quarterly.csv` | 270 | 2020 Q1–2026 Q3 | VNDirect API |

Checked on 2026-12-11: the three annual datasets share no (company_id, fiscal_year) key and the 279 do not appear
in the universe, so the statement union needs no precedence rule (the company master does, see `dim_company`). A test keeps that true. The synthetic `datapack/` stays out.

Per dataset: the five statement files under `data/`, plus `reference/risk_labels.csv` and `reference/risk_events.csv`.

## Design

Layout (new folder, nothing existing moves):

```
warehouse/
  README.md                 how to build, layer diagram, what each test guards
  requirements.txt          dbt-duckdb, duckdb, pyarrow (pinned)
  load_bronze.py            CSV → Parquet, adds lineage columns
  dbt_project.yml, profiles.yml   (profile points at warehouse/finreport.duckdb, path relative)
  models/
    staging/   (silver)     stg_<statement> per source, typed + renamed; int_<statement> unions the three sources
    marts/     (gold)       dim_company, dim_fiscal_year, fct_company_year, fct_quarterly, fct_risk_event,
                            mart_risk_watchlist
  tests/                    singular tests (accounting identities, cross-source, quarter-to-year)
  bronze/, finreport.duckdb, target/    git-ignored
```

**Bronze (`load_bronze.py`).** Reads each CSV with DuckDB, writes one Parquet file per source dataset and table,
Hive-partitioned by source (`bronze/<table>/source=real/…`). Adds `_source_dataset`, `_source_file`,
`_file_sha256`, `_loaded_at`. Figures are not changed. Writes `bronze/_manifest.json` (rows and hash per file).

**Silver (dbt staging).** dbt sources read the bronze Parquet. Staging models cast types, keep the engine's column
names, carry the lineage columns. `int_*` models union the three sources and add `data_origin`
(`vietstock_kbs` / `vndirect`). No imputation: empty stays NULL.

**Gold (dbt marts).**
- `dim_company` (1,310 rows): company master conformed across sources. `company_info.csv` of `real` and
  `history` describe the same 279 companies; `real` wins for descriptive fields, and a test reports any
  disagreement on industry.
- `dim_fiscal_year`.
- `fct_company_year`: one row per company-year, statements joined, plus a handful of ratios in SQL
  (current ratio, debt/equity, net margin, CFO/net income, interest coverage) and the 12-month risk label.
- `fct_quarterly`, `fct_risk_event`.
- `mart_risk_watchlist`: profitable company-years ranked by a simple SQL rule, an example of a consumer table.

**Tests.**
- Generic: `unique` / `not_null` on keys, `relationships` from facts to `dim_company`, `accepted_values` on
  `risk_label_12m`, `data_origin`, `quarter`.
- Singular, ported from `metrics.validate()` with the same 1.0 VND-million tolerance: assets = liabilities + equity,
  revenue − COGS = gross profit, beginning cash + change = ending cash, CF ending cash = BS cash.
- Union keeps keys disjoint (no company-year in two sources).
- Quarter sums vs annual (revenue within 1 %), severity `warn`: the gap between unaudited quarters and audited years
  is known and documented in `tools/build_quarterly.py`.
- Cross-implementation: SQL ratios in `fct_company_year` match the Python engine's ratios for `datapack_real`.
  A small script exports the engine ratios to a seed-like Parquet in bronze; the test compares within tolerance.
- If an identity test fails on real data, the failing rows are reported and the test gets `warn` with the count
  recorded in `warehouse/README.md`; no figure is altered to make a test pass.

**CI.** New job `warehouse` (Ubuntu, Python 3.13), after `lint`: install `warehouse/requirements.txt`, run
`load_bronze.py`, `dbt build`, `dbt docs generate`. Existing jobs unchanged.

**Docs.** `warehouse/README.md` with the layer diagram (Mermaid) and a screenshot of the dbt lineage graph;
a short "Data warehouse" section in the main README; the CV notes (outside the repo) updated to match.

## Decided by the author

- Option 1 (Parquet + DuckDB + dbt).

## Builder's calls (marked so the author can check)

- Location `warehouse/`, design doc at `docs/design-warehouse.md` (matches existing `docs/design-*.md`).
- Full refresh, no incremental models.
- Synthetic `datapack/` excluded.
- dbt version: the latest `dbt-duckdb` that supports Python 3.13, pinned; verified before writing code.
- Exact ratio list and watchlist rule, kept small.
- Commit on a branch, push only when the author says so.
