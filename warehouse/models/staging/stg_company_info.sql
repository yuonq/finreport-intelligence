select
    * replace (cast(company_id as varchar) as company_id)
from {{ source('bronze', 'company_info') }}
