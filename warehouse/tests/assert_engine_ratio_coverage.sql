-- Every datapack_real company-year is compared with the engine: the join must cover all 1,116 rows.
select count(*) as matched
from {{ ref('fct_company_year') }} f
join {{ ref('stg_engine_ratios') }} e using (company_id, fiscal_year)
where f.source = 'real'
having count(*) <> 1116
