-- Question: How many companies sit at each alert level, year by year?
-- Insight: Alerts peaked in 2024 (7 of 12 companies at HIGH or CRITICAL). 2025 has fewer alerts but more CRITICAL cases (3), so risk is concentrating in fewer names.
SELECT fiscal_year,
       SUM(predicted_severity = 'LOW')      AS low,
       SUM(predicted_severity = 'MEDIUM')   AS medium,
       SUM(predicted_severity = 'HIGH')     AS high,
       SUM(predicted_severity = 'CRITICAL') AS critical,
       ROUND(AVG(risk_score), 2)            AS avg_risk_score
FROM engine_output
GROUP BY fiscal_year
ORDER BY fiscal_year;
