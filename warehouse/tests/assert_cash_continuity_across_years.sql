{{ config(severity = 'error', warn_if = '>0', error_if = '>252') }}
-- Known source gaps: 252 rows on 2026-12-11 (warehouse/README.md, Known data-quality findings). More fails the build.
-- Cash flow across years: beginning cash of year t = ending cash of year t-1, consecutive years only
-- (tolerance 1 VND million, as metrics.validate). Runs over the union, so it also checks the seam where a company's
-- 2016-2021 statements (VNDirect) meet its 2022-2025 statements (Vietstock/KBS).
with cf as (
    select
        company_id, fiscal_year, source, beginning_cash_vnd_mn,
        lag(ending_cash_vnd_mn) over (partition by company_id order by fiscal_year) as prev_ending_cash,
        lag(fiscal_year) over (partition by company_id order by fiscal_year) as prev_year,
        lag(source) over (partition by company_id order by fiscal_year) as prev_source
    from {{ ref('int_cashflow') }}
)
select company_id, fiscal_year, source, prev_source,
       beginning_cash_vnd_mn - prev_ending_cash as diff
from cf
where prev_year = fiscal_year - 1
  and abs(beginning_cash_vnd_mn - prev_ending_cash) > 1.0
