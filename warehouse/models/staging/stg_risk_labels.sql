-- The real dataset and the VNDirect-built datasets label company-years with different column sets.
-- Conformed here to the columns they share; a column one source lacks is NULL, never guessed.
select
    cast(company_id as varchar) as company_id,
    cast(fiscal_year as integer) as fiscal_year,
    source,
    cast(prediction_date as date) as prediction_date,
    cast(label_window_end as date) as label_window_end,
    cast(risk_label_12m as integer) as risk_label_12m,
    cast(risk_label_24m as integer) as risk_label_24m,
    cast(coalesce(first_event_announcement_date, first_event_date) as date) as first_event_date,
    _source_dataset, _source_file, _file_sha256, _loaded_at
from {{ source('bronze', 'risk_labels') }}
