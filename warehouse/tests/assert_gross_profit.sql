-- Income statement: revenue - COGS = gross profit (tolerance 1 VND million).
select company_id, fiscal_year, source,
       revenue_vnd_mn - cost_of_goods_sold_vnd_mn - gross_profit_vnd_mn as diff
from {{ ref('fct_company_year') }}
where abs(revenue_vnd_mn - cost_of_goods_sold_vnd_mn - gross_profit_vnd_mn) > 1.0
