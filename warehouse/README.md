# Data warehouse (Parquet + DuckDB + dbt)

A layered warehouse over the three real datasets in this repository: 1,310 Vietnamese listed companies,
11,467 company-years (fiscal 2016–2025), 7,225 quarterly reports and 5,462 exchange notices. It runs offline from the
committed CSVs, on Windows and Linux, and in CI on every push. It does not change the engine or the app.

```mermaid
flowchart LR
    A["CSV<br/>datapack_real · datapack_history · datapack_universe"] -->|load_bronze.py| B["Bronze<br/>Parquet, partitioned by source<br/>+ lineage columns"]
    B -->|dbt staging| C["Silver: staging<br/>typed, schemas conformed"]
    C -->|dbt intermediate| D["Silver: intermediate<br/>3 sources unioned, data_origin"]
    D -->|dbt marts| E["Gold<br/>star schema + watchlist mart"]
    P["Python engine<br/>finreport.metrics"] -->|engine ratios| B
    E -.->|66 dbt tests| Q{{"keys · relationships ·<br/>accounting identities ·<br/>SQL = Python ratios"}}
```

![dbt lineage graph](../docs/screenshots/dbt-lineage.png)

## Build

From the repository root (the DuckDB file and the bronze paths are relative to it):

```bash
pip install -r requirements.txt -e . -r warehouse/requirements.txt
python warehouse/load_bronze.py
dbt build --project-dir warehouse --profiles-dir warehouse
```

The result is `warehouse/finreport.duckdb` (open it with DuckDB, DBeaver or `duckdb warehouse/finreport.duckdb`).
`dbt docs generate` and `dbt docs serve` (same flags) show the lineage graph. Nothing generated is committed.

## Layers

| Layer | Where | What it does |
|---|---|---|
| Bronze | `load_bronze.py` → `bronze/<table>/source=<real\|history\|universe>/data.parquet` | Each CSV landed as Parquet, figures untouched. Adds `_source_dataset`, `_source_file`, `_file_sha256`, `_loaded_at`; writes `_manifest.json` (rows and hash per file). A rerun replaces its partitions. Also exports the Python engine's ratios for `datapack_real`. |
| Silver: staging | `models/staging/` (views) | Types the keys, conforms the label and notice files, whose columns differ between the Vietstock/KBS set and the VNDirect-built sets. A column a source lacks stays NULL. |
| Silver: intermediate | `models/intermediate/` (views) | Unions the three sources per statement and names the origin (`vietstock_kbs` / `vndirect`). |
| Gold | `models/marts/` (tables) | Star schema and one consumer table, below. |

| Gold table | Rows | Grain |
|---|---|---|
| `dim_company` | 1,310 | company (for the 279 described twice, the `datapack_real` row wins) |
| `dim_fiscal_year` | 11 | fiscal year 2016–2026 (annual statements and quarterly reports) |
| `fct_company_year` | 11,467 | company-year: income statement + balance sheet + cash flow, 5 ratios in SQL, 12-month risk label |
| `fct_quarterly` | 7,225 | company-quarter, 2020 Q1–2026 Q3 |
| `fct_risk_event` | 5,462 | exchange notice (warning, control, restricted trading, suspension, delisting, other) |
| `mart_risk_watchlist` | 10,030 | profitable company-years ranked within each year by interest coverage, then CFO / net income (an example consumer table, not the engine's risk score) |

## Tests (66)

- **Keys and relationships (53 generic tests).** `not_null` / `unique` on keys, every fact's `company_id` in
  `dim_company`, annual and quarterly `fiscal_year` in `dim_fiscal_year`, accepted values for `source`, `data_origin`, `quarter` and
  `risk_label_12m` and the check names in the exceptions seed.
- **Union keeps sources apart.** `assert_int_keys_unique`: no company-year appears in two sources.
- **Joins lose nothing.** `assert_company_year_join_complete`: every statement and label row reaches
  `fct_company_year`, and no company-year appears twice.
- **Accounting identities**: every identity check of `finreport/metrics.validate()`, with the same 1 VND-million
  tolerance: `assert_bs_balances`, `assert_gross_profit`, `assert_cash_continuity`, `assert_cash_flow_sums`,
  `assert_cf_cash_equals_bs_cash`, `assert_net_income_cf_equals_is` and `assert_cash_continuity_across_years`
  (beginning cash = prior year's ending cash, run over the union so it also checks where two sources meet).
  The validator's implausible-jump check is not ported. All seven share the macro `unexplained_gaps`: a NULL figure
  counts as a gap, and the gaps the sources are known to have are listed row by row in `seeds/known_exceptions.csv`.
  A test fails on a gap that is not listed, a listed gap whose size changed, or a listed gap that no longer exists.
- **Company master agrees.** `assert_company_industry_agrees`: the 279 companies described by two sources have the same
  industry in both.
- **Quarters vs year.** `assert_quarters_sum_to_year` (warn only): four quarters of revenue vs the audited annual figure.
- **SQL = Python.** `assert_ratios_match_engine`: the five SQL ratios equal the engine's on all 1,116 `datapack_real`
  company-years (relative 1e-6, or NULL on both sides); `assert_engine_ratio_coverage` checks the join covers all 1,116.
  Dropping the `* 100` from the net-margin formula makes 1,112 rows fail.
- **No silent test loss.** CI parses with `NodeNotFoundOrDisabled` as an error: by default dbt only warns, and skips a
  test that refers to a model that does not exist.

## Known data-quality findings

Identity tests on the 11,467 company-years (build of 2026-12-11). The figures are as published by the source and are
not corrected. The 340 gaps, in 323 company-years, are listed with their size in `seeds/known_exceptions.csv` (table
`main_seeds.known_exceptions`); any other gap fails the build.

| Test | real | history | universe | Largest gap (VND mn) |
|---|---|---|---|---|
| `assert_bs_balances` (assets = liabilities + equity) | 0 | 1 | 8 | 70,000 |
| `assert_cash_continuity` (beginning + change = ending cash) | 0 | 0 | 1 | 1,000 |
| `assert_cash_flow_sums` (CFO + CFI + CFF + FX = change) | 1 | 0 | 2 | 1,078 |
| `assert_cf_cash_equals_bs_cash` (CF ending cash = BS cash) | 0 | 20 | 55 | 829,301 |
| `assert_cash_continuity_across_years` (beginning cash = prior ending cash) | 5 | 34 | 203 | 885,256 |
| same test, where `history` (2021, VNDirect) meets `real` (2022, Vietstock/KBS) | 10 at the seam | | | 525,591 |
| `assert_quarters_sum_to_year` (4 quarters vs year, revenue off by > 1 %) | 66 of 1,072 | | | warn only |

`assert_net_income_cf_equals_is` passes on every row. On `datapack_real` the SQL tests flag 6 company-years (1 cash-flow
sum, 5 cross-year continuity), the same 6 that the Python engine's validator flags. The 10 seam rows show that the
two providers do not always report the same year-end cash for a company: a gap that only appears once the sources are
joined.

## Not in scope

Full refresh only, no incremental models: the data is about 20 MB of CSV. No orchestrator, scheduler, Docker or cloud.
The app and the engine still read the CSVs directly.
