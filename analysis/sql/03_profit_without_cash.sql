-- Question: Which companies grew revenue in 2025 while operating cash flow fell (profit not backed by cash)?
-- Insight: Five companies grew revenue while operating cash flow fell. C007 swung from +141 bn to -47 bn VND of CFO on only 2% growth, and C002 grew revenue 22% while cash conversion dropped to 0.25x of profit. Both are top-4 in the 2025 review queue (query 6).
WITH cy AS (
    SELECT i.company_id, i.fiscal_year, i.revenue_vnd_mn, i.net_income_vnd_mn,
           cf.net_cash_from_operating_activities_vnd_mn AS cfo
    FROM income_statement i
    JOIN cashflow cf USING (company_id, fiscal_year)
),
yoy AS (
    SELECT company_id, fiscal_year, revenue_vnd_mn, net_income_vnd_mn, cfo,
           LAG(revenue_vnd_mn) OVER (PARTITION BY company_id ORDER BY fiscal_year) AS revenue_prev,
           LAG(cfo)            OVER (PARTITION BY company_id ORDER BY fiscal_year) AS cfo_prev
    FROM cy
)
SELECT company_id,
       ROUND(100.0 * (revenue_vnd_mn - revenue_prev) / revenue_prev, 1) AS revenue_yoy_pct,
       cfo_prev                                                         AS cfo_2024_vnd_mn,
       cfo                                                              AS cfo_2025_vnd_mn,
       net_income_vnd_mn                                                AS net_income_2025_vnd_mn,
       CASE WHEN net_income_vnd_mn > 0 THEN ROUND(1.0 * cfo / net_income_vnd_mn, 2) END AS cfo_to_net_income_x  -- N/M when loss-making
FROM yoy
WHERE fiscal_year = 2025
  AND revenue_vnd_mn > revenue_prev
  AND cfo < cfo_prev
ORDER BY cfo - cfo_prev;
