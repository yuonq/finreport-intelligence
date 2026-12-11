{{ config(severity = 'error', warn_if = '>0', error_if = '>9') }}
-- Known source gaps: 9 rows on 2026-12-11 (warehouse/README.md, Known data-quality findings). More fails the build.
-- Balance sheet: total assets = total liabilities + total equity (tolerance 1 VND million, as metrics.validate).
select company_id, fiscal_year, source,
       total_assets_vnd_mn - (total_liabilities_vnd_mn + total_equity_vnd_mn) as diff
from {{ ref('fct_company_year') }}
where abs(total_assets_vnd_mn - (total_liabilities_vnd_mn + total_equity_vnd_mn)) > 1.0
