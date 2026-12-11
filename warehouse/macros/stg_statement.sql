{#- Staging for a statement table: keys typed, figures kept as DOUBLE, lineage carried. Empty cells stay NULL. -#}
{% macro stg_statement(table) %}
select
    * replace (cast(company_id as varchar) as company_id, cast(fiscal_year as integer) as fiscal_year),
from {{ source('bronze', table) }}
{% endmacro %}
