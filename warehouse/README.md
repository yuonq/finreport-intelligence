# Data warehouse (Parquet + DuckDB + dbt)

Full description, build commands and the layer diagram: see the sections added in the final step of this work.

## Known data-quality findings

Identity tests from `finreport/metrics.validate()`, ported to dbt with the same 1 VND-million tolerance, on the
11,467 company-years of the three real datasets (build of 2026-12-11). The figures are as published by the source and
are not corrected. Each test warns at the counts below and fails the build if the count grows.

| Test | real | history | universe | Largest gap (VND mn) |
|---|---|---|---|---|
| `assert_bs_balances` (assets = liabilities + equity) | 0 | 1 | 8 | 70,000 |
| `assert_cash_continuity` (beginning + change = ending cash) | 0 | 0 | 1 | 1,000 |
| `assert_cash_flow_sums` (CFO + CFI + CFF + FX = change) | 1 | 0 | 2 | 1,078 |
| `assert_cf_cash_equals_bs_cash` (CF ending cash = BS cash) | 0 | 20 | 55 | 829,301 |
| `assert_quarters_sum_to_year` (4 quarters vs year, revenue > 1 %) | 66 of 1,072 | | | warn only |

The one `real` row is the same row the Python engine's validator flags (diff 135), so the SQL and the Python checks agree.
