-- One row per company. datapack_real and datapack_history describe the same 279 companies: datapack_real wins.
with ranked as (
    select
        *,
        row_number() over (
            partition by company_id
            order by case source when 'real' then 1 when 'history' then 2 else 3 end
        ) as pick
    from {{ ref('stg_company_info') }}
),
years as (
    select company_id, min(fiscal_year) as first_fiscal_year, max(fiscal_year) as last_fiscal_year
    from {{ ref('int_income_statement') }}
    group by company_id
)
select
    r.company_id,
    r.company_name,
    r.industry,
    r.subindustry,
    case when r.source = 'universe' then 'vndirect' else 'vietstock_kbs' end as data_origin,
    y.first_fiscal_year,
    y.last_fiscal_year
from ranked r
left join years y using (company_id)
where r.pick = 1
