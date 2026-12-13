-- Income statement: revenue - COGS = gross profit.
{% set query %}
select company_id, fiscal_year, source,
       revenue_vnd_mn - cost_of_goods_sold_vnd_mn - gross_profit_vnd_mn as diff
from {{ ref('fct_company_year') }}
{% endset %}
{{ unexplained_gaps('gross_profit', query) }}
