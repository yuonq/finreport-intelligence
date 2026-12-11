-- Example consumer table: profitable company-years, weakest interest coverage and cash conversion first.
select
    f.fiscal_year,
    row_number() over (
        partition by f.fiscal_year
        order by f.interest_coverage_x asc nulls last, f.cfo_to_net_income_x asc nulls last, f.company_id
    ) as watchlist_rank,
    f.company_id,
    d.company_name,
    d.industry,
    f.interest_coverage_x,
    f.cfo_to_net_income_x,
    f.risk_label_12m
from {{ ref('fct_company_year') }} f
join {{ ref('dim_company') }} d using (company_id)
where f.net_income_vnd_mn > 0
