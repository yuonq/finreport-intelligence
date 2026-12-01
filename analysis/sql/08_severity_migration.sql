-- Question: Which companies moved between alert levels from 2024 to 2025?
-- Insight: Four companies changed level between 2024 and 2025. C007 jumped from LOW to CRITICAL in one year, while C003, C004 and C008 recovered from HIGH to LOW.
WITH lvl AS (
    SELECT company_id, fiscal_year, predicted_severity,
           CASE predicted_severity WHEN 'LOW' THEN 0 WHEN 'MEDIUM' THEN 1 WHEN 'HIGH' THEN 2 ELSE 3 END AS lvl
    FROM engine_output
)
SELECT a.company_id,
       a.predicted_severity AS severity_2024,
       b.predicted_severity AS severity_2025,
       CASE WHEN b.lvl > a.lvl THEN 'Worse' WHEN b.lvl < a.lvl THEN 'Better' ELSE 'Same' END AS direction
FROM lvl a
JOIN lvl b ON b.company_id = a.company_id AND b.fiscal_year = 2025
WHERE a.fiscal_year = 2024
  AND a.lvl <> b.lvl
ORDER BY b.lvl - a.lvl DESC, a.company_id;
