# Results: round 3, the calibrated scorecard

Plan: [preregistration-round3.md](preregistration-round3.md) (sha256 `c066119afffd20b8…`, written and hashed before
the model was fitted). Raw results: [`outputs/round3_test.json`](../outputs/round3_test.json); frozen model:
[`outputs/round3_model.json`](../outputs/round3_model.json) (sha256 `84629f07b7319f6f…`, hashed before the test
was run). Code: `tools/round3.py`, `tools/round3_features.py`, `tools/round3_model.py` (L1 logit in numpy).

## Verdict: the registered scorecard failed; the app keeps round 2

| | Registered result |
|---|---|
| Training data | fiscal 2018–2021, profitable and not under any exchange status: 1,022 company-years, **33 positives** |
| Penalty (one-standard-error rule) | the largest in the grid: **every coefficient is zero** |
| Endpoint 1, AUC on fiscal 2023–2025 (699 rows, 25 positives) | **0.50** (a constant score): not supported |
| Decision rule | do not replace the severity ladder; report the negative result |

Why: cross-validated log-loss of the best penalty (0.1426) is within noise of the intercept-only model (0.1428). With
33 events, the features add too little *log-loss* improvement for the one-SE rule to keep any of them. That was a
foreseeable risk of the rule at this sample size, and it is reported as it came out.

## The more useful finding: what ranks profitable, not-yet-flagged companies

Same population, test years 2023–2025 (25 positives), company-bootstrap 95 % intervals:

| Score | AUC | Precision at 10 per year |
|---|---|---|
| Round-2 engine risk score | **0.64** (0.50–0.78) | 0.13 |
| Altman Z″ (published coefficients) | 0.50 (0.36–0.64) | 0.10 |
| Leverage (TL / TA) | 0.50 (0.33–0.65) | 0.10 |
| *Exploratory* L1 logit, lowest-CV penalty | *0.75 (0.62–0.86)* | *0.23* |

- **The round-2 engine score keeps its ranking value** on a population the round-2 design never targeted: AUC 0.64
  here, 0.68 among profitable companies in the pre-registered 2018–2021 test. For predicting a *net loss next year*
  among profitable companies (an outcome independent of exchange rules), its AUC is 0.77 (0.70–0.85), on only 10
  positives.
- **Classic distress scores do not transfer.** Altman Z″ and plain leverage are at chance in this population. The
  engine's trend signals carry information they do not.
- **Exploratory, not a result:** the lowest-CV penalty (chosen on training years and frozen before the test, but not
  the registered rule) keeps four small coefficients (low cash/TA, a modified audit opinion in the prior year, the
  engine score, EBIT/TA) and reaches AUC 0.75. Its gain over the engine score, +0.10 (−0.03 to +0.23), is not
  distinguishable from zero, and its probabilities are poorly calibrated (Brier 0.0344 vs 0.0345 for the base
  rate; predicted 3 % in every bin while observed rates run 1 %–9 %). It is a hypothesis for the next clean test,
  not a model to ship.
- Ablations (accounting only; accounting + market) also selected empty models under the registered rule.

## What this changes

1. The app keeps the round-2 engine and its *profitable companies by risk score* list, now backed by two
   out-of-sample checks (2018–2021 pre-registered; 2023–2025 primary population).
2. Market variables and most notice flags (late filing, auditor change, CFO resignation, tax penalties) did not earn a
   place at this sample size. A modified audit opinion is the one notice flag the exploratory model kept.
3. The binding constraint is the number of events: about 8 per year in this population. The next step is more
   events, not more features: the full listed universe (about 1,500 companies instead of 279) and the 24-month
   horizon, then a clean test on fiscal 2026 when its outcomes arrive in 2027.

## Limitations

- Fiscal 2023–2025 outcomes were seen while building rounds 1–2 (stated in the plan), so the test is only partly
  clean; the engine's numbers on it are slightly favoured, the scorecard's are not.
- Survivorship and title-only labels, as in [history-test-results.md](history-test-results.md).
- Fiscal 2025 outcome windows are still open (5 positives so far).
- Precision at k for the registered constant score is an artefact of tie-breaking and should be ignored.

*Automated outputs, not an assessment of any company. Not investment advice.*
