# My early-warning engine scored 100 % on test data. On real companies, a one-line rule beat it.

*About 1,500 words. Code, data and every number below: [finreport-intelligence](https://github.com/yuonq/finreport-intelligence),
full analysis in [docs/case-study.md](case-study.md).*

I built FinReport Intelligence to read a company's financial statements and warn when its financial health is
slipping: receivables swelling faster than sales, operating cash flow fading, debt climbing, margins thinning. It is a
transparent rule engine, not a black box. Every ratio is computed twice by two independent implementations, every
alert points to the exact cells it relies on, and every sentence of commentary is checked number by number before it
is shown.

On my test data it was perfect: 18 out of 18 labelled cases right, every high-risk case caught, and an F1 of 0.98 on
50 freshly generated datasets it had never seen. Then I ran it on real companies, and a rule that fits in one line of
code beat it.

This is what happened, why, and what I changed.

## The trap I had built for myself

The test data was synthetic. I wrote a generator that produces balanced statements for 12 fictional companies and
injects scenarios into them: a receivables build-up here, a debt-funded expansion there. The labels said which
scenario I had injected.

I knew this was a weakness and wrote it in the README: the scores measure how well the engine recovers the patterns
it was designed to find. I also did the usual hygiene: baselines, a leave-one-out re-calibration, random noise on
every threshold, and fresh datasets with randomised company profiles. All of it passed.

None of it could tell me whether the engine works on real companies, because every test reused the same twelve
kinds of trouble that my rules were written for. Real companies get into trouble in their own ways.

## The real test

I used published statements of 279 non-financial companies listed on HOSE, HNX and UPCoM, fiscal years 2022 to
2025. The question needed an outcome that someone other than me had decided. I used the exchanges' own actions: a
company-year counts as positive if, within 12 months after its annual statements were published, the exchange put
the stock on warning, under control, restricted its trading or delisted it. Every notice links to the exchange
announcement. 76 of 834 company-years were positive, 9.1 % (78 of 837 after the zero-revenue correction described in the case study; no conclusion changes).

The rules were fixed before the test:

- **No look-ahead.** The engine sees only statements up to the year it rates, and every outcome is announced after
  those statements are out. A unit test checks this.
- **Thresholds frozen.** Nothing tuned on these labels.
- **Baselines on the same rows,** the simplest I could think of: "net loss this year", "negative operating cash
  flow", and either of the two.
- **Uncertainty by company:** a bootstrap that resamples whole companies, so that one company's four years do not
  count as four independent pieces of evidence.

Getting the data into shape took longer than the analysis. Vietnamese statements follow VAS line items, so I wrote
a loader that maps them onto the engine's schema and documents every choice. One example: VAS "operating profit" is
after interest, so using it for interest coverage would count interest twice. I rebuilt operating profit as gross
profit minus selling and admin expenses. The loader edits no figure, and every accounting identity the engine checks
holds on all 1,116 company-years. The real data also found a bug the synthetic data never could: the
verification step divided by zero for a company with no borrowings.

## The result

| Predictor | Company-years flagged | Precision | Recall |
|---|---|---|---|
| Engine, severity HIGH or worse | 68 % | 0.09 | 0.68 |
| Engine, CRITICAL | 34 % | 0.15 | 0.54 |
| **"Net loss this year"** | 8 % | **0.54** | 0.47 |

The engine flagged two thirds of the market as high risk, and those flags were right about as often as a coin
weighted to the base rate. The net-loss rule flagged 8 % and was right more than half the time. The engine's risk
score did rank companies better than chance (AUC 0.72), but the alert levels, the part a user actually acts on, did
not.

One number stood out. Company-years the engine rated HIGH turned out positive 3.9 % of the time. Those it rated LOW:
9.4 %. On real data, the middle of my severity ladder pointed the wrong way.

## Why it failed

**My thresholds assumed healthy peers.** The synthetic companies were healthy unless I made them sick. Real
Vietnamese companies are more leveraged and more short-term funded than my generator ever produced. The median
interest coverage is 3.5×, so my "interest burden" signal (coverage below 4) fired on 45 % of all company-years.
Short-term debt is 74 % of borrowings at the median, so my liquidity rule was almost always on. Once almost everyone
has a risk signal, a signal means nothing.

**My scenario layer could switch a severe case off.** If margins improved, the engine called it a recovery and set
severity to LOW. Several companies already under exchange control, with high risk scores, were rated LOW because
their margins had recovered from a terrible year. Vietnam Airlines in 2023–2025 was one of them.

**I modelled trends; the exchange acts on levels.** The exchange warns or restricts a stock mainly because of
audited losses, negative retained earnings, a qualified audit opinion or late filing. Those are *levels*, and my
engine was built to read *changes*. It also explains why the net-loss rule is so strong: it is close to the
exchange's own trigger.

**The label is noisy.** Some "positive" notices were a stock moving out of control into the milder warning status,
which is an improvement. Others were a company's own explanation letter for an existing status. I kept them as
published, but they cap what any model can score.

## Round two: fix what the diagnosis says, and keep the test honest

I made three changes, in a separate threshold profile so that every synthetic-data result stays exactly as before:

1. **Level rules:** net loss, losses two years in a row, negative equity and accumulated losses rate a company-year
   CRITICAL, and the alert text says which rule fired.
2. **No override:** a "positive" scenario can no longer push a level-rule case down to LOW.
3. **Re-fitted thresholds:** interest coverage, the debt-maturity cut-off, leverage and the risk-score cut-off for
   HIGH, searched over a grid of 360 profiles.

The re-fit could easily have turned into fitting the test, so I wrote the protocol down first: fit only on earlier
years and test on later ones (2023 → 2024, then 2023–2024 → 2025). The objective is F1 of "HIGH or worse" on the
training years, and the first result is the one I report. Both fits chose the same profile.

On 2024, a year the fit never saw (corrected run, 31 positives):

| Predictor | Precision | Recall | F1 |
|---|---|---|---|
| Round 1, CRITICAL | 0.18 | 0.52 | 0.27 |
| Round 2, CRITICAL | 0.24 | 0.77 | 0.36 |
| **Net loss** | **0.57** | 0.39 | **0.46** |

Recall went up a lot: three quarters of the companies the exchange later acted on were rated CRITICAL, against half
before. The LOW tier stopped hiding companies already in trouble (3.5 % positive, down from 9.4 %). 2025 moved the
same way, though only 12 outcomes are known so far because its 12-month window is still open.

**But round two still loses to the one-line rule on precision, and on F1.** The engine still rates about a third of
the market CRITICAL, partly because a single year of negative operating cash flow is enough to get there.

Two more findings mattered more than the headline:

- **The level rules did all the work.** Adding them alone gave the same CRITICAL numbers. The 360-profile threshold
  search barely moved anything: the top of the grid was flat. Re-tuning numbers was never going to fix a design that
  watches the wrong things.
- **The engine does add something the net-loss rule cannot.** Among profitable company-years, where the net-loss
  rule by definition flags nothing, the risk score ranked the ones the exchange later acted on with an AUC of 0.74 in
  2024. That is the honest use of this engine today: a ranked list of profitable companies to review first, not a
  verdict.

I stopped there. I had now seen the test years, so any further change would be tuned to them. The next clean test
needs data the design has not seen: the rest of the 2025 window, which closes in 2027, or the fiscal 2026
statements.

## Round three: older years, written down first

The clean test I needed turned out to be in the past. Statements for the same companies exist back to 2016, and the
exchanges' notice archives go back further. Before building anything I committed a plan: which years, which engine
(frozen by file hash), which outcome rules, which three numbers decide the result.

Two things took most of the work. The old statements came from a different public source, so I accepted them only
after they agreed with the current source on 2022–2025 (96–98 % of company-years within 1 % on revenue, net income,
assets and operating cash flow). And the outcome labels had to be rebuilt from notice titles; I checked my rules
against the published labels on recent years only (Cohen's κ 0.81) before computing a single old label.

On fiscal 2018–2021, 1,107 company-years the design had never seen:

- the risk score ranked companies as well as before (AUC 0.76);
- **among profitable companies it was better than chance, with margin: AUC 0.68, interval 0.58–0.76.** This was the
  hypothesis I had registered, and it held;
- the alert levels still lost to "net loss this year" (F1 0.27 against 0.52).

Then I tried to replace the levels with something better: a calibrated scorecard (penalised logistic regression on
accounting ratios, market prices and notice flags such as a modified audit opinion), also registered in advance. It
failed. With 33 events in the training years, the registered penalty rule kept no variable at all, so the scorecard
was a constant. A looser rule did better on the test years, but that rule was not the one I had written down, so it
goes in the report as a hypothesis, not a result. Altman's Z-score, the textbook distress score, was at chance in
this population.

What the failure says is useful: the binding constraint is the number of events, not the cleverness of the model.

## What I would tell myself before starting

- **A perfect score on data you generated is a test of your generator.** It is still worth having, because it
  catches bugs. It says nothing about the world.
- **Choose the outcome before you build the model, and let someone else define it.** The exchange's notices were
  imperfect, but they were not mine, and that made the result believable, including when it was bad.
- **Always run the dumbest baseline you can think of.** "Net loss this year" took one line of code and told me more
  about my engine than all my synthetic tests together.
- **Write the protocol before you look.** Fit years, test years, objective, and the rule that the first result is
  the reported one. It is what makes a disappointing result usable instead of embarrassing.
- **A pre-registered failure is still a result.** The scorecard that kept no variable told me the data was too thin, which a tuned model would have hidden.
- **When the diagnosis says the design is wrong, re-tuning numbers will not help.** The gain came from changing
  what the engine looks at (levels, not just trends), not from moving thresholds.

The engine is still a good piece of infrastructure: computations verified twice, alerts traceable to cells,
commentary that cannot invent a number. As a predictor of trouble at real companies it is not there yet, and the
repository now says so on its front page. I would rather show that than a perfect score on data I made up.

*Company names are used only to make the results checkable. Engine ratings are automated outputs, not an assessment of any company, and nothing here is investment advice.*
