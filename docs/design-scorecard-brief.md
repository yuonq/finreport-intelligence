# Design brief: from rule engine to a calibrated early-warning scorecard

*Research brief (quick literature scan, 2026-12-04). It sets the design of round 3. Sources are listed at the end;
claims that could not be verified in the scan are marked **[unverified]** and are not relied on.*

## 1. Why round 2 cannot be fixed by tuning

- **The outcome is close to the baseline.** Exchange warning and control are triggered mostly by audited losses,
  accumulated losses, audit opinions and late filing. A model scored on that label against "net loss this year" is
  scored against a near-copy of the label. Beating it is the wrong goal.
- **The engine's thresholds are hand-set.** International evidence is that a generic distress score transfers only
  moderately (Altman Z″ classifies about 75 % correctly across 34 countries) and improves to above 90 % only when it is
  re-estimated per country with additional variables (Altman et al., 2017). The engine was never estimated at all.
- **The engine reads only annual accounts,** which arrive months after year-end. The literature's strongest gains
  come from information the engine ignores: market prices (Campbell et al., 2008; Bharath & Shumway, 2008) and, with
  mixed evidence, audit and disclosure events.

## 2. Re-frame the question

**Primary question:** among company-years that are *profitable and not under any exchange status* at the prediction
date, which will enter warning, control, restricted trading or delisting for the first time within 12 (and 24)
months? This is where the net-loss rule is silent by construction, and where an early-warning tool earns its place.

**Secondary label, independent of exchange rules:** a profitable company-year followed by a net loss next year.

**Success criteria** (to be pre-registered before fitting):

- discrimination on the primary population: AUC with a company-level bootstrap interval, lower bound > 0.5;
- usefulness to a reviewer with limited time: precision at k = 10, 20, 30 company-years per year;
- calibration: Brier score and a reliability plot (the output is a probability, so it must mean what it says);
- incremental value on the full population: the model *with* net loss versus net loss alone (ΔAUC and a
  likelihood-ratio test). NRI (Pencina et al., 2008) is reported only as a secondary figure because it depends on
  the chosen risk categories.

## 3. Model

- **Form:** discrete-time hazard model, i.e. a logit on the company-year panel, the design of Shumway (2001) as used
  and extended by Campbell et al. (2008). It handles firms entering and leaving the sample, uses every year of every
  firm, and produces a probability per company-year.
- **Few events, so few parameters.** About 60–100 positive company-years are expected in the training years. Use
  L1-penalised logit (LASSO); Tian et al. (2015) find LASSO-selected predictors forecast better out of sample than the
  Campbell et al. set. Cap the final model at about 10–15 variables, choose the penalty by company-grouped
  cross-validation *inside* the training years only.
- **Explainability kept:** publish the model as a scorecard (points per binned variable, monotone bins), so every
  alert still decomposes into named contributions. The engine's calculation, verification and cell-level tracing
  stay unchanged; the scorecard replaces only the threshold-and-severity layer.
- **Calibration:** fit on the training years, calibrate (Platt or isotonic) on the last training year, then freeze.
- Gradient boosting is a sensitivity check only. One Vietnamese study reports AUC 0.94 for XGBoost against 0.63 for
  logit (Cogent Business & Management, 2026); a gap that large usually signals a design difference (sampling, leakage,
  random rather than time split), and it is not taken at face value here.

## 4. Candidate predictors (pre-specified groups)

| Group | Variables | Evidence |
|---|---|---|
| Accounting, Z″ type | working capital / TA, retained earnings / TA, EBIT / TA, book equity / total liabilities | In Vietnam (500 firms, 2012–2021), WC/TA and EBIT/TA predict distress (PLOS ONE, 2023) |
| Accounting, engine | margins, ICR, D/A, CFO / debt, trend signals the engine already computes | round 1–2 of this project (AUC 0.72 for the engine's score) |
| Market | 12-month excess return, return volatility, log market cap, price, market-to-book, naive distance to default | market variables add the most in US hazard models (Campbell et al., 2008); a naive DD performs as well as the full Merton model (Bharath & Shumway, 2008); a Vietnamese model combining accounting, market and macro factors over 2003–2016 (Pham et al.) |
| Disclosure and governance, from exchange notices | qualified / adverse / disclaimed audit opinion, late filing or filing extension, explanations of audited-vs-unaudited profit gaps, auditor change, CFO / chief accountant resignation, tax penalties, share pledges | mixed: auditor changes add power beyond opinions and ratios in one study, going-concern opinions are not incremental in another (see sources). Late filing as a predictor: **[unverified]** in this scan. Treated as hypotheses to test, not assumptions |

Timing rule for every variable: only information dated *before* the prediction date (prices at that date; notices
up to that date).

## 5. Baselines on the same rows

Net loss; net loss or negative CFO; Altman Z″ with its published coefficients; the round-2 engine (TH_VN) risk score.
Ohlson's O-score, Zmijewski's model and Piotroski's F-score are natural additions **[citations unverified in this scan]**.

## 6. Data plan and pitfalls

- Train on fiscal 2018–2021 (built for the pre-registered test, `datapack_history/`), calibrate on 2021, test once on
  fiscal 2023–2025. Caveat stated up front: 2023–2025 outcomes were seen while building rounds 1–2, so this test is
  only partly clean. The clean test is fiscal 2026, whose outcomes arrive in 2027.
- **Survivorship:** the 279 companies are those still covered in 2026. Earlier delistings are missing.
- **Label noise:** explanation letters and moves between statuses; report results with and without them.
- **Status at prediction date:** derived from the same notices, needed to define the primary population.
- Vietnamese evidence on delisting-based outcomes (2009–2017, 1–3 years ahead) supports using exchange actions as
  the outcome (Strathprints study).

## 7. Order of work

1. Finish the pre-registered test of the current engine (`docs/preregistration-history.md`).
2. Pre-register round 3 (this brief, made concrete: population, label, variables, penalty grid, metrics).
3. Extract notice features and fetch prices; build features with the timing rule.
4. Fit on 2018–2021, freeze, test on 2023–2025; report against every baseline.
5. Replace the severity layer in the app with probability + ranked list + scorecard points.

## Sources

- Altman, E. I., Iwanicz-Drozdowska, M., Laitinen, E. K., & Suvas, A. (2017). Financial distress prediction in an
  international context: A review and empirical analysis of Altman's Z-score model. *Journal of International
  Financial Management & Accounting, 28*(2), 131–171. https://www.econbiz.de/Record/financial-distress-prediction-in-an-international-context-a-review-and-empricial-analysis-of-altman-s-z-score-model/10011779596
- Bharath, S. T., & Shumway, T. (2008). Forecasting default with the Merton distance to default model. *Review of
  Financial Studies, 21*(3), 1339–1369. https://ideas.repec.org/a/oup/rfinst/v21y2008i3p1339-1369.html
- Campbell, J. Y., Hilscher, J., & Szilagyi, J. (2008). In search of distress risk. *Journal of Finance, 63*(6),
  2899–2939. https://econpapers.repec.org/RePEc:bla:jfinan:v:63:y:2008:i:6:p:2899-2939 (builds on Shumway, 2001)
- Pencina, M. J., D'Agostino, R. B., & Vasan, R. S. (2008). Evaluating the added predictive ability of a new marker.
  *Statistics in Medicine, 27*(2), 157–172. https://scholars.duke.edu/publication/952773
- Tian, S., Yu, Y., & Guo, H. (2015). Variable selection and corporate bankruptcy forecasts. *Journal of Banking &
  Finance, 52*, 89–100. https://ideas.repec.org/a/eee/jbfina/v52y2015icp89-100.html
- Examining financial distress of the Vietnamese listed firms using accounting-based models (2023). *PLOS ONE*.
  https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0284451
- Pham Vo Ninh Binh et al. Financial distress and bankruptcy prediction: An appropriate model for listed firms in
  Vietnam. https://www.sciencedirect.com/science/article/abs/pii/S0939362518304096
- Feature selection methods and sampling techniques to financial distress prediction for Vietnamese listed companies.
  https://strathprints.strath.ac.uk/86738/
- Explainable machine learning for corporate financial distress prediction in Vietnam (2026). *Cogent Business &
  Management*. https://www.tandfonline.com/doi/full/10.1080/23311975.2026.2670659
- Auditor opinions and auditor changes as failure predictors: https://core.ac.uk/download/268103752.pdf ;
  going-concern opinion not incremental (Egyptian listed firms): https://aljalexu.journals.ekb.eg/article_186522_37a6a155873a2ee13e3fa12faa70ad44.pdf

*AI-assisted: literature scan and drafting by Claude; figures quoted from abstracts and indexed summaries, not full
texts. Verify against the originals before citing in a publication.*
