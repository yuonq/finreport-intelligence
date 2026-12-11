select distinct fiscal_year
from {{ ref('int_income_statement') }}
order by fiscal_year
