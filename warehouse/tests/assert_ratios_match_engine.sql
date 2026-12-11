-- The five SQL ratios in fct_company_year must equal the Python engine's (finreport.metrics.compute) on datapack_real:
-- same value within a relative 1e-6, or NULL on both sides.
{% set ratios = ['current_ratio_x', 'debt_to_equity_x', 'net_margin_pct', 'cfo_to_net_income_x', 'interest_coverage_x'] %}
with pairs as (
    select f.company_id, f.fiscal_year,
        {% for r in ratios %}f.{{ r }} as sql_{{ r }}, e.{{ r }} as eng_{{ r }}{% if not loop.last %},{% endif %}
        {% endfor %}
    from {{ ref('fct_company_year') }} f
    join {{ ref('stg_engine_ratios') }} e using (company_id, fiscal_year)
    where f.source = 'real'
)
{% for r in ratios %}
select company_id, fiscal_year, '{{ r }}' as ratio, sql_{{ r }} as sql_value, eng_{{ r }} as engine_value
from pairs
where (sql_{{ r }} is null) <> (eng_{{ r }} is null)
   or abs(sql_{{ r }} - eng_{{ r }}) > 1e-6 * greatest(1, abs(eng_{{ r }}))
{% if not loop.last %}union all{% endif %}
{% endfor %}
