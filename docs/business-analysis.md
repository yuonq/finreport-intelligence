# Business analysis

How the business problem was turned into requirements, and where each requirement lives in the product.
The personas and the as-is process are illustrative: they describe a typical credit-review team, not a specific organisation.

## 1. Problem statement

| | |
|---|---|
| **Who** | Credit and financial analysts who review a portfolio of corporate borrowers or investees every year. |
| **Pain** | They reconcile 4 statements × 5 years × a dozen companies by hand in spreadsheets. Formulas slip, peer comparison takes days, and written commentary rarely states which numbers it rests on. |
| **Impact** | Early warning signs (receivables and inventory piling up, operating cash fading, debt climbing) are missed while revenue still grows. On the 18 labelled cases, a revenue-and-profit-only review catches **8 of 12** high-risk company-years. |
| **Goal** | Shorten the annual review, catch deterioration a year earlier, and make every conclusion checkable down to the source cell, while the analyst keeps the final decision. |

## 2. Stakeholders

| Stakeholder | Interest | Role in the product |
|---|---|---|
| Credit analyst | Faster, defensible reviews | Primary user: reviews alerts, accepts or rejects them |
| Risk manager / head of credit | One prioritised view of the portfolio | Reads the industry overview and the review queue |
| Internal audit / compliance | Every decision is traceable | Uses the evidence cells and the decision log |
| Data owner (finance team) | Clean, consistent statements | Supplies the dataset; receives integrity-check results |

## 3. Personas

**Linh, credit analyst (3 years' experience).** Reviews 12–15 companies each quarter in Excel. Knows the ratios but loses most of the time on data cleaning and copy-paste. Needs to explain each rating to a manager who asks "which number says that?".
*Needs:* recomputed ratios she can trust, a short list of what to look at first, and commentary she can paste into a memo.

**Minh, head of credit.** Owns the portfolio's risk appetite and signs off on watch-list changes. Has 15 minutes per review cycle for the dashboard.
*Needs:* how many companies are on alert this year, who moved levels, and whether the tool is reliable enough to depend on.

## 4. Process: as-is and to-be

**As-is (manual)**

```mermaid
flowchart LR
    A[Collect statements<br/>PDF / Excel] --> B[Re-key into<br/>spreadsheet]
    B --> C[Compute ratios<br/>by hand]
    C --> D[Compare with peers<br/>ad hoc]
    D --> E[Write commentary]
    E --> F{Manager review}
    F -- questions --> C
    F -- approved --> G[Watch list]
```

Bottlenecks: re-keying and formula errors (B, C), no consistent peer baseline (D), commentary not tied to numbers (E), and a rework loop when the manager challenges a figure (F back to C).

**To-be (with FinReport Intelligence)**

```mermaid
flowchart LR
    A[Load dataset] --> B[Integrity checks]
    B -- fail --> X[Return to data owner]
    B -- pass --> C[Engine: ratios, signals,<br/>severity, priority]
    C --> D[Independent verify +<br/>number-guard]
    D --> E[Review queue<br/>sorted by priority]
    E --> F{Analyst decision}
    F -- accept / reject + reason --> G[Decision log<br/>with data fingerprint]
    G --> H[Watch list / export]
```

What changes: computation and peer comparison are automatic (C), every number is checked twice before anyone sees it (D), the analyst starts from a prioritised queue (E), and the decision is recorded with its reason and the exact data version (G).

## 5. Scope

| In scope | Out of scope |
|---|---|
| Annual statements for one sub-industry, 5 years | Quarterly data, market prices, credit ratings from agencies |
| Ratio calculation, risk signals, severity, priority | Automated lending or investment decisions |
| Vietnamese commentary and Q&A assistant | Forecasting future statements |
| Analyst accept/reject with audit trail | Multi-user accounts and permissions |

## 6. User stories

Priority uses MoSCoW (Must, Should, Could).

| ID | Priority | As a… | I want… | So that… |
|---|---|---|---|---|
| US-01 | Must | analyst | ratios recomputed from raw statements and verified independently | I never present a wrong number |
| US-02 | Must | analyst | a review queue sorted by severity and risk | I look at the riskiest companies first |
| US-03 | Must | analyst | each alert to list the exact source cells it relies on | I can answer "which number says that?" |
| US-04 | Must | analyst | to accept or reject an alert with a reason | the final call stays with me and is recorded |
| US-05 | Must | data owner | bad or implausible data flagged before analysis | conclusions are not built on broken inputs |
| US-06 | Should | head of credit | an industry view of alert levels by year | I see how portfolio risk is moving |
| US-07 | Should | analyst | to test "what if DSO and inventory days return to target" | I can discuss concrete remedies with the client |
| US-08 | Should | analyst | to ask questions in Vietnamese, with typos | I get figures without navigating screens |
| US-09 | Could | head of credit | to see how accurate the alerts are | I know how far to rely on the tool |

**Acceptance criteria (selected)**

- **US-01.** *Given* a dataset, *when* the engine runs, *then* every one of the 18 core ratios is recomputed by a second implementation and matches, and any commentary whose figures differ from the computed values is blocked.
- **US-02.** *Given* a fiscal year, *when* the queue is shown, *then* ranks form a permutation 1…N and no company with a lower severity is ranked above one with a higher severity.
- **US-03.** *Given* an alert, *then* every evidence reference (`file:field@year`) resolves to an existing cell in the dataset.
- **US-04.** *Given* an alert, *when* the analyst rejects it without a reason, *then* the decision is not saved; *when* a reason is given, *then* the log stores time, analyst, decision, reason and the dataset fingerprint.
- **US-05.** *Given* a statement where assets ≠ liabilities + equity, or a balanced statement that jumps ×3 or ÷3 in one year, *then* the row is flagged and missing cells are never imputed.

## 7. Requirements traceability

| Req. | Requirement | Implemented in | Verified by |
|---|---|---|---|
| US-01 | Ratio calculation and independent verify | `finreport/metrics.py`, `finreport/pipeline.py` | `test_formulas_match_hand_calculation`, `test_every_row_passes_independent_verify_and_number_guard` |
| US-01 | Number-guard on commentary | `finreport/guard.py` | `test_guard_blocks_a_tampered_number`, `test_guard_blocks_label_mismatch` |
| US-02 | Priority ranking | `finreport/pipeline.py`, screen **Alert centre** | `test_priority_rank_is_a_permutation_within_each_year`, `test_higher_severity_is_ranked_first` |
| US-03 | Evidence cells | `finreport/kpi.py` (`traceability`) | Evidence traceability KPI 677 / 677 |
| US-04 | Accept/reject with audit log | `app/views/alerts.py`, `app/core.py` (decision log) | UI suite (`tests/suites/suite_ui.py`) |
| US-05 | Integrity and implausible-jump checks | `finreport/metrics.py` (`validate`) | `test_broken_accounting_identity_is_flagged`, `test_balanced_but_implausible_jump_is_flagged` |
| US-06 | Industry overview | `app/views/overview.py`; SQL queries 7–8 | UI suite; `analysis/README.md` |
| US-07 | Working-capital what-if | `app/views/whatif.py` | What-if suite: 180 cases against an independent calculation |
| US-08 | Vietnamese Q&A assistant | `finreport/ask.py`, `finreport/chatbot.py` | 107 free-text and 77 dialogue cases |
| US-09 | KPI screen and robustness study | `finreport/kpi.py`, `tools/robustness_study.py` | `test_alert_detection_beats_every_baseline` |

## 8. Non-functional requirements

| ID | Requirement | Target | Result |
|---|---|---|---|
| NFR-01 | Performance | full engine < 10 s for 60 company-years | ≈ 0.3 s |
| NFR-02 | Explainability | every alert has a reason and evidence cells | 100 % |
| NFR-03 | Offline operation | works without Internet; the LLM assistant is optional | yes |
| NFR-04 | Data privacy | API keys stored outside the repository | `%LOCALAPPDATA%\FinReport` |
| NFR-05 | Accessibility | text contrast meets WCAG AA | design suite, 20 / 20 |
| NFR-06 | Portability | Windows and Linux, Python 3.11–3.13 | CI matrix green |

## 9. Success metrics

| Metric | Baseline | Target | Result (synthetic data) |
|---|---|---|---|
| High-risk cases caught | 8 / 12 (revenue and profit only) | ≥ 10 / 12 | 12 / 12 in-sample, 10 / 12 leave-one-out |
| Alert F1 | 0.60–0.83 (3 simple baselines) | > best baseline | 1.00 in-sample, 0.96 leave-one-out |
| Ratio accuracy | n/a | ≥ 95 % | 324 / 324 |
| Q&A accuracy | n/a | ≥ 85 % | 30 / 30 |
| Early warning | n/a | alert no later than the label | 3 of 9 companies alerted 1–2 years earlier, none later |

## 10. Business rules (summary)

- **Severity levels:** LOW, MEDIUM, HIGH, CRITICAL. An alert means MEDIUM or above.
- **Signals:** 17 atomic signals combine into a scenario, for example receivables growing more than 15 points faster than revenue, or CFO / net income below 0.8.
- **Peer baseline:** industry median per year, with robust z-scores. Thresholds live in a single table (`finreport/signals.py`) and can be changed in the UI.
- **No imputation:** a missing input leaves the ratio empty, and CFO / net income is "not meaningful" when net income ≤ 0.
- **Human in the loop:** the tool never changes a rating on its own; the analyst's accept/reject is final and logged.

## 11. Assumptions, constraints and risks

| Type | Item | Mitigation |
|---|---|---|
| Assumption | Statements follow the column dictionary in `datapack/metadata/` | Schema check on load; clear error listing missing columns |
| Constraint | Only 18 labelled cases, all synthetic | Leave-one-out and ±10 % threshold-noise studies; limitations stated in the README |
| Risk | Thresholds tuned for one sub-industry | Thresholds centralised and editable; re-calibrate per sector |
| Risk | Over-reliance on automated ratings | Human decision required, reason mandatory, decisions logged with data version |
| Risk | LLM assistant states a wrong number | Number-guard rejects any figure that does not match the engine; offline fallback |
