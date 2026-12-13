-- Cash flow: CFO + CFI + CFF (+ effect of exchange-rate changes, when reported) = net change in cash.
{% set query %}
select company_id, fiscal_year, source,
       net_cash_from_operating_activities_vnd_mn + net_cash_from_investing_activities_vnd_mn
       + net_cash_from_financing_activities_vnd_mn + coalesce(fx_effect_on_cash_vnd_mn, 0)
       - net_change_in_cash_vnd_mn as diff
from {{ ref('fct_company_year') }}
{% endset %}
{{ unexplained_gaps('cash_flow_sums', query) }}
