-- Balance sheet: total assets = total liabilities + total equity.
{% set query %}
select company_id, fiscal_year, source,
       total_assets_vnd_mn - (total_liabilities_vnd_mn + total_equity_vnd_mn) as diff
from {{ ref('fct_company_year') }}
{% endset %}
{{ unexplained_gaps('bs_balances', query) }}
