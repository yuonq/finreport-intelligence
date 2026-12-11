-- Every fiscal year in the annual statements (2016-2025) or the quarterly reports (up to 2026).
select fiscal_year from {{ ref('int_income_statement') }}
union
select fiscal_year from {{ ref('stg_quarterly') }}
order by fiscal_year
