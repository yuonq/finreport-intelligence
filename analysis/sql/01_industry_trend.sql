-- Question: How did the industry grow, in revenue and profit, year by year?
-- Insight: Revenue grew faster every year (6.8% to 7.9%), but net income growth slowed to 4.3% in 2025 and the industry net margin slipped from 8.6% to 8.1%. Top-line growth is hiding cost pressure, which is exactly the pattern a revenue-only review misses.
WITH yearly AS (
    SELECT fiscal_year,
           SUM(revenue_vnd_mn)    AS revenue,
           SUM(net_income_vnd_mn) AS net_income
    FROM income_statement
    GROUP BY fiscal_year
)
SELECT fiscal_year,
       ROUND(revenue / 1000.0, 0)                                                   AS revenue_vnd_bn,
       ROUND(net_income / 1000.0, 0)                                                AS net_income_vnd_bn,
       ROUND(100.0 * net_income / revenue, 1)                                       AS net_margin_pct,
       ROUND(100.0 * (revenue - LAG(revenue) OVER w) / LAG(revenue) OVER w, 1)      AS revenue_yoy_pct,
       ROUND(100.0 * (net_income - LAG(net_income) OVER w) / LAG(net_income) OVER w, 1) AS net_income_yoy_pct
FROM yearly
WINDOW w AS (ORDER BY fiscal_year)
ORDER BY fiscal_year;
