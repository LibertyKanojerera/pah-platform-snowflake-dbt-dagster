{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='event_id',
        on_schema_change='append_new_columns'
    )
}}

-- Patient events fact: one row per event, a fill or a discontinuation,
-- keyed to the patient, the prescriber's provider version on the event's
-- date and the calendar day.
--
-- Incremental on what the fact lacks (ADR-025): a run loads the staged
-- events whose event_id the fact does not hold. Events are append-only
-- (ADR-018), so an event loaded once never needs loading again, and one
-- that lands late, whatever its event_timestamp, is still missing and
-- still loads. A watermark on event_timestamp, the plan's wording, would
-- skip it. The merge on event_id keeps a reload idempotent if anything
-- widens the filter.
--
-- The provider is the version of the patient's prescriber in effect at
-- event_timestamp. Every event (2019 to 2023) predates the NPPES history
-- (ADR-023), so today every row joins a backfilled first version.
-- event_date is the UTC date: the session runs in UTC (S27).
--
-- Dimensions and the patient's prescriber are joined when an event loads.
-- A later change reaches events already loaded only on --full-refresh.

with events as (
    select * from {{ ref('stg_app__patient_events') }}
),

events_to_load as (
    select events.*
    from events
    {% if is_incremental() %}
        where events.event_id not in (select loaded.event_id from {{ this }} as loaded)
    {% endif %}
),

patients as (
    select
        patient_id,
        prescriber_npi
    from {{ ref('stg_app__patients') }}
),

providers as (
    select * from {{ ref('dim_provider') }}
)

select
    -- keys
    events_to_load.event_id,
    events_to_load.patient_id,
    providers.provider_key,
    cast(events_to_load.event_timestamp as date) as event_date,

    -- event
    events_to_load.event_type,
    events_to_load.event_timestamp,
    events_to_load.route,
    events_to_load.days_supply,

    -- flags
    events_to_load.event_timestamp < providers.valid_from as is_provider_backfilled,

    -- source row timestamp, kept for reconciliation (ADR-018)
    events_to_load.created_at,

    -- provenance (contract v2, ADR-019)
    events_to_load._source,
    events_to_load._batch_id,
    events_to_load._file_name,
    events_to_load._ingested_at,
    events_to_load._extracted_at,
    events_to_load._source_row_hash,
    cast('{{ run_started_at }}' as timestamp with time zone) as _loaded_at
from events_to_load
left join patients
    on events_to_load.patient_id = patients.patient_id
left join providers
    on
        patients.prescriber_npi = providers.npi
        and events_to_load.event_timestamp >= providers.effective_from
        and events_to_load.event_timestamp < providers.effective_to
