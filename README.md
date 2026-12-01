# FinReport Intelligence

**Explainable early-warning system for corporate financial health: every number is calculated, independently verified, then explained, and every alert points back to the exact source cell.**

[![CI](https://github.com/yuonq/finreport-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/yuonq/finreport-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**Live demo:** <https://finreport-intelligence-djnueebdxvjjec4gkovzrd.streamlit.app/> (free hosting: if the app is asleep, it wakes in about 30 seconds)

**Project documents:** [Business analysis](docs/business-analysis.md) (problem, personas, process, user stories, traceability) · [SQL analysis](analysis/README.md) (10 business questions) · [Power BI model](analysis/powerbi/README.md) · [Deploy a demo](docs/deploy.md)

![Industry overview](docs/screenshots/overview.png)

Credit and financial analysts reconcile four statements × five years × a dozen companies by hand. Formulas slip, peer comparison is tedious, and written commentary rarely says which numbers it rests on, so it cannot be checked. Early warning signs (receivables and inventory swelling, operating cash flow fading, debt climbing, margins thinning) are easy to miss while revenue still grows. On the 18 labelled cases in the sample data, looking only at revenue and profit catches **8 of 12** high-risk company-years.

FinReport Intelligence is a deterministic rule engine with a local web UI. It recomputes every ratio from raw statements, detects combinations of risk signals against the industry median, and writes Vietnamese commentary in which **each number is guarded**: if a figure in the text does not match the computed value, the commentary is blocked. The analyst always makes the final call (accept/reject, with an audit log).

> The UI and commentary are in Vietnamese; code identifiers and this README are in English. All companies and figures are **synthetic**.

## Highlights

- **Calculate → Verify → Explain.** 23 ratios from one formula table; a second, independent implementation re-derives the 18 core ratios for every row; a number-guard parses each generated sentence and checks every figure against the computed value.
- **Cell-level evidence.** Every alert lists the exact `file:field@year` cells it relies on (677/677 resolve to real cells).
- **Interpretable risk model.** 17 atomic signals → scenario, severity (LOW…CRITICAL), health label, risk score and priority rank. All 34 thresholds live in a single table (`finreport/signals.py`) and can be changed live in the UI.
- **Honest evaluation.** Beats three simple baselines, plus a leave-one-out re-calibration study and a ±10 % threshold-noise study to check for overfitting (results and caveats [below](#results)).
- **Data-quality gates.** Accounting identities, key integrity, cash continuity and an *implausible-jump* check (a balanced statement that is suddenly ×3 or ÷3 is flagged). Missing cells are never imputed.
- **Assistant with guardrails.** An offline, rule-based Vietnamese Q&A assistant (typo- and accent-tolerant, keeps context across turns). An optional Gemini mode may only obtain numbers through engine function calls, and any figure that does not match the engine is rejected.
- **SQL and BI layer.** Ten business questions answered in SQL (CTEs, window functions, self-joins) over the statements and the engine output, plus a star-schema export and DAX measures for a Power BI report.
- **What-if and stress testing.** Working-capital what-if (DSO / inventory days → cash released, CFO, FCF), live threshold editing and input editing, with a diff against the baseline run.

## Screens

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
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

On Windows you can instead double-click `run_app.bat`, which creates the virtual environment on first run and opens the browser.
Deep links work, for example `http://localhost:8501/?page=alerts` (`home`, `overview`, `company`, `alerts`, `whatif`, `verify`, `kpi`).

Command-line pipeline (no UI):

```bash
python finreport/pipeline.py datapack outputs datapack/templates/alerts_template.csv
python finreport/qa.py datapack datapack/reference/qa_questions.csv outputs/qa_answers.csv datapack/reference/qa_answer_key.csv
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
    F --> X[Explain<br/>Vietnamese commentary]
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
| Q&A | Numerical Q&A parser, free-text assistant, optional LLM tool-calling with the same guard | `finreport/qa.py`, `ask.py`, `chatbot.py`, `llm.py` |
| Evaluation | KPIs, baselines, traceability | `finreport/kpi.py`, `tools/robustness_study.py` |
| UI | Streamlit shell, shared components, one module per screen | `app/streamlit_app.py`, `app/ui/`, `app/views/` |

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
| Evidence traceability | 677 / 677 cells | 100 % |
| Verify / number-guard / data integrity | 60 / 60 · 388 / 388 numbers · 708 / 708 checks | 100 % |
| Latency (full engine incl. Q&A) | ≈ 0.3 s for 60 company-years | < 10 s |

**Limitations, stated plainly.** The data and its labels come from this project's own generator, which injects the same scenario types the rules were built to detect, so these scores measure how well the engine recovers designed patterns, not real-world accuracy. Only 18 labelled cases exist, and the rule structure was designed with those scenario types in mind. The leave-one-out study tests the threshold calibration, not that design choice. The perfect in-sample score is therefore an upper bound, and an independent dataset is needed for an unbiased estimate. The industry median comes from 12 firms in one sub-industry, so thresholds must be re-calibrated for other sectors. The number-guard checks figures, not qualitative wording. Known misses in leave-one-out: C005/2025 (labelled CRITICAL) is rated LOW and C004/2024 (labelled HIGH) is rated MEDIUM; 3 of the 18 held-out cases get the wrong severity.

## Analytics: SQL and Power BI

`python analysis/run_analysis.py` loads the raw statements, the labels and the engine output into SQLite (`analysis/finreport.sqlite`), runs every query in [`analysis/sql/`](analysis/sql/) and writes [`analysis/README.md`](analysis/README.md) with each query, its result and the business insight. Examples: revenue grew 7.9 % in 2025 while net margin slipped to 8.1 %; five companies grew revenue while operating cash flow fell; the engine flagged 3 of 9 future high-risk companies 1–2 years before their label.

The same run exports a star schema (`dim_company`, `dim_severity`, `fact_company_year`, `fact_labels`; `dim_year` is a calculated table) to [`analysis/powerbi/data/`](analysis/powerbi/data/), with [DAX measures](analysis/powerbi/measures.dax) and a [page-by-page build guide](analysis/powerbi/README.md).

## Testing

```bash
pip install -r requirements-dev.txt
pytest                 # 42 unit tests + 7 integration suites (≈ 1.5 min)
pytest -m "not slow"   # skip the two full-UI suites
ruff check .
```

- `tests/unit/`: formulas against hand calculation, no-imputation rule, integrity and spike checks, pipeline invariants, guard acceptance and tampering, KPI and Q&A grading.
- `tests/suites/`: end-to-end scripts covering the Streamlit UI through `streamlit.testing` AppTest (7 screens × 2 years, accept/reject flow, assistant), 107 free-text questions (typos, missing accents, out-of-scope), the LLM assistant against a fake HTTP server, 180 what-if cases against an independent calculation, the verify screen, and WCAG contrast plus design-token checks.
- CI runs lint and the full test matrix (Ubuntu and Windows, Python 3.11 and 3.13) on every push.

## Project structure

```
finreport/        rule engine: metrics, signals, pipeline, guard, Q&A, assistant, KPIs
app/              Streamlit UI
  streamlit_app.py  shell: sidebar, data loading, navigation
  ui/               theme tokens and shared components
  views/            one module per screen
  assets/           CSS, JS, images
datapack/         synthetic sample data (12 companies, 2021–2025, VND million)
tests/            unit tests, integration suites, report generator
tools/            data generator, robustness study, live Gemini check
analysis/         SQL queries, analysis report, Power BI star schema and DAX measures
docs/             business analysis, deploy guide, user guide (Vietnamese), screenshots
```

## Optional: Gemini assistant

Disabled by default. Enable it in **Settings** in the sidebar and paste an API key, or set `GEMINI_API_KEY`. The key is stored outside the repository (`%LOCALAPPDATA%\FinReport\gemini.json`). The model has no direct access to numbers: it calls two engine functions, and every figure in its answer is checked against what the engine returned. If the check fails, the network is down or the quota runs out, the offline assistant answers instead.

## Data

`datapack/` is generated by `tools/generate_datapack.py` (fixed seed, so it is reproducible): 12 fictional building-materials companies, 2021–2025, `data_is_synthetic = TRUE`. It ships with a data dictionary, 18 labelled scenarios, 30 reference questions with an answer key, reference metrics and output templates. The labels describe the scenarios the generator injected (for example a receivables build-up or a debt-funded expansion), so they are ground truth by construction rather than expert judgement. The app also accepts any dataset with the same structure, either as a folder or as a `.zip` upload.

## Author

Designed and built by [yuonq](https://github.com/yuonq).

## License

Code: [MIT](LICENSE). Bundled fonts (Be Vietnam Pro, Bricolage Grotesque): SIL Open Font License 1.1.
