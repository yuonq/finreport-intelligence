{#- Silver: one staging model with the data origin named. datapack_real came from Vietstock/KBS, the rest from VNDirect. -#}
{% macro with_origin(model) %}
select
    *,
    case when source = 'real' then 'vietstock_kbs' else 'vndirect' end as data_origin
from {{ ref(model) }}
{% endmacro %}
