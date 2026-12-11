{{ config(severity = 'error', warn_if = '>0', error_if = '>3') }}
-- Known source gaps: 3 rows on 2026-12-11 (warehouse/README.md, Known data-quality findings). More fails the build.
-- Cash flow: CFO + CFI + CFF (+ effect of exchange-rate changes, when reported) = net change in cash.
select company_id, fiscal_year, source,
       net_cash_from_operating_activities_vnd_mn + net_cash_from_investing_activities_vnd_mn
       + net_cash_from_financing_activities_vnd_mn + coalesce(fx_effect_on_cash_vnd_mn, 0)
       - net_change_in_cash_vnd_mn as diff
from {{ ref('fct_company_year') }}
where abs(net_cash_from_operating_activities_vnd_mn + net_cash_from_investing_activities_vnd_mn
          + net_cash_from_financing_activities_vnd_mn + coalesce(fx_effect_on_cash_vnd_mn, 0)
          - net_change_in_cash_vnd_mn) > 1.0
