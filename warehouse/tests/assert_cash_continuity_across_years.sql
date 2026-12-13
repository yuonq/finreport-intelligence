-- Cash flow across years: beginning cash of year t = ending cash of year t-1, consecutive years only.
-- Runs over the union, so it also checks the seam where a company's 2016-2021 statements (VNDirect) meet its
-- 2022-2025 statements (Vietstock/KBS).
{% set query %}
select company_id, fiscal_year, source, beginning_cash_vnd_mn - prev_ending_cash as diff
from (
    select
        company_id, fiscal_year, source, beginning_cash_vnd_mn,
        lag(ending_cash_vnd_mn) over (partition by company_id order by fiscal_year) as prev_ending_cash,
        lag(fiscal_year) over (partition by company_id order by fiscal_year) as prev_year
    from {{ ref('int_cashflow') }}
)
where prev_year = fiscal_year - 1
{% endset %}
{{ unexplained_gaps('cash_continuity_across_years', query) }}
