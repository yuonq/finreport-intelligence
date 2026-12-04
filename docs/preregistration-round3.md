# Pre-registration: round 3, a calibrated early-warning scorecard

Written on 2026-12-04, before any round-3 model was fitted and before any round-3 feature was compared with an
outcome. Design rationale and sources: [design-scorecard-brief.md](design-scorecard-brief.md). The round-2 test on
fiscal 2018–2021 ([preregistration-history.md](preregistration-history.md)) is run and reported first, unchanged.

## Question

Among company-years that are **profitable (net income ≥ 0) and not under any exchange status** (warning, control,
restricted trading, suspension) at the prediction date, which enter such a status, or are delisted for cause, within
12 months? (Secondary: 24 months; and, independent of exchange rules, a net loss in the next fiscal year.)

## Data

- Statements: `datapack_history/` (fiscal 2016–2021, VNDirect) and `datapack_real/` (fiscal 2022–2025).
- Notices: HOSE issuer news and HNX/UPCoM disclosure lists, cached by `tools/fetch_history.py`.
- Prices: VNDirect daily prices (raw and adjusted), cached by the same tool.
- Prediction date and outcome: `tools/history_labels.py` rules for every year (the published labels for fiscal
  2023–2025 are reported alongside as a check).

## Features (fixed list; `tools/round3_features.py`)

- Accounting: `wc_ta`, `re_ta`, `ebit_ta`, `bve_tl`, `ni_ta`, `tl_ta`, `cash_ta`, `cfo_tl`, `st_debt_share`,
  `icr_capped`, `log_assets`, `sales_growth`, `ni_ta_change`, `loss_prev`; and the round-2 engine risk score.
- Market (prices strictly before the prediction date, ≥ 120 trading days in the prior 12 months): `exret_12m`,
  `vol_12m`, `log_mcap`, `log_price`, `naive_dd`, `zero_volume_share`.
- Notices in the 12 months before the prediction date: `audit_modified`, `late_filing`, `profit_gap_explained`,
  `auditor_change`, `cfo_resign`, `tax_penalty`.
- Missing values: median of the training years, plus a missing-indicator for the market group.
- Winsorising, decided from the feature distributions before any fit and without looking at outcomes:
  `naive_dd` capped to [−5, 20] (nearly debt-free firms give values in the thousands), `exret_12m` to [−1, 3].

## Model

- L1-penalised logistic regression on standardised features (a discrete-time hazard model on the company-year
  panel). Penalty chosen by 5-fold cross-validation grouped by company, on training years only, maximising
  log-likelihood; the largest penalty within one standard error of the best is used (fewer variables).
- Calibration: Platt scaling fitted by cross-validation on the training years.
- Published as a scorecard: each non-zero coefficient × the standardised value = points.
- Training years: fiscal 2018–2021. Test years: fiscal 2023–2025, scored once, after the model is frozen
  (coefficients and scaler written to `outputs/round3_model.json` before the test is run).
- Caveat stated in advance: fiscal 2023–2025 outcomes were seen while building rounds 1–2, so this test is only
  partly clean. The clean test is fiscal 2026 (outcomes in 2027).

## Endpoints (test years, primary population)

1. **AUC** of the scorecard probability, with a company-level bootstrap 95 % interval (1,000 resamples,
   seed 20261204). *Supported* if the lower bound is above 0.5.
2. **AUC against the baselines** on the same rows: round-2 engine risk score, Altman Z″ (lower = riskier), and a
   leverage-only rule (`tl_ta`). Report the difference with its bootstrap interval.
3. **Precision at k** (k = 10, 20, 30 company-years per fiscal year) against the same baselines.
4. **Calibration:** Brier score and a 5-bin reliability table.

Secondary: full population with net loss (does the scorecard add to the net-loss rule? AUC of logit(net loss +
scorecard) vs net loss alone, fitted on training years); 24-month label; next-year net loss label; ablations
(accounting only, + market, + notices), reported but not used to choose the model.

## Decision rules

- The app replaces the severity ladder with the scorecard probability and points **only if endpoint 1 is supported
  and endpoint 2 shows the scorecard at least matching the round-2 score**. Otherwise the app keeps round 2 and the
  README reports the negative result.
- No feature, rule or penalty changes after the test. Bugs found later are fixed and both runs are reported.
