-- fct_company_year inner-joins three statements and left-joins the label. No statement or label row may be lost in
-- the joins, and no company-year may appear twice.
{% for m in ['int_income_statement', 'int_balance_sheet', 'int_cashflow', 'int_risk_labels'] %}
select '{{ m }}' as lost_from, company_id, fiscal_year
from {{ ref(m) }}
anti join {{ ref('fct_company_year') }} using (company_id, fiscal_year)
union all
{% endfor %}
select 'duplicated' as lost_from, company_id, fiscal_year
from {{ ref('fct_company_year') }}
group by company_id, fiscal_year
having count(*) > 1
