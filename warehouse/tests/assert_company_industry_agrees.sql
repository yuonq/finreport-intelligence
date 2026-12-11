-- The 279 companies are described twice (datapack_real and datapack_history); their industry should agree.
select r.company_id, r.industry as industry_real, h.industry as industry_history
from {{ ref('stg_company_info') }} r
join {{ ref('stg_company_info') }} h on h.company_id = r.company_id and h.source = 'history'
where r.source = 'real' and r.industry is distinct from h.industry
