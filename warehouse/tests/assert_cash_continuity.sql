{{ config(severity = 'error', warn_if = '>0', error_if = '>1') }}
-- Known source gaps: 1 rows on 2026-12-11 (warehouse/README.md, Known data-quality findings). More fails the build.
-- Cash flow: beginning cash + net change = ending cash (tolerance 1 VND million).
select company_id, fiscal_year, source,
       beginning_cash_vnd_mn + net_change_in_cash_vnd_mn - ending_cash_vnd_mn as diff
from {{ ref('fct_company_year') }}
where abs(beginning_cash_vnd_mn + net_change_in_cash_vnd_mn - ending_cash_vnd_mn) > 1.0
