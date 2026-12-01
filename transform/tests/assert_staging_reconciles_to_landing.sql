-- Staging resolves the append-only landing zone to current state, one row
-- per key whichever landing wins (ADR-021). Each staged source must
-- therefore hold exactly the keys that landed: every NPI looked up, every
-- patient, every event, and every row of the batch each CMS release year
-- resolved to. One count per source; a mismatch means the resolution
-- dropped or doubled keys. CMS is counted against the batches staging
-- chose rather than choosing them again, so this does not repeat
-- staging's rule.

with staged_cms_batches as (
    select distinct _batch_id
    from {{ ref('stg_cms__part_d_claims') }}
),

reconciliation as (
    select
        'cms_part_d' as source_name,
        (
            select count(*)
            from {{ source('landing', 'cms_part_d') }} as landed
            inner join staged_cms_batches
                on landed._batch_id = staged_cms_batches._batch_id
        ) as landed_keys,
        (select count(*) from {{ ref('stg_cms__part_d_claims') }}) as staged_rows

    union all

    select
        'nppes' as source_name,
        (select count(distinct npi) from {{ source('landing', 'nppes') }}) as landed_keys,
        (select count(*) from {{ ref('stg_nppes__providers') }}) as staged_rows

    union all

    select
        'app_postgres_patients' as source_name,
        (
            select count(distinct patient_id)
            from {{ source('landing', 'app_postgres_patients') }}
        ) as landed_keys,
        (select count(*) from {{ ref('stg_app__patients') }}) as staged_rows

    union all

    select
        'app_postgres_patient_events' as source_name,
        (
            select count(distinct event_id)
            from {{ source('landing', 'app_postgres_patient_events') }}
        ) as landed_keys,
        (select count(*) from {{ ref('stg_app__patient_events') }}) as staged_rows
)

select
    source_name,
    landed_keys,
    staged_rows
from reconciliation
where landed_keys <> staged_rows
