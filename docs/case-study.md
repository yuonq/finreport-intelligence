# Case study: does the engine warn before the exchange does?

**Short answer: not yet, and still not after one round of fixes.** On 279 real Vietnamese listed companies, with
the thresholds designed on synthetic data, the alert levels add almost nothing over chance, and a one-line rule,
"the company made a net loss", beats every engine alert level. A second round (level rules that a positive trend can
no longer switch off, plus thresholds re-fitted on earlier years only) raises recall on unseen years a lot
(CRITICAL 0.52 → 0.77 on 2024, corrected run), but precision stays far below the net-loss rule. The one place the engine adds
something the net-loss rule cannot is ranking *profitable* companies (AUC 0.74 on 2024). This page reports both
rounds as they came out, explains why, and lists what has to change.

Reproduce: `python tools/build_real_dataset.py <source>` (already done: the result is `datapack_real/`), then
`python tools/real_validation.py` (about 1 min) and `python tools/real_calibration.py` (round 2, about 15 min). Results: [`outputs/real_validation.json`](../outputs/real_validation.json),
one row per company-year with the engine's alert and the outcome: [`outputs/real_validation_cases.csv`](../outputs/real_validation_cases.csv),
round 2 train/test results: [`outputs/real_calibration.json`](../outputs/real_calibration.json).

## Correction (2026-12-04): four company-years were wrongly dropped

The source leaves revenue blank when a company had no sales, and the dataset builder treated blank revenue as missing,
so it dropped KPF 2024 and 2025 and VTJ 2022 and 2024, including KPF's 2024 loss of VND 277 bn. VNDirect reports
revenue 0 for the same rows. Blank revenue with the rest of the statement present is now recorded as 0 and flagged
(`tools/build_real_dataset.py`); every other row is unchanged. Both studies were re-run. The tables below are the
original run (`outputs/real_validation_v1.json`, `outputs/real_calibration_v1.json`); the app and the files without
`_v1` use the corrected run. Nothing changes materially, and round 2 chose the same thresholds:

| | Original | Corrected |
|---|---|---|
| Labelled company-years (2023–2025), positives | 834, 76 | 837, 78 |
| Round 1: risk-score AUC; CRITICAL P / R | 0.72; 0.15 / 0.54 | 0.71; 0.15 / 0.54 |
| Round 1: net-loss rule P / R (lift) | 0.54 / 0.47 (5.9×) | 0.54 / 0.47 (5.8×) |
| Round 2, test 2024 (positives) | 29 | 31 |
| Round 2, 2024: CRITICAL P / R / F1 | 0.22 / 0.76 / 0.34 | 0.24 / 0.77 / 0.36 |
| Round 2, 2024: net-loss rule P / R / F1 | 0.55 / 0.38 / 0.45 | 0.57 / 0.39 / 0.46 |
| Round 2, 2024: AUC among profitable company-years | 0.74 (18 / 257) | 0.74 (19 / 258) |
| Round 2, 2025: CRITICAL F1 vs net-loss F1 | 0.17 vs 0.39 | 0.17 vs 0.37 |

## Data

- **Statements:** 279 non-financial companies listed on HOSE, HNX and UPCoM, fiscal years 2022–2025, published
  statements (public data from Vietstock/KBS), 1,116 company-years (the original run dropped 4 with blank revenue; see the correction above). Reshaped
  into the engine's schema by `tools/build_real_dataset.py`, which documents every VAS line-item mapping and edits no
  figure. All accounting identities the engine checks (A = L + E, cash roll-forward, cash on the balance sheet, gross
  profit) hold on every row.
- **Outcome:** `risk_label_12m` = 1 when an eligible exchange notice (warning, control, restricted trading,
  delisting, suspension; HOSE/HNX announcements with links) was announced within 12 months after the fiscal-year
  statements were published. 834 labelled company-years (2023–2025), 76 positives (9.1 %).
- **No look-ahead:** the engine sees only statements up to the fiscal year it rates; every outcome is announced after
  those statements were published (checked in `tests/unit/test_real_dataset.py`).

## Method (fixed before looking at results)

- Thresholds are the ones in `finreport/signals.py`, designed on the synthetic data. **None were changed** for this
  study.
- Peer groups: the engine compares each company with the median of the dataset it is given. Headline run: one
  industry (VSIC level 3) at a time, industries with fewer than 8 companies pooled. A second run gives the engine
  all 279 companies at once; it changes nothing material (AUC 0.70 vs 0.72).
- Alert levels scored: severity ≥ MEDIUM, ≥ HIGH, CRITICAL, and the 10 % of company-years with the highest
  risk score. Baselines on the same rows: net loss, negative operating cash flow (CFO), and either.
- Uncertainty: 95 % intervals from a company-level bootstrap (1,000 resamples; all years of a company together).

## Round 1 results (thresholds frozen)

| Predictor | Flags | Precision | Recall | Lift over base rate |
|---|---|---|---|---|
| Engine, severity ≥ HIGH | 68 % | 0.09 (0.07–0.12) | 0.68 (0.58–0.79) | 1.0× |
| Engine, CRITICAL | 34 % | 0.15 (0.10–0.20) | 0.54 (0.43–0.65) | 1.6× |
| Engine, top 10 % by risk score | 10 % | 0.19 | 0.21 | 2.1× |
| Baseline: negative CFO | 23 % | 0.11 | 0.28 | 1.2× |
| Baseline: net loss or negative CFO | 29 % | 0.21 (0.15–0.27) | 0.66 (0.56–0.76) | 2.3× |
| **Baseline: net loss** | 8 % | **0.54** | 0.47 | **5.9×** |

Base rate 9.1 %. Risk-score AUC 0.72 (0.66–0.78). Restricting to the 277 company-years that pass the source's
accounting-quality checks gives the same picture (AUC 0.72; CRITICAL precision 0.15, recall 0.50). By year the
AUC is 0.74 (2023), 0.74 (2024) and 0.60 (2025, only 12 positives). Recall by notice type at ≥ HIGH: warning
35/51, control 13/19, delisting 4/5, restricted trading 0/1.

The most telling number: company-years rated **HIGH** turn out positive 3.9 % of the time, *less* than those rated
**LOW** (9.4 %). The middle of the severity ladder carries no signal on real data.

## Why it fails

1. **Thresholds tuned on synthetic data are far too sensitive for real companies.** The synthetic peers were
   healthy by design. Real Vietnamese companies are not: the median interest coverage is 3.5×, so the
   `INTEREST_BURDEN` signal (ICR < 4) fires on 45 % of all company-years, and any one risk signal plus ICR < 4 means
   HIGH. Short-term debt is 74 % of borrowings at the median, so the liquidity rule (≥ 40 % maturing within 12 months)
   is close to always on. Result: two thirds of the market rated HIGH or worse.
2. **The scenario layer can switch a severe case off.** Severity is forced to LOW whenever the scenario is "positive"
   (recovery, improvement, stable). Several companies already under exchange control, with risk scores of 0.6–0.87,
   are rated LOW because their margins improved, for example HVN 2023–2025 (`FINANCIAL_RECOVERY`) and HVX 2024
   (`OPERATIONAL_IMPROVEMENT`). The engine was built to read *trends*, but exchange status follows *levels*:
   accumulated losses, negative equity, consecutive loss years.
3. **The label is partly mechanical, which favours the net-loss rule.** Exchange warnings and control are triggered
   largely by audited losses, negative retained earnings, qualified audit opinions and late filing. A net loss in
   the rated year is therefore close to the label's own definition. The engine also lacks two inputs the exchange
   uses: the audit opinion and retained-earnings history (not in machine-readable form in this dataset).
4. **Label noise.** Some positives are a move *out* of control into warning (an improvement), or a company's own
   explanation letter for an existing status. They are kept, as published by the source, but they cap what any
   model can score.

## Round 2: level rules and a time-split re-calibration

What changed, as a separate profile (`signals.TH_VN`) so that every synthetic-data result stays identical:

- **Level rules:** net loss, losses two years in a row, negative equity, accumulated losses (negative retained
  earnings) rate a company-year CRITICAL, and a "positive" scenario (recovery, improvement, stable) can no longer
  force it down to LOW. The alert text names the rule.
- **Re-fitted thresholds:** a grid of 360 profiles over interest coverage, debt due within 12 months, D/A, the
  risk-score cut-off for HIGH, and the accumulated-loss rule on/off. Objective: F1 of severity ≥ HIGH on the training
  years only. Forward splits: fit on 2023 → test on 2024, fit on 2023–2024 → test on 2025. Both fits chose the same
  profile (ICR 3 instead of 4, HIGH risk-score cut-off 0.65 instead of 0.35, accumulated-loss rule on); it is the one
  in `TH_VN`. The protocol is written at the top of `tools/real_calibration.py` and was fixed before any test-year
  result was looked at.

Test years only (never used for fitting):

| Test year | Predictor | Flags | Precision | Recall | F1 |
|---|---|---|---|---|---|
| 2024 (29 positives) | Round 1, CRITICAL | 31 % | 0.17 | 0.52 | 0.26 |
| | Round 2, CRITICAL | 36 % | 0.22 | 0.76 | 0.34 |
| | Round 2, ≥ HIGH | 61 % | 0.15 | 0.86 | 0.25 |
| | **Net loss** | 7 % | **0.55** | 0.38 | **0.45** |
| 2025 (12 positives, window incomplete) | Round 1, CRITICAL | 32 % | 0.05 | 0.33 | 0.08 |
| | Round 2, CRITICAL | 37 % | 0.10 | 0.83 | 0.17 |
| | **Net loss** | 5 % | **0.36** | 0.42 | **0.39** |

Value beyond the net-loss rule, measured on profitable company-years only (where that rule flags nothing): the risk
score ranks them with AUC 0.74 on 2024 (18 positives among 257), and round 2 at ≥ HIGH catches 14 of those 18
(precision 0.09 against a base rate of 0.07). On 2025 the AUC is 0.53, on only 7 positives.

What the round-2 fit shows:

- **The level rules carry the gain.** Adding them alone gives the same CRITICAL numbers on both test years; the
  re-fitted thresholds only trim the ≥ HIGH tier (2024: 68 % → 61 % of company-years flagged, precision 0.13 → 0.15),
  and the top of the grid is flat. The CRITICAL tier now holds 78 % of all positives, and LOW
  company-years are positive 3.5 % of the time (round 1: 9.4 %), so the ladder no longer hides companies already in
  trouble.
- **HIGH is still not informative** (positive 3.6 % of the time, the same as LOW). Many paths lead to HIGH (any one
  risk signal plus weak cash conversion, a margin squeeze, or low coverage), and the grid did not touch those.
- **Precision is the gap.** The engine flags a third of the market as CRITICAL because negative CFO also makes a
  company-year CRITICAL; the net-loss rule flags 7 %.
- The thresholds were not tuned further after seeing the test years: any change made now would be fitted to them.
  A clean next test needs data the design has not seen (the rest of the 2025 window, which closes in 2027, or fiscal
  2026 statements).

## What this changes

- The synthetic-data results in the README measure how well the engine recovers patterns it was designed for. This
  study is the first test against real outcomes, and it shows that the alert levels do not transfer.
- The risk score is the part that does carry information (AUC 0.72; the top decile is twice the base rate), so a
  ranking view ("review these first") is more defensible than the severity labels.

## Next steps

Done in round 2: time-split re-calibration, level rules, no positive-scenario override of a level rule.

**Update, after this study:** items 2, 4 and 5 below were taken up. A pre-registered test on fiscal 2018–2021 confirmed the ranking among profitable companies (AUC 0.68, 0.58–0.76) and confirmed that the alert levels still lose to the net-loss rule ([history-test-results.md](history-test-results.md)). A pre-registered scorecard using audit-opinion, filing-delay and market inputs failed at this sample size ([round3-results.md](round3-results.md)); on about 1,000 new companies the engine ranking held and a scorecard trained on the original companies did slightly better ([round4-results.md](round4-results.md)).

1. **Fix precision, not recall:** drop negative CFO alone as a CRITICAL trigger, and rebuild the HIGH tier around
   fewer, stronger combinations. Design on 2023–2024, then test once on data not yet seen.
2. **Use the risk score as a ranking for profitable companies** ("review these first"), which is where it adds
   something the net-loss rule cannot.
3. **Industry-relative thresholds** for interest coverage and debt maturity instead of absolute cut-offs.
4. **Longer history:** four statement years allow only a 1-year horizon; 2018–2021 statements would allow a 2-year
   one and a larger training set.
5. **Inputs the exchange uses:** audit opinion and filing delays, not in this dataset.

## Limitations

- Company names appear only to make the results checkable. Engine ratings are automated outputs of a model that this
  study shows to be unreliable; they are not an assessment of any company and not investment advice.

- 76 positive cases, 3 years: intervals are wide, and the 2025 year has only 12 positives.
- Exchange status is a proxy for financial distress, not the same thing (see point 3 above).
- `financial_notes.csv` is mostly empty: debt maturity is approximated by short-term debt / total debt; the audit
  opinion, credit terms and customer concentration are unknown.
- Operating profit is mapped as gross profit − selling − admin expenses (before financial income and interest); a
  different mapping would move interest-coverage results.
- Source figures are as published; errors in the source cannot be ruled out (for example KPF reports revenue of
  exactly 1,000 and 2,000 VND million in 2022–2023).
