-- The fact holds exactly the staged events: every staged event once, with
-- the content staging holds now, and nothing staging does not hold. A run
-- loads only the events the fact lacks (ADR-025), so this is what notices
-- an event that never loaded, or one whose content changed at the source,
-- which append-only events (ADR-018) must not do. The source row hash
-- covers content only, so a re-landing of the same event passes.

select
    coalesce(stg.event_id, fct.event_id) as event_id,
    stg._source_row_hash as staged_row_hash,
    fct._source_row_hash as fact_row_hash
from {{ ref('stg_app__patient_events') }} as stg
full outer join {{ ref('fct_patient_events') }} as fct
    on stg.event_id = fct.event_id
where
    stg.event_id is null
    or fct.event_id is null
    or stg._source_row_hash is distinct from fct._source_row_hash
