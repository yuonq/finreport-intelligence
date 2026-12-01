-- Question: Whose receivable and inventory days drifted up most between 2023 and 2025?
-- Insight: C012's cash conversion cycle lengthened by 54 days in two years, driven by both receivables (+29 days) and inventory (+34 days). C009 moved the other way (-39 days), consistent with its recovery label.
SELECT a.company_id,
       ROUND(a.dso_days, 0)                         AS dso_2023,
       ROUND(b.dso_days, 0)                         AS dso_2025,
       ROUND(b.dso_days - a.dso_days, 0)            AS dso_change_days,
       ROUND(a.inventory_days, 0)                   AS dio_2023,
       ROUND(b.inventory_days, 0)                   AS dio_2025,
       ROUND(b.inventory_days - a.inventory_days, 0) AS dio_change_days,
       ROUND((b.dso_days + b.inventory_days - b.dpo_days)
           - (a.dso_days + a.inventory_days - a.dpo_days), 0) AS ccc_change_days
FROM engine_output a
JOIN engine_output b ON b.company_id = a.company_id AND b.fiscal_year = 2025
WHERE a.fiscal_year = 2023
ORDER BY ccc_change_days DESC;
