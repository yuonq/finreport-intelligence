-- Net income in the cash flow statement = net income in the income statement.
{% set query %}
select i.company_id, i.fiscal_year, i.source,
       c.net_income_vnd_mn - i.net_income_vnd_mn as diff
from {{ ref('int_income_statement') }} i
join {{ ref('int_cashflow') }} c using (company_id, fiscal_year)
{% endset %}
{{ unexplained_gaps('net_income_cf_equals_is', query) }}
