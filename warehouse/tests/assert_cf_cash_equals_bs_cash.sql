{{ config(severity = 'error', warn_if = '>0', error_if = '>75') }}
-- Known source gaps: 75 rows on 2026-12-11 (warehouse/README.md, Known data-quality findings). More fails the build.
-- Ending cash in the cash flow statement = cash and cash equivalents on the balance sheet (tolerance 1 VND million).
select company_id, fiscal_year, source,
       ending_cash_vnd_mn - cash_and_cash_equivalents_vnd_mn as diff
from {{ ref('fct_company_year') }}
where abs(ending_cash_vnd_mn - cash_and_cash_equivalents_vnd_mn) > 1.0
