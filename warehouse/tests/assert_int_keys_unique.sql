-- Each company-year appears once per statement after the three sources are unioned
-- (the sources share no company-year; a duplicate means a source overlaps another).
{% for m in ['int_income_statement', 'int_balance_sheet', 'int_cashflow', 'int_financial_notes', 'int_risk_labels'] %}
select '{{ m }}' as model, company_id, fiscal_year, count(*) as n
from {{ ref(m) }}
group by company_id, fiscal_year
having count(*) > 1
{% if not loop.last %}union all{% endif %}
{% endfor %}
