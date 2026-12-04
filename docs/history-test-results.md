# Results: pre-registered out-of-sample test on fiscal 2018–2021

Plan: [preregistration-history.md](preregistration-history.md) (commit `10d1398`, written before any of this was
run). Everything below follows it; deviations are listed at the end. Raw results:
[`outputs/history_test.json`](../outputs/history_test.json), one row per company-year:
[`outputs/history_test_cases.csv`](../outputs/history_test_cases.csv).

## Verdict

| Endpoint | Result (95 % interval, company bootstrap) | Decision rule |
|---|---|---|
| 1. AUC of the risk score, all rows | **0.76** (0.68–0.83) | — |
| 2. AUC among profitable company-years | **0.68** (0.58–0.76) | lower bound > 0.5: **supported** |
| 3. CRITICAL vs net loss, F1 | CRITICAL 0.27 vs net loss **0.52**; difference −0.25 (−0.35 to −0.15) | **net loss is better** |

On four fiscal years the design never saw, 1,107 company-years and 85 exchange actions, the round-2 engine ranks
companies about as well as on the years it was built on (AUC 0.76 here, 0.72 there), and it carries real information
among profitable companies, where the net-loss rule says nothing. As an alarm it is still worse than the net-loss
rule: the CRITICAL tier flags 38 % of company-years and is right 16 % of the time; net loss flags 7 % and is right
62 % of the time.

So the README may now say, on pre-registered evidence: *the risk score ranks profitable companies better than chance
on unseen years*. It may not say that the alert levels beat the net-loss rule.

## Data and gates

- **Statements:** VNDirect annual statements for the same 279 companies, fiscal 2016–2021, built with the same
  mapping code as `datapack_real/` (`tools/build_history_dataset.py`). 1,644 company-years, 30 dropped for missing
  core lines. Accounting identities: 21 of 1,644 rows fail a hard check (cash on the balance sheet, A = L + E).
- **Source agreement gate (passed):** on fiscal 2022–2025, VNDirect and the current source agree within 1 % on net
  revenue for 97.8 % of company-years, net income 95.8 %, total assets 97.7 %, operating cash flow 95.9 %
  (gate: ≥ 95 % each). `datapack_history/metadata/source_agreement_gate.json`.
- **Notices:** 114,261 notices (HOSE issuer news; HNX and UPCoM disclosure lists, both boards for every company).
- **Label rules, checked on 2023+ notices only** against the published labels for fiscal 2023–2025: agreement
  95.5 %, Cohen's κ 0.81; 65 of the 66 published positives are found (the one missed is a move *out* of control,
  excluded by the registered definition); 24 extra positives, mostly decisions that *keep* a stock on warning or
  restricted trading on HNX/UPCoM, which the published labels count on HOSE but not on HNX. Publication dates found
  from notices for 65 % of rows, within 7 days of the published date in 94 %. Rules frozen at
  `tools/history_labels.py` sha256 `98dc1fc52eda416b…`; `datapack_history/metadata/label_validation.json`.
- **Rated rows:** fiscal 2018–2021, 1,107 company-years, 85 positives (7.7 %); 24-month label: 147.

## Secondary results (TH_VN)

| | Flags | Precision | Recall | F1 |
|---|---|---|---|---|
| Severity ≥ HIGH | 67 % | 0.10 | 0.91 | 0.19 |
| CRITICAL | 38 % | 0.16 | 0.81 | 0.27 |
| Top 10 % by risk score | 10 % | 0.28 | 0.36 | 0.32 |
| Net loss or negative CFO | 28 % | 0.19 | 0.69 | 0.30 |
| **Net loss** | 7 % | **0.62** | 0.45 | **0.52** |

- By year, AUC 0.75 / 0.76 / 0.81 / 0.73 (2018–2021); profitable-only 0.63 / 0.69 / 0.72 / 0.66.
- By exchange, AUC HOSE 0.73, HNX 0.72, UPCoM 0.83.
- 24-month label: AUC 0.71, profitable-only 0.65 (0.57–0.72); CRITICAL F1 0.36 vs net loss 0.40.
- Round-1 profile for reference: AUC 0.75, profitable 0.67, CRITICAL F1 0.24. The level rules of round 2 raise
  CRITICAL recall from 0.67 to 0.81 on unseen years, as they did on 2024.

## What it means

1. **The ranking generalises; the alarm design does not.** Same pattern as the case study, now on years the design
   never touched. The fix is not another threshold search; it is a different output (a calibrated probability and a
   review-first list) and a different question (which profitable, not-yet-flagged companies to look at). That is
   round 3: [design-scorecard-brief.md](design-scorecard-brief.md), [preregistration-round3.md](preregistration-round3.md).
2. **The added value is modest.** AUC 0.68 among profitable companies is better than chance with a clear margin, but
   47 positives among 1,046 rows is a thin base, and the interval is wide.

## Deviations and limitations

- **Two rule fixes after the plan was written, both made on 2023+ notices only, before any 2019–2022 label was
  computed:** same-day exchange decisions count (the published labels count them); the explanation of the audited
  profit change is accepted as the publication notice (HOSE issuer feeds do not carry the filings themselves).
- **`finreport/metrics.py` changed after the plan was committed** (sha256 now `910fb9287087a569…`, registered
  `17dfaeb6ef3d652c…`): two edits, both inside `validate()`, the data-integrity report (the cash-flow identity accepts
  the FX effect on cash; optional note columns may be empty). Removing them gives back the registered hash exactly.
  `validate()` does not feed the risk score or the alert levels (`pipeline.run` computes both before it reads the
  validation table), so the registered results are unaffected. Found while preparing round 4.
- **Issuer ids for companies that left HOSE** were recovered from their known HOSE notices; without that, nine
  distressed companies would have had no HOSE history. Companies that left HOSE before 2023 with no notice in the
  current dataset may still be missing notices.
- **Survivorship:** only companies still covered in 2026. Earlier delistings are absent (stated in the plan).
- **Labels from titles only;** attachments not read.

*Engine ratings are automated outputs, not an assessment of any company. Not investment advice.*
