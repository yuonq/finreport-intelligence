-- Ratios computed by the Python engine (finreport.metrics.compute) for datapack_real, used only to reconcile SQL.
select
    * replace (cast(fiscal_year as integer) as fiscal_year)
from {{ source('bronze', 'engine_ratios') }}
