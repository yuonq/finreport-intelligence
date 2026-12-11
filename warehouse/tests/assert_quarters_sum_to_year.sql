{{ config(severity = 'warn') }}
-- Four quarters of revenue vs the audited annual figure, off by more than 1 %. Quarterly reports are unaudited, so
-- some gaps are expected (tools/build_quarterly.py: about 95 % agree within 1 %); reported, never corrected.
with q as (
    select company_id, fiscal_year, sum(revenue_vnd_mn) as revenue_q, count(*) as n_quarters
    from {{ ref('fct_quarterly') }}
    group by company_id, fiscal_year
    having count(*) = 4
)
select q.company_id, q.fiscal_year, q.revenue_q, y.revenue_vnd_mn as revenue_year
from q
join {{ ref('fct_company_year') }} y using (company_id, fiscal_year)
where y.source = 'real'
  and abs(q.revenue_q - y.revenue_vnd_mn) > 0.01 * abs(y.revenue_vnd_mn)
