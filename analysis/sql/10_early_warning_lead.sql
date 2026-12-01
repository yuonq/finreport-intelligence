-- Question: Does the engine raise an alert before a company is labelled HIGH or CRITICAL?
-- Insight: For 3 of the 9 companies that are ever labelled HIGH or CRITICAL, the engine alerted 1 to 2 years earlier (C002 in 2023, two years before its 2025 label). For the other 6 the alert comes in the same year, never later.
WITH first_alert AS (
    SELECT company_id, MIN(fiscal_year) AS first_engine_alert
    FROM engine_output
    WHERE predicted_severity IN ('MEDIUM', 'HIGH', 'CRITICAL')
    GROUP BY company_id
),
first_label AS (
    SELECT company_id, MIN(fiscal_year) AS first_high_label
    FROM scenario_labels
    WHERE severity IN ('HIGH', 'CRITICAL')
    GROUP BY company_id
)
SELECT l.company_id,
       a.first_engine_alert,
       l.first_high_label,
       l.first_high_label - a.first_engine_alert AS lead_years
FROM first_label l
LEFT JOIN first_alert a USING (company_id)
ORDER BY lead_years DESC, l.company_id;
