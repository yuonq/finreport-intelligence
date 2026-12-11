select
    * replace (
        cast(company_id as varchar) as company_id,
        cast(fiscal_year as integer) as fiscal_year,
        cast(quarter as integer) as quarter
    )
from {{ source('bronze', 'quarterly') }}
