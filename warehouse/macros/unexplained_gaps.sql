{#- Body of an accounting-identity test. `query` returns company_id, fiscal_year, source and diff for EVERY row checked.
    A gap is |diff| > 1 VND million (the tolerance of metrics.validate) or a NULL diff: a missing figure cannot pass.
    Gaps listed in seeds/known_exceptions.csv are accepted. The test fails on a gap that is not listed, a listed gap
    whose size changed, and a listed gap that no longer exists (so the list cannot go stale). -#}
{% macro unexplained_gaps(check_name, query) %}
with checked as (
    {{ query }}
),
gaps as (
    select company_id, fiscal_year, source, diff from checked where diff is null or abs(diff) > 1.0
),
known as (
    select company_id, fiscal_year, source, diff_vnd_mn
    from {{ ref('known_exceptions') }}
    where check_name = '{{ check_name }}'
)
select
    company_id, fiscal_year, source, g.diff, k.diff_vnd_mn as known_diff,
    case
        when k.company_id is null then 'new gap'
        when g.company_id is null then 'listed gap no longer exists'
        else 'listed gap changed size'
    end as problem
from gaps g
full join known k using (company_id, fiscal_year, source)
where k.company_id is null or g.company_id is null or g.diff is null or abs(g.diff - k.diff_vnd_mn) > 1.0
{% endmacro %}
