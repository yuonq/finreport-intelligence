# Pre-registration: round 4, new companies

Written on 2026-12-04, after rounds 1–3 were reported ([history-test-results.md](history-test-results.md),
[round3-results.md](round3-results.md)) and **before any statement, notice or price of the companies below was
downloaded**. Only the company list (`tools/universe.py`) existed when this was written.

## Why

Every test so far used the same 279 companies, whose 2023–2025 outcomes shaped rounds 1–2. Round 3 failed for lack of
events (33 in training). The listed universe has about 1,000 more non-financial companies whose outcomes no part of
this project has seen. Testing on them is the cleanest test available before fiscal 2026 outcomes arrive in 2027.

## Data

- **Companies:** every non-financial stock on HOSE, HNX and UPCoM in VNDirect's public list on 2026-12-04, excluding
  the 279 companies of `datapack_real/` and ICB 8000 (financials and real estate), as in `datapack_real/`.
  - *Primary set:* the 1,040 currently listed companies.
  - *Secondary set:* plus the 419 delisted companies (survivorship check). Delisted companies have no ICB code in
    the feed; financials among them are excluded by name.
- **Statements:** VNDirect annual statements, mapped by the same code as `datapack_history/`
  (`tools/build_history_dataset.py`, source agreement already gated on the 279 companies), fiscal 2016–2024.
- **Notices and labels:** HOSE issuer news and HNX/UPCoM disclosure lists (`tools/fetch_history.py`), labelled by
  `tools/history_labels.py` **unchanged** (sha256 `98dc1fc52eda416b…`). Fiscal years rated: **2018–2024** (the
  12-month window of fiscal 2024 closed by mid-2026; fiscal 2025 is left out because its windows are still open).
- **Prices:** VNDirect daily prices, as in round 3.
- **Industry:** VNDirect ICB level 3, renamed to the `datapack_real/` industry names where most of the 279 companies
  agree (`tools/universe.py`).

## Part A: the frozen round-2 engine on new companies

Engine files as run in the history test (sha256 `signals.py` `81b07870141b89fa…`, `metrics.py`
`910fb9287087a569…`, `pipeline.py` `a544f3e7f620fad0…`; `metrics.py` differs from the hash registered for the
history test only inside `validate()`, see [history-test-results.md](history-test-results.md)), profile `TH_VN`, run on the new companies as their own
dataset (industry peers within it).

1. **AUC among profitable company-years** (primary set, 12-month label), company bootstrap 95 % interval (1,000
   resamples, seed 20261204). *Supported* if the lower bound is above 0.5.
2. AUC, all rows.
3. CRITICAL vs net loss: precision, recall, F1 and the F1 difference with its interval.

## Part B: the scorecard, trained on the 279, tested on the new companies

- **Training:** the round-3 panel of the 279 companies, fiscal 2018–2024, primary population (profitable and not
  under any exchange status at the prediction date), labels from the frozen rules.
- **Features, model and calibration:** exactly as in [preregistration-round3.md](preregistration-round3.md)
  (same feature list, winsorising, standardisation, grouped 5-fold CV, Platt scaling), with one change made because
  of the round-3 result and stated here before any new outcome is seen: **the penalty is the one with the lowest
  cross-validated log-loss** (the one-standard-error rule kept no variable with 33 events).
- **Test:** new companies, fiscal 2018–2024, primary population; scored once with the frozen model.

4. **AUC of the scorecard**, with interval; and its **difference from the engine risk score** on the same rows, with
   interval.
5. Precision at k (10, 20, 30 company-years per fiscal year), Brier score against the base rate, 5-bin reliability.
6. Baselines on the same rows: Altman Z″, leverage.

## Secondary (reported, not used for decisions)

Secondary set with delisted companies; 24-month label; next-year net loss among profitable companies; by exchange;
by fiscal year; data-integrity failure rate of the new statements.

## Decision rules

- The README may claim the engine's ranking of profitable companies **generalises to new companies** only if
  endpoint 1 is supported.
- The app shows the scorecard (probability and points) next to the round-2 levels only if endpoint 4 has its lower
  bound above 0.5 **and** its difference from the engine score is at least 0 (point estimate) **and** its Brier score
  is below the base rate's. Otherwise the app stays as it is and the result is reported as negative.
- No change to labels, features, penalty rule or engine after the test. Bugs found later are fixed and both runs are
  reported.

## Known limitations, stated in advance

- Labels come from notice titles; HOSE notices of delisted companies may be missing when their issuer id cannot be
  recovered.
- No source-agreement gate is possible for the new companies (there is no second source); statements failing the
  accounting identities are reported.
- Companies, not years, are new: fiscal years overlap with earlier tests, so market-wide shocks are shared.
