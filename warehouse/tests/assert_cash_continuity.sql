-- Cash flow: beginning cash + net change = ending cash.
{% set query %}
select company_id, fiscal_year, source,
       beginning_cash_vnd_mn + net_change_in_cash_vnd_mn - ending_cash_vnd_mn as diff
from {{ ref('fct_company_year') }}
{% endset %}
{{ unexplained_gaps('cash_continuity', query) }}
