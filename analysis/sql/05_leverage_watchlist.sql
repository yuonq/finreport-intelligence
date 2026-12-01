-- Question: Which companies combine high debt with weak interest coverage in 2025?
-- Insight: Two companies combine debt above 30% of assets with interest coverage below 1.5x: C012 (0.56x, with 48% of debt due within 12 months) and C005 (1.10x). Both pay over 10% on borrowing (so does C007), against about 7.5% for most of the industry.
SELECT e.company_id,
       c.company_name,
       ROUND(e.debt_to_assets_pct, 1)  AS debt_to_assets_pct,
       ROUND(e.interest_coverage_x, 2) AS interest_coverage_x,
       n.debt_maturing_within_12m_pct,
       n.average_borrowing_rate_pct,
       CASE
           WHEN e.interest_coverage_x < 1.5 AND e.debt_to_assets_pct > 30 THEN 'Watch: high debt, thin coverage'
           WHEN e.interest_coverage_x < 1.5                              THEN 'Watch: thin coverage'
           WHEN e.debt_to_assets_pct > 30                                THEN 'Monitor: high debt'
           ELSE 'OK'
       END AS flag
FROM engine_output e
JOIN company_info c     USING (company_id)
JOIN financial_notes n  USING (company_id, fiscal_year)
WHERE e.fiscal_year = 2025
ORDER BY e.interest_coverage_x;
