# datapack_real: published statements of Vietnamese listed companies

Real counterpart of `datapack/` (same five files and column names), used for the out-of-sample validation in
`tools/real_validation.py` and `docs/case-study.md`.

- **Source:** public data. Financial statements as published on Vietstock/KBS; exchange notices (warnings, control,
  restricted trading, delisting) from HOSE/HNX. Figures are not edited, only reshaped by `tools/build_real_dataset.py`,
  which documents every VAS line-item mapping.
- **Scope:** non-financial companies listed on HOSE, HNX and UPCoM; fiscal years 2022-2025; unit VND million.
- `reference/risk_labels.csv`: `risk_label_12m` = 1 if an eligible exchange notice was announced within 12 months after
  the fiscal-year statements were published (`prediction_date`). Used only to score the engine, never to tune it.
- `reference/risk_events.csv`: the notices behind the labels, with links to the exchange announcement.
- `reference/accounting_quality.csv`: completeness checks from the source (PASS / INCOMPLETE / MISMATCH).
- `financial_notes.csv` is mostly empty: those disclosures are not available in machine-readable form.
  `debt_maturing_within_12m_pct` is approximated as short-term debt / total debt.

Not investment advice. Company names and figures are as published; mistakes in the source are possible.
