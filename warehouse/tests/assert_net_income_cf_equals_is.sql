-- Net income in the cash flow statement = net income in the income statement (tolerance 1 VND million).
select i.company_id, i.fiscal_year, i.source,
       c.net_income_vnd_mn - i.net_income_vnd_mn as diff
from {{ ref('int_income_statement') }} i
join {{ ref('int_cashflow') }} c using (company_id, fiscal_year)
where abs(c.net_income_vnd_mn - i.net_income_vnd_mn) > 1.0
