-- Question: How well do engine alerts (MEDIUM or above) match the 18 labelled scenarios?
-- Insight: On the 18 labelled cases the engine reproduces every alert (13 true positives, no false positives) and the exact severity. This is in-sample on synthetic labels, so it is an upper bound; the leave-one-out study in the main README gives F1 0.96.
WITH j AS (
    SELECT l.company_id, l.fiscal_year,
           l.severity           IN ('MEDIUM', 'HIGH', 'CRITICAL') AS label_alert,
           e.predicted_severity IN ('MEDIUM', 'HIGH', 'CRITICAL') AS engine_alert,
           l.severity = e.predicted_severity                       AS exact_level
    FROM scenario_labels l
    JOIN engine_output e USING (company_id, fiscal_year)
),
c AS (
    SELECT SUM(label_alert AND engine_alert)         AS tp,
           SUM(NOT label_alert AND engine_alert)     AS fp,
           SUM(label_alert AND NOT engine_alert)     AS fn,
           SUM(NOT label_alert AND NOT engine_alert) AS tn,
           SUM(exact_level)                          AS exact,
           COUNT(*)                                  AS n
    FROM j
)
SELECT tp, fp, fn, tn,
       ROUND(1.0 * tp / (tp + fp), 2)          AS precision,
       ROUND(1.0 * tp / (tp + fn), 2)          AS recall,
       exact || ' / ' || n                     AS exact_severity
FROM c;
