# Results: round 4, new companies

Plan: [preregistration-round4.md](preregistration-round4.md), written and hashed (`5352bd70c4d322e2…`) before any
statement, notice or price of these companies was downloaded. Frozen model: [`outputs/round4_model.json`](../outputs/round4_model.json)
(`f9ba8c98a827b88f…`, hashed before the test was run). Raw results: [`outputs/round4_engine.json`](../outputs/round4_engine.json)
(Part A), [`outputs/round4_test.json`](../outputs/round4_test.json) (Part B). Code: `tools/universe.py`, `tools/round4.py`.
`tools/round4.py` was hashed with the model (`0b338eb8161d1843…`); after the test, only the `scores` command (for the app) was added to it, and the `fit` and `test` code is unchanged.

## Verdict

| | Result (95 % interval, company bootstrap) | Decision rule |
|---|---|---|
| **A1.** Frozen round-2 engine, AUC among profitable company-years | **0.64** (0.62–0.67), 480 cases in 5,838 rows | lower bound > 0.5: **supported** |
| A2. Same, all rows | 0.72 (0.70–0.75) | — |
| A3. CRITICAL vs net loss, F1 | 0.40 vs **0.53**, difference −0.13 (−0.16 to −0.10) | net loss is still the better alarm |
| **B4.** Scorecard, profitable and not yet flagged | **0.66** (0.61–0.69); engine score on the same rows 0.61; difference **+0.047 (0.000 to 0.089)** | lower bound > 0.5 and difference ≥ 0: **met** |
| B5. Calibration | Brier 0.0407 vs 0.0412 for the base rate | below base rate: **met** |

So, on about 1,000 companies that no part of the project had seen:

- **The engine's ranking of profitable companies generalises to new companies.** It is the third time the result
  holds (2024 on the original companies; 2018–2021 on the original companies; now new companies, 2018–2024), and
  this time on 480 events rather than a few dozen.
- **The scorecard meets its registered rule, narrowly.** It ranks better than the engine score, but the lower end of
  the difference interval sits at zero, and the calibration gain over the base rate is small. Per the rule, the app
  now shows it next to the round-2 alert levels (not instead of them).
- **The alert levels still lose to the net-loss rule**, as in every earlier test.

## Data

- **Companies:** 1,040 listed non-financial companies outside the original 279 (VNDirect list, 2026-12-04); 1,031
  with usable statements, 8,707 company-years (fiscal 2016–2024). Secondary set with 419 delisted companies: 1,368
  companies.
- **Statements:** VNDirect, same mapping as `datapack_history/`. Accounting identities: 65 failures out of 43,535
  hard checks (0.15 %).
- **Labels:** frozen rules (`tools/history_labels.py`, `98dc1fc52eda416b…`), 302,024 notices. Rated rows, fiscal
  2018–2024: 6,889, of which 1,033 positive (15 %; 2022–2024 about 20 %). First events: warning 467, restricted
  trading 364, suspension 78, control 73, delisting 51. Publication dates found from notices for 84 % of rows.
  The positive rate is twice that of the original 279, mostly from UPCoM companies under repeated warnings; the
  primary population of Part B (profitable and not under any status) is what removes those.

## Part A: frozen round-2 engine

| | Flags | Precision | Recall | F1 |
|---|---|---|---|---|
| Severity ≥ HIGH | 71 % | 0.20 | 0.92 | 0.32 |
| CRITICAL | 50 % | 0.26 | 0.86 | 0.40 |
| Top 10 % by risk score | 10 % | 0.37 | 0.25 | 0.29 |
| **Net loss** | 15 % | **0.53** | 0.54 | **0.53** |

- Profitable-only AUC by year: 0.67, 0.67, 0.66, 0.59, 0.64, 0.71, 0.63 (2018–2024); by exchange: HOSE 0.63, HNX
  0.65, UPCoM 0.65.
- 24-month label: AUC 0.71, profitable-only 0.64 (0.61–0.66).
- With delisted companies: profitable-only AUC 0.64 (0.61–0.67), unchanged: survivorship does not drive the result.

## Part B: the scorecard

Trained on the original 279 companies, fiscal 2018–2024, primary population: 1,737 company-years, 71 events. The
registered lowest-CV penalty (λ = 0.0056) kept eight variables:

| Variable | Coefficient (standardised) | Reads as |
|---|---|---|
| EBIT / total assets | −0.42 | lower operating return, higher risk |
| Share price (log) | −0.24 | penny stocks, higher risk |
| Working capital / total assets | +0.20 | see note |
| Cash / total assets | −0.18 | less cash, higher risk |
| Modified audit opinion (prior 12 months) | +0.09 | |
| Loss in the previous year | −0.05 | see note |
| Engine risk score | +0.01 | |
| No price data | −0.01 | |

Note: the positive sign on working capital and the negative sign on a prior-year loss are conditional on the other
variables and on the population (profitable now); they are not causal and are reported as fitted.

Test, new companies, fiscal 2018–2024, primary population (5,365 rows, 231 events):

| Score | AUC | Precision at 10 per year |
|---|---|---|
| **Scorecard** | **0.66** (0.61–0.69) | 0.11 |
| Engine risk score | 0.61 (0.57–0.64) | 0.13 |
| Altman Z″ | 0.57 (0.52–0.61) | 0.19 |
| Leverage (TL / TA) | 0.54 (0.50–0.59) | 0.19 |

- Reliability (5 bins, predicted → observed): 2.3 % → 2.0 %, 3.5 % → 3.0 %, 4.4 % → 3.8 %, 5.3 % → 3.7 %,
  7.5 % → 9.0 %. Ordered correctly, with the probabilities compressed: the riskiest fifth is under-predicted.
- Precision at 10 per year is *lower* for the scorecard (0.11) than for Altman Z″ and leverage (0.19); at 30 per
  year it is the highest (0.13 vs 0.08–0.11). The scorecard ranks the whole list better, but the very top of the
  list is not where it gains. For a short watch list, this matters.
- Secondary: with delisted companies AUC 0.65 (difference +0.04, 0.00 to 0.08); 24-month label 0.67 (+0.05,
  +0.01 to +0.08); next-year net loss among profitable companies 0.70, the same as the engine score.
- By exchange: HOSE 0.70, HNX 0.68, UPCoM 0.64. By year: 0.58–0.70.
- Ablations (reported, not used to choose): accounting only 0.63; accounting + market 0.63; all features 0.66.

## What changed in the app

On the bundled real dataset, the overview's *profitable companies* list is now ranked by the scorecard probability,
with companies already under exchange action placed last, and the company page shows the probability, the base rate
and the variables that raise it most. The round-2 alert levels are unchanged. Scores are precomputed by
`python tools/round4.py scores` into `datapack_real/reference/scorecard_scores.csv`, because the market and notice
features need the downloaded cache; uploaded datasets show no scorecard. The bundled companies' fiscal 2022–2024
rows were part of the scorecard's training data, so their scores are in-sample.

## Limitations

- **Zero-revenue years dropped.** The statement builder treated a year with zero revenue as missing (corrected later for
  `datapack_real/`, see the case study's correction note). `datapack_universe/` was built before the correction and is
  kept as tested: 62 rated company-years are missing for that reason (0.9 % of 6,889), 43 of them loss-making, so the
  all-rows numbers of Part A are, if anything, slightly understated. The four `datapack_real/` rows added by the
  correction have no scorecard score (the model is frozen); the app shows the net-loss signal for them instead.
  `datapack_history/` is not affected (no such rows).

- New companies, not new years: fiscal years overlap with earlier tests.
- Labels from notice titles; the HNX/UPCoM practice of re-issuing "keep on warning" decisions makes positives more
  frequent there.
- No second source to gate the new companies' statements.
- The scorecard's margin over the engine is small and its interval touches zero; the clean test of both is fiscal
  2026 (outcomes in 2027).

## Code changes after the registered tests

After all registered tests were run, `finreport/` became an installable package (`pip install -e .`). The only change
to an engine file named in a plan is in `finreport/pipeline.py` (sha256 now `a47bb9e45ea2cc22…`): four lines that put
the folder on `sys.path` and imported `metrics`, `signals` and `guard` became three relative imports. Restoring those
four lines gives back the registered hash `a544f3e7f620fad0…` exactly. `signals.py` (`81b07870141b89fa…`) and
`metrics.py` (`910fb9287087a569…`) are unchanged.

*Automated outputs, not an assessment of any company. Not investment advice.*
