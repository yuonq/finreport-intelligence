# FinReport Intelligence

**Explainable early-warning system for corporate financial health, tested on 279 real Vietnamese listed companies: every number is calculated, independently verified, then explained, and every alert points back to the exact source cell.**

[![CI](https://github.com/yuonq/finreport-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/yuonq/finreport-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## In 30 seconds

- **Problem.** Credit analysts reconcile four financial statements across years and companies by hand. Early warning signs (receivables and inventory swelling, operating cash flow fading, debt climbing) are easy to miss while revenue still grows.
- **Approach.** A deterministic rule engine recomputes 23 ratios from the raw statements and raises alerts from 17 risk signals. It writes commentary in which every figure is checked against the computed value, and every alert points to its source cells.
- **Real result.** On 279 Vietnamese listed companies (837 company-years, thresholds frozen), the alert levels did no better than chance; a plain net-loss rule did (lift 5.8×). What held up in pre-registered tests, including about 1,000 new companies, is ranking profitable companies by risk (AUC 0.64–0.74).
- **Lesson.** Rules tuned on synthetic data did not transfer to real companies. Testing against real exchange notices, and reporting the negative result, changed the product: the app now leads with net loss, then a review-first list of profitable companies.

**Live demo:** <https://finreport-intelligence-djnueebdxvjjec4gkovzrd.streamlit.app/> (free hosting: if the app is asleep, it wakes in about 30 seconds) · **Full story:** [real-data case study](docs/case-study.md)

## Tóm tắt (Tiếng Việt)

- **Bài toán.** Chuyên viên tín dụng đối chiếu thủ công bốn báo cáo tài chính qua nhiều năm, nhiều doanh nghiệp. Dấu hiệu sớm (phải thu, tồn kho phình ra, dòng tiền kinh doanh yếu đi, nợ vay tăng) dễ bị bỏ sót khi doanh thu vẫn tăng.
- **Cách làm.** Bộ quy tắc tất định tính lại 23 chỉ số từ báo cáo gốc và phát cảnh báo từ 17 tín hiệu rủi ro. Mỗi con số trong nhận xét được đối chiếu với giá trị đã tính, mỗi cảnh báo dẫn về đúng ô dữ liệu nguồn.
- **Kết quả thật.** Trên 279 doanh nghiệp niêm yết Việt Nam (837 năm-doanh nghiệp, giữ nguyên ngưỡng), các mức cảnh báo không tốt hơn ngẫu nhiên; quy tắc đơn giản "doanh nghiệp lỗ" tốt hơn (lift 5,8×). Điều đứng vững qua các kiểm định đăng ký trước, kể cả trên khoảng 1.000 doanh nghiệp mới, là khả năng xếp hạng rủi ro trong nhóm doanh nghiệp có lãi (AUC 0,64–0,74).
- **Bài học.** Ngưỡng hiệu chỉnh trên dữ liệu tổng hợp không áp dụng được cho doanh nghiệp thật. Kiểm định với cảnh báo thực tế của sở giao dịch và công bố cả kết quả âm đã thay đổi sản phẩm: ứng dụng nay ưu tiên tín hiệu lỗ, sau đó là danh sách doanh nghiệp có lãi cần xem trước.

Giao diện demo mặc định bằng tiếng Việt. Không phải khuyến nghị đầu tư.

## Key numbers

- **Real data (279 listed companies, 2022–2025).** Alert severity ≥ HIGH flags 68 % of company-years with no lift; the net-loss rule reaches precision 0.54 / recall 0.47. Round 2 (thresholds re-fitted on earlier years) lifts CRITICAL recall on unseen 2024 from 0.52 to 0.77, but precision stays at 0.24 against 0.57 for the net-loss rule. Details in [Results](#results).
- **Synthetic data (design check, not accuracy).** The project's own generator injects the scenarios the rules detect, so these scores show the engine recovers designed patterns: 324/324 ratios match the reference, 30/30 Q&A answers are correct, and F1 is 0.98 on 50 freshly generated datasets with thresholds frozen (simple baselines: 0.63–0.76).
- **Engineering.** 120 unit tests and 7 integration suites, CI on Ubuntu and Windows; the full engine runs in about 0.3 s.

**Skills shown:** financial-statement analysis (liquidity, leverage, working capital, cash quality) · Python and pandas · rule-based risk modelling with an honest evaluation (baselines, leave-one-out, pre-registered out-of-sample tests) · SQL (CTEs, window functions) · data engineering (Parquet, DuckDB, dbt: bronze/silver/gold layers, data tests, lineage) · Power BI (star schema, DAX, PBIP report) · business analysis (personas, user stories, traceability) · Streamlit UI in Vietnamese and English · testing and CI.

**Project documents:** [Real-data case study](docs/case-study.md) · [Write-up: what failed and what I changed](docs/writeup-real-data.md) · [Business analysis](docs/business-analysis.md) (problem, personas, process, user stories, traceability) · [SQL analysis](analysis/README.md) (10 business questions) · [Power BI report](analysis/powerbi/README.md) · [Deploy a demo](docs/deploy.md)

![Industry overview](docs/screenshots/overview.png)

> The UI and the engine commentary are bilingual: switch between Tiếng Việt and English in the sidebar, or open the app with `?lang=en`. The Q&A assistant answers in Vietnamese only. The default sample companies and figures are **synthetic**; `datapack_real/` holds published data of real listed companies (see [Data](#data)).

## Highlights

- **Calculate → Verify → Explain.** 23 ratios from one formula table; a second, independent implementation re-derives the 18 core ratios for every row; a number-guard parses each generated sentence and checks every figure against the computed value.
- **Cell-level evidence.** Every alert lists the exact `file:field@year` cells it relies on (677/677 resolve to real cells).
- **Interpretable risk model.** 17 atomic signals → scenario, severity (LOW…CRITICAL), health label, risk score and priority rank. All 34 thresholds live in a single table (`finreport/signals.py`) and can be changed live in the UI.
- **Honest evaluation.** Beats three simple baselines, plus a leave-one-out re-calibration study and a ±10 % threshold-noise study to check for overfitting (results and caveats [below](#results)).
- **Data-quality gates.** Accounting identities, key integrity, cash continuity and an *implausible-jump* check (a balanced statement that is suddenly ×3 or ÷3 is flagged). Missing cells are never imputed.
- **Bilingual UI.** Every screen, chart label and number format switches between Vietnamese (`12.345,6`) and English (`12,345.6`). The English commentary goes through the same number-guard, and a test fails if any UI string lacks a translation.
- **Assistant with guardrails.** An offline, rule-based Vietnamese Q&A assistant (typo- and accent-tolerant, keeps context across turns). On the real dataset it also answers by quarter, half year, nine months or the last four quarters ("doanh thu 6 tháng đầu năm 2025 của FPT"), with the same period a year earlier, from quarterly statements. An optional Gemini mode may only obtain numbers through engine function calls, and any figure that does not match the engine is rejected.
- **SQL and BI layer.** Ten business questions answered in SQL (CTEs, window functions, self-joins) over the statements and the engine output, plus a four-page Power BI report (PBIP: star schema, 24 DAX measures, custom theme) generated from code.
- **Data warehouse.** The three real datasets (1,310 companies, 11,467 company-years, 7,225 quarterly reports) landed as Parquet with lineage columns, then built into bronze, silver and gold layers in DuckDB with dbt: a star schema, 66 data tests (keys, relationships, accounting identities, SQL ratios equal to the Python engine's) and a CI job. Source gaps are reported, never corrected. See [warehouse/](warehouse/README.md).
- **What-if and stress testing.** Working-capital what-if (DSO / inventory days → cash released, CFO, FCF), live threshold editing and input editing, with a diff against the baseline run.

## Screens

Screenshots of the English UI. The same screens in Vietnamese are in [docs/screenshots/vi/](docs/screenshots/vi/).

| Company profile | Alert centre (evidence and decision) |
|---|---|
| ![Company profile](docs/screenshots/company.png) | ![Alert centre](docs/screenshots/alerts.png) |
| **Working-capital what-if** | **KPIs, recomputed live** |
| ![What-if](docs/screenshots/whatif.png) | ![KPI](docs/screenshots/kpi.png) |

## Quick start

Requires Python 3.11–3.13. Runs fully offline.

```bash
git clone https://github.com/yuonq/finreport-intelligence.git
cd finreport-intelligence
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt -e .              # the engine is the installable package `finreport`
streamlit run app/streamlit_app.py
```

On Windows you can instead double-click `run_app.bat`, which creates the virtual environment on first run and opens the browser.
Deep links work, for example `http://localhost:8501/?page=alerts` (`home`, `overview`, `company`, `alerts`, `whatif`, `verify`, `kpi`). Add `&lang=en` to open the English UI. The real listed-company dataset opens by default; add `&data=synthetic` for the synthetic dataset that the KPI answer keys belong to.

Command-line pipeline (no UI):

```bash
python -m finreport.pipeline datapack outputs datapack/templates/alerts_template.csv
python -m finreport.qa datapack datapack/reference/qa_questions.csv outputs/qa_answers.csv datapack/reference/qa_answer_key.csv
```

## How it works

```mermaid
flowchart LR
    A[Dataset<br/>5 CSV files] --> B[Load and<br/>integrity checks]
    B --> C[Calculate<br/>23 ratios]
    C --> D[Trends +<br/>industry median]
    D --> E[17 signals]
    E --> F[Scenario · severity<br/>health · risk score]
    C --> V[Verify<br/>independent recompute]
    F --> X[Explain<br/>Vietnamese + English commentary]
    X --> G{Number-guard:<br/>every figure matches?}
    V --> G
    G -- yes --> O[Alert + evidence cells<br/>+ priority rank]
    G -- no --> H[Blocked:<br/>flagged for human review]
    O --> UI[Streamlit UI · CSV export · audit trail]
```

| Layer | What it does | Code |
|---|---|---|
| Metrics | Formula table with source fields; prior-year metrics are left empty in the first year instead of being invented | `finreport/metrics.py` |
| Signals | YoY and 2-year trends, peer median and robust z-scores per year; 17 signals; scenario/severity rules | `finreport/signals.py` |
| Pipeline | Verify, explain, confidence, priority ranking, audit trail | `finreport/pipeline.py` |
| Guard | Tokenises the commentary, binds each number to a metric family and checks it against computed values | `finreport/guard.py` |
| Q&A | Numerical Q&A parser, free-text assistant, quarter / half-year figures, optional LLM tool-calling with the same guard | `finreport/qa.py`, `ask.py`, `chatbot.py`, `periods.py`, `llm.py` |
| Evaluation | KPIs, baselines, traceability, robustness and out-of-sample studies | `finreport/kpi.py`, `tools/robustness_study.py`, `tools/holdout_study.py`, `tools/real_validation.py`, `tools/real_calibration.py`, `tools/history_test.py`, `tools/round3.py`, `tools/round4.py` |
| Warehouse | CSV → Parquet (bronze) → dbt staging and intermediate (silver) → star schema (gold) in DuckDB, with data tests | `warehouse/load_bronze.py`, `warehouse/models/`, `warehouse/tests/` |
| UI | Streamlit shell, shared components, one module per screen; `T()` looks up the English text for each Vietnamese UI string | `app/streamlit_app.py`, `app/ui/`, `app/views/`, `app/i18n.py` |

More detail on the screens and the assistant (in Vietnamese): [docs/user-guide.vi.md](docs/user-guide.vi.md).

## Results

All numbers below are reproduced by `python tests/run_all.py` and are recomputed live on the **KPI** screen.

| KPI | Result | Reference |
|---|---|---|
| Calculation accuracy (18 ratios × 18 reference rows, unit-based tolerance) | **324 / 324** | target ≥ 95 % |
| Numerical Q&A accuracy (30 reference questions) | **30 / 30** | target ≥ 85 % |
| Alert detection P / R / F1 (18 labels, in-sample) | **1.00 / 1.00 / 1.00** | 3 baselines: F1 0.60–0.83 |
| High/Critical recall (in-sample) | **12 / 12** | baselines: 0.50–0.83 |
| Leave-one-out (10 key thresholds re-fitted on 17 labels, scored on the held-out one) | 16 / 18 alerts, F1 0.96, exact severity 15 / 18 | out-of-sample estimate of the calibration procedure |
| All 34 thresholds jittered ±10 % at once (100 runs) | 67 % of runs keep 18 / 18; worst run 17 / 18 | result not on a knife edge |
| **Out-of-sample: 50 new datasets, thresholds frozen** (881 labels) | **P / R / F1 1.00 / 0.96 / 0.98** · high-risk 447 / 468 (96 %) · scenario 88 % · exact severity 79 % | baselines on the same data: F1 0.63–0.76, high-risk recall 58–70 % |
| **Real companies: 279 listed firms, 837 company-years, thresholds frozen** (78 later exchange notices) | severity ≥ HIGH: flags 68 %, P 0.09 / R 0.68 (lift 1.0×) · CRITICAL: P 0.15 / R 0.54 · risk-score AUC 0.71 | net-loss rule: P 0.54 / R 0.47 (lift 5.8×) — [case study](docs/case-study.md) (corrected run; see its correction note) |
| Real companies, round 2: level rules + thresholds fitted on 2023, **tested on 2024** (31 notices) | CRITICAL: P 0.24 / R 0.77 / F1 0.36 (round 1: 0.18 / 0.52 / 0.27) · profitable firms only: risk-score AUC 0.74 | net-loss rule: P 0.57 / R 0.39 / F1 0.46 |
| **Pre-registered out-of-sample test: fiscal 2018–2021** (1,107 company-years, 85 notices; plan committed before the run) | risk-score AUC **0.76** (0.68–0.83) · profitable firms only **0.68** (0.58–0.76): hypothesis supported · CRITICAL F1 0.27 | net-loss rule F1 0.52: still the better alarm — [results](docs/history-test-results.md) |
| Round 3: pre-registered L1-logit scorecard (profitable, not-yet-flagged firms; train 2018–2021, test 2023–2025) | **failed**: the registered penalty rule kept no variable (AUC 0.50); app keeps round 2 | engine score AUC 0.64; Altman Z″ 0.50 — [results](docs/round3-results.md) |
| **Round 4: ~1,000 new companies, pre-registered** (fiscal 2018–2024; 480 / 231 events) | frozen engine, profitable firms: AUC **0.64** (0.62–0.67), supported · scorecard trained on the 279, tested on new firms: AUC **0.66** (0.61–0.69), +0.05 over the engine score | Altman Z″ 0.57; net-loss rule still the better alarm — [results](docs/round4-results.md) |
| Evidence traceability | 677 / 677 cells | 100 % |
| Verify / number-guard / data integrity | 60 / 60 · 388 / 388 numbers · 708 / 708 checks | 100 % |
| Latency (full engine incl. Q&A) | ≈ 0.3 s for 60 company-years | < 10 s |

**Out-of-sample check.** `python tools/holdout_study.py 50` builds 50 new datasets that the rules were never tuned on: each draws 12 companies at random from the 12 scenario archetypes (so the peer group and industry median change), shifts their base levels (margins, DSO, DIO, borrowings) by up to ±20 %, scales every year-on-year change by a random intensity between 0.6× and 1.4×, and rebuilds balanced statements. Labels follow a rule fixed before the engine was run (a risk label drops one level when intensity < 0.8). Thresholds were **not** changed after seeing these results. 17 of the 21 missed alerts fall in two groups: early, mild stress (10, mostly a MEDIUM label in the first year of a revenue-led cash squeeze) and debt-funded expansion in its final year (7), which matches the weakness found by leave-one-out. Full results: [`outputs/holdout.json`](outputs/holdout.json).

**Real-data check.** `python tools/real_validation.py` runs the engine, thresholds unchanged, on published statements of 279 non-financial companies listed on HOSE, HNX and UPCoM ([`datapack_real/`](datapack_real/README.md)) and scores each company-year against whether the exchange issued a warning, control, restricted-trading or delisting notice in the following 12 months. The result is negative and is reported as such: thresholds tuned on synthetic peers fire on most real companies (median interest coverage is 3.5×, so the ICR < 4 signal is on for 45 % of company-years), a positive scenario can force severity to LOW for a company already under control, and the exchange acts on levels (losses, negative equity) that the trend-based rules do not weigh. A second round, `python tools/real_calibration.py`, adds level rules (net loss, consecutive losses, negative equity, accumulated losses) that a positive trend can no longer switch off, and re-fits four thresholds on earlier years only (fit 2023 → test 2024, fit 2023–2024 → test 2025). It runs as a separate profile, `signals.TH_VN`, so every synthetic-data result above is unchanged. Recall on the unseen years rises sharply, precision does not reach the net-loss rule, and the thresholds were not tuned further after seeing the test years. Full analysis, intervals and next steps: [docs/case-study.md](docs/case-study.md).

**Pre-registered test on older years.** Before anything was run, the plan for a test on fiscal 2018–2021 was committed ([docs/preregistration-history.md](docs/preregistration-history.md)): statements rebuilt from VNDirect for the same companies (accepted only after a source-agreement gate on 2022–2025), exchange notices collected from HOSE and HNX, and label rules checked against the published labels on 2023+ notices only (κ 0.81). The round-2 engine, frozen by file hash, ranks companies as well as on the years it was built on, and ranks profitable companies better than chance (lower bound 0.58). Its alert levels still lose to the net-loss rule. A third round, a calibrated scorecard, was also pre-registered and failed: with 33 events in training, the registered penalty kept no variable. Both negative results are reported: [docs/history-test-results.md](docs/history-test-results.md), [docs/round3-results.md](docs/round3-results.md).

**New companies (round 4).** The last test used about 1,000 listed companies outside the original 279, whose data was downloaded only after the plan was written ([docs/preregistration-round4.md](docs/preregistration-round4.md)). The frozen engine ranks their profitable company-years better than chance (AUC 0.64, 480 events), and a scorecard trained on the original companies with a looser penalty rule (declared in advance, after round 3) does slightly better (0.66) and meets its registered rule, so on the real dataset the app now leads with the signals that held up: a net loss first, then, for profitable companies, a review-first list ranked by the scorecard's 12-month probability; the alert levels are shown as a secondary signal. The margin is small and the alert levels still lose to the net-loss rule: [docs/round4-results.md](docs/round4-results.md). Every file hash quoted in the plans can be checked with `python tools/verify_hashes.py` (hashes were taken on a Windows checkout; the script normalises line endings).

**Limitations, stated plainly.** The data and its labels come from this project's own generator, which injects the same scenario types the rules were built to detect, so these scores measure how well the engine recovers designed patterns, not real-world accuracy. Only 18 labelled cases exist, and the rule structure was designed with those scenario types in mind. The leave-one-out study tests the threshold calibration, not that design choice. The perfect in-sample score is therefore an upper bound. The out-of-sample check above varies levels, intensities and peer groups, but it reuses the same 12 scenario types, so it measures robustness within those patterns, not accuracy on real companies or on kinds of distress the generator does not produce. The real-data check above shows that these scores do not carry over to real companies. The industry median comes from 12 firms in one sub-industry, so thresholds must be re-calibrated for other sectors. The number-guard checks figures, not qualitative wording. Known misses in leave-one-out: C005/2025 (labelled CRITICAL) is rated LOW and C004/2024 (labelled HIGH) is rated MEDIUM; 3 of the 18 held-out cases get the wrong severity.

## Analytics: SQL and Power BI

`python analysis/run_analysis.py` loads the raw statements, the labels and the engine output into SQLite (`analysis/finreport.sqlite`), runs every query in [`analysis/sql/`](analysis/sql/) and writes [`analysis/README.md`](analysis/README.md) with each query, its result and the business insight. Examples: revenue grew 7.9 % in 2025 while net margin slipped to 8.1 %; five companies grew revenue while operating cash flow fell; the engine flagged 3 of 9 future high-risk companies 1–2 years before their label.

The same run exports a star schema (`dim_company`, `dim_severity`, `fact_company_year`, `fact_labels`; `dim_year` is a calculated table) to [`analysis/powerbi/data/`](analysis/powerbi/data/). [`analysis/powerbi/build_pbip.py`](analysis/powerbi/build_pbip.py) turns it and the [DAX measures](analysis/powerbi/measures.dax) into a Power BI project (`FinReport.pbip`: TMDL model, PBIR report, custom theme) with four pages: industry overview, risk monitor, company profile and model quality. Open it in Power BI Desktop and click Refresh; see the [Power BI guide](analysis/powerbi/README.md).

![Power BI risk monitor](analysis/powerbi/screenshots/risk.png)

## Testing

```bash
pip install -r requirements-dev.txt
pytest                 # 120 unit tests (7 need warehouse/requirements.txt, else skipped) + 7 integration suites (≈ 5 min)
pytest -m "not slow"   # skip the two full-UI suites
pytest tests/unit --cov=finreport --cov=tools   # coverage
ruff check .
```

- `tests/unit/`: formulas against hand calculation, no-imputation rule, integrity and spike checks, pipeline invariants, guard acceptance and tampering (Vietnamese and English), KPI and Q&A grading, translation coverage.
- `tests/suites/`: end-to-end scripts covering the Streamlit UI through `streamlit.testing` AppTest (7 screens × 2 years, accept/reject flow, assistant, every screen in English), 107 free-text questions (typos, missing accents, out-of-scope), the LLM assistant against a fake HTTP server, 180 what-if cases against an independent calculation, the verify screen, and WCAG contrast plus design-token checks.
- Historical data: `tests/unit/test_history.py` checks the source-agreement gate, schema, label timing, label agreement and the registered result; `tests/unit/test_round3.py` checks the scorecard code; `tests/unit/test_round4.py` checks the new-company data, the bundled scorecard scores and the registered result.
- Real data: `tests/unit/test_real_dataset.py` checks the real dataset's schema, accounting identities and label timing, the level rules, and a regression floor on the published real-data result; the UI suite also opens the real dataset (both peer views, 7 screens).
- Coverage of the engine core from unit tests: `signals` 98 %, `metrics` 92 %, `pipeline` 90 %, `guard` 87 %, `kpi` 95 %. The assistant modules (`ask`, `chatbot`, `llm`) are exercised by the integration suites, which run as separate processes and are not counted.
- CI runs lint and the full test matrix (Ubuntu and Windows, Python 3.11 and 3.13) on every push. Dependencies have upper bounds; `requirements-lock.txt` pins the exact environment the suite passed in.

## Project structure

```
finreport/        rule engine: metrics, signals, pipeline, guard, Q&A, assistant, KPIs
app/              Streamlit UI
  streamlit_app.py  shell: sidebar, data loading, navigation
  core.py           single import for the screens; re-exports the four modules below
  presentation.py   colours, labels, metric metadata, number formatting
  dataset.py        find, upload and fingerprint a dataset; run the engine; what-if
  decision_log.py   analyst decisions and unrecognised questions
  variants.py       rerun the pipeline with edited thresholds or inputs
  ui/               theme tokens and shared components
  views/            one module per screen
  assets/           CSS, JS, images
datapack/         synthetic sample data (12 companies, 2021–2025, VND million)
datapack_real/    published statements of 279 Vietnamese listed companies (2022–2025) with exchange-notice outcomes
tests/            unit tests, integration suites, report generator
tools/            data generator, robustness, out-of-sample and real-data studies, live Gemini check, screenshot script
analysis/         SQL queries, analysis report, Power BI project (PBIP) with star schema and DAX measures
docs/             business analysis, deploy guide, user guide (Vietnamese), screenshots (English, Vietnamese)
```

## Optional: Gemini assistant

Disabled by default. Enable it in **Settings** in the sidebar and paste an API key, or set `GEMINI_API_KEY`. The key is stored outside the repository (`%LOCALAPPDATA%\FinReport\gemini.json`). The model has no direct access to numbers: it calls two engine functions, and every figure in its answer is checked against what the engine returned. If the check fails, the network is down or the quota runs out, the offline assistant answers instead.

## Data

`datapack/` is generated by `tools/generate_datapack.py` (fixed seed, so it is reproducible): 12 fictional building-materials companies, 2021–2025, `data_is_synthetic = TRUE`. It ships with a data dictionary, 18 labelled scenarios, 30 reference questions with an answer key, reference metrics and output templates. The labels describe the scenarios the generator injected (for example a receivables build-up or a debt-funded expansion), so they are ground truth by construction rather than expert judgement. The app also accepts any dataset with the same structure, either as a folder or as a `.zip` upload.

`datapack_real/` holds public data: financial statements of 279 non-financial companies as published on Vietstock/KBS, and exchange notices from HOSE/HNX, reshaped into the same schema by `tools/build_real_dataset.py` (unit VND million, `data_is_synthetic = FALSE`). Figures are not edited; `cashflow.csv` carries one extra column, the effect of exchange-rate changes on cash, so the cash-flow identity ties. `datapack_real/quarterly/quarterly.csv` adds quarterly statements of 270 of the companies (2020 Q1 to the latest quarter, VNDirect public data, built by `tools/build_quarterly.py` with the same line-item mapping); the assistant uses them for quarter and half-year questions, and the engine never reads them. Quarterly reports are unaudited, so four quarters do not always add up to the audited year: revenue agrees within 1 % for 95 % of company-years, net income within 10 % for 92 %, operating cash flow within 10 % for 80 % (`datapack_real/metadata/quarterly_report.json`). Round 1 used it only for scoring; the round-2 profile `TH_VN` was fitted on fiscal 2023–2024 (see the case study). The app opens it by default (the synthetic dataset is one click away under **Data source**, or `?data=synthetic`). On it the app uses `TH_VN` (level rules, peers within the same industry), labels the data as real, adds an industry filter, leads with the net-loss signal and a *review first* list of profitable companies ranked by the round-4 scorecard, and shows the real-data results, including where the engine loses to the net-loss rule, on the KPI page. Not investment advice.

## Author

Designed and built by [yuonq](https://github.com/yuonq).

## License

Code: [MIT](LICENSE). Bundled fonts (Be Vietnam Pro, Bricolage Grotesque): SIL Open Font License 1.1.
