# Pre-registration: out-of-sample test on fiscal years 2018–2021

Written on 2026-12-04, **before** the historical statements were mapped into the engine's schema and before any
historical outcome label was computed. Nothing below may change after the first result is seen; any later analysis
is reported as exploratory, next to this plan.

## Why

Round 2 of the case study ([case-study.md](case-study.md)) chose its design after looking at fiscal 2023–2025
outcomes, so those years can no longer test it. Earlier years can: the engine, its thresholds and the level rules
were never run against an outcome before fiscal 2023.

## Frozen engine

- Code: `finreport/signals.py` sha256 `81b07870141b89fa…`, `finreport/metrics.py` `17dfaeb6ef3d652c…`,
  `finreport/pipeline.py` `a544f3e7f620fad0…` (working tree on top of commit `f334908`).
- Profile under test: `signals.TH_VN` (level rules on, accumulated-loss rule on, ICR 3, debt due within 12 months
  40 %, D/A 35 %, HIGH risk-score cut-off 0.65, peers within industry). For reference only: `signals.TH` (round 1).
- The engine runs through `pipeline.run(root, th)` exactly as the app does.

## Data

- **Companies:** the same 279 companies as `datapack_real/`.
- **Statements:** annual statements, fiscal 2016–2021, from VNDirect's public finance API (VAS line items), mapped
  onto the same line items that `tools/build_real_dataset.py` uses, with the same mapping rules. No figure edited.
- **Source agreement gate:** before anything else, VNDirect is compared with the current source on fiscal 2022–2025,
  the years both cover. Gate: at least 95 % of company-years agree within 1 % on each of net revenue, net income,
  total assets and operating cash flow. If the gate fails, the test stops and the failure is reported.
- **Rated years:** fiscal 2018–2021 (each needs the prior year for trends, so 2016–2017 are inputs only).

## Outcome label (same definition as the published one)

- `risk_label_12m` = 1 when an eligible exchange notice is announced within 12 months after the company's audited
  annual statements for that fiscal year were published.
- Notices: HOSE issuer news and the HNX/UPCoM disclosure lists for every company, on every board.
- Eligible notice: a decision or notice that puts or keeps a stock on warning, control, restricted trading or
  suspension, or delists it, plus the company's own explanation or remediation letters about such a status (the
  published labels count those too). Moves *out* of a status are not eligible.
- The title rules are written and frozen using only notices from 2023 onward, scored against the published labels
  for fiscal 2023–2025 (agreement reported), and then applied unchanged to 2019–2022.
- Publication date: the first notice of the fiscal year's audited annual statements. If none is found, 31 March of
  the next year (the legal deadline is 90 days after year-end), and the row is flagged.
- `risk_label_24m`: same, within 24 months (secondary).

## Endpoints

Primary:

1. **AUC of the risk score**, all rated company-years.
2. **AUC of the risk score among profitable company-years** (net income ≥ 0), where the net-loss rule flags
   nothing. This is the engine's claimed added value. *Supported* if the lower bound of the 95 % interval is above 0.5.
3. **Precision, recall and F1 of the CRITICAL tier, against the net-loss rule** on the same rows.

Secondary: severity ≥ HIGH; top 10 % by risk score; the 24-month label; results by fiscal year and by exchange;
the round-1 profile for reference.

Uncertainty: 95 % intervals from a company-level bootstrap, 1,000 resamples, seed 20261204 (as in
`tools/real_validation.py`).

## Decision rules

- Endpoint 2 decides whether the README may say that the risk score adds information beyond the net-loss rule on
  years the design never saw. If the interval includes 0.5, it may not.
- Endpoint 3: the README reports whichever of CRITICAL or net loss has the higher F1, with intervals. A difference
  whose interval includes 0 is reported as "no clear difference".
- No threshold, rule or mapping changes after the first result. Bugs found afterwards are fixed, reported, and the
  test is re-run with both results shown.

## Known biases, stated in advance

- **Survivorship:** the sample is companies that were still covered in 2026. Companies delisted before then are
  missing, which removes some of the most severe outcomes and likely makes every predictor look worse at catching
  them.
- **Different statement source** for 2016–2021 (checked by the gate above, not removed by it).
- **Labels from titles only;** attachments are not read.
- Exchange rules on warning and control changed over 2019–2022; the label follows the rules in force at the time.
