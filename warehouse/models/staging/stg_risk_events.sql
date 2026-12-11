-- Exchange notices. datapack_real has its own event ids; the VNDirect-built datasets have the exchange's notice id,
-- turned here into an id of the same kind: NOTICE_<exchange>_<notice_id>.
select
    coalesce(event_id, 'NOTICE_' || source || '_' || cast(notice_id as varchar)) as event_id,
    cast(company_id as varchar) as company_id,
    case _source_dataset
        when 'datapack_real' then 'real'
        when 'datapack_history' then 'history'
        when 'datapack_universe' then 'universe'
    end as source,
    case when event_id is null then source end as exchange,
    event_type,
    cast(coalesce(announcement_date, "date") as date) as event_date,
    title,
    coalesce(source_url, url) as url,
    severity,
    cast(label_eligible as integer) as label_eligible,
    _source_dataset, _source_file, _file_sha256, _loaded_at
from {{ source('bronze', 'risk_events') }}
