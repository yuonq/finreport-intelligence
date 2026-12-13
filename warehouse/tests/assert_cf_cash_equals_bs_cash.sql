-- Ending cash in the cash flow statement = cash and cash equivalents on the balance sheet.
{% set query %}
select company_id, fiscal_year, source,
       ending_cash_vnd_mn - cash_and_cash_equivalents_vnd_mn as diff
from {{ ref('fct_company_year') }}
{% endset %}
{{ unexplained_gaps('cf_cash_equals_bs_cash', query) }}
