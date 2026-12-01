-- Question: Which companies should an analyst review first in 2025?
-- Insight: Three companies are CRITICAL in 2025, each for a different reason (multi-factor stress, liquidity, debt expansion). Note that C009 ranks 6th despite a risk score of 0.68: the queue orders by severity first, and C009's signals point to recovery.
SELECT e.priority_rank,
       e.company_id,
       c.company_name,
       e.predicted_severity,
       e.predicted_primary_scenario,
       ROUND(e.risk_score, 2) AS risk_score,
       e.alert_tags
FROM engine_output e
JOIN company_info c USING (company_id)
WHERE e.fiscal_year = 2025
ORDER BY e.priority_rank;
