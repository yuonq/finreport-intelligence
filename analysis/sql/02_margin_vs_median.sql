-- Question: Which companies had the strongest and weakest gross margin in 2025, against the industry median?
-- Insight: The spread between the best and worst gross margin is 15.6 points. C012 sits 8.8 points below the median; together with C005 and C009 it forms the low-margin tail that queries 5 and 6 also flag.
WITH m AS (
    SELECT company_id, gross_margin_pct
    FROM engine_output
    WHERE fiscal_year = 2025
),
ranked AS (
    SELECT gross_margin_pct,
           ROW_NUMBER() OVER (ORDER BY gross_margin_pct) AS rn,
           COUNT(*) OVER ()                              AS n
    FROM m
),
median AS (
    SELECT AVG(gross_margin_pct) AS med
    FROM ranked
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
)
SELECT c.company_id,
       c.company_name,
       ROUND(m.gross_margin_pct, 1)                 AS gross_margin_pct,
       ROUND(median.med, 1)                         AS industry_median_pct,
       ROUND(m.gross_margin_pct - median.med, 1)    AS gap_pp,
       RANK() OVER (ORDER BY m.gross_margin_pct DESC) AS margin_rank
FROM m
JOIN company_info c USING (company_id)
CROSS JOIN median
ORDER BY margin_rank;
