-- Research question two's cohort: one row per patient, with the
-- covariates, the outcome and the follow-up time the survival models read.
--
-- A patient discontinues on the date of their discontinuation event and is
-- otherwise censored at the study end (var survival_study_end, generate.py's
-- STUDY_END). duration_days runs from index_date to that date, and is 0 for
-- a patient who stopped on their index date.
-- assert_survival_cohort_follow_up_matches_fills checks every duration
-- against the patient's fills.
--
-- The prescriber covariates come from the provider version in effect on
-- index_date. Every index date predates the NPPES history (ADR-023), so
-- that is the first version, the one generate.py read when it set the
-- ground truth S46 must recover; a later NPPES change cannot move it.

with patients as (
    select
        patient_id,
        prescriber_npi,
        index_date,
        cast(index_date as timestamp with time zone) as index_at,
        initial_route,
        copay_tier,
        age_band,
        sex
    from {{ ref('stg_app__patients') }}
),

events as (
    select
        patient_id,
        sum(case when event_type = 'fill' then 1 else 0 end) as fill_count,
        max(case when event_type = 'fill' then event_date end) as last_fill_date,
        max(case when event_type = 'discontinuation' then event_date end) as discontinuation_date
    from {{ ref('fct_patient_events') }}
    group by patient_id
),

providers as (
    select * from {{ ref('dim_provider') }}
),

followed as (
    select
        patients.patient_id,
        patients.prescriber_npi,
        patients.index_date,
        patients.index_at,
        patients.initial_route,
        patients.copay_tier,
        patients.age_band,
        patients.sex,
        coalesce(events.fill_count, 0) as fill_count,
        events.last_fill_date,
        events.discontinuation_date,
        coalesce(
            events.discontinuation_date,
            cast('{{ var("survival_study_end") }}' as date)
        ) as follow_up_end_date
    from patients
    left join events
        on patients.patient_id = events.patient_id
)

select
    -- keys
    followed.patient_id,
    providers.provider_key,

    -- covariates
    followed.initial_route,
    followed.copay_tier,
    followed.age_band,
    followed.sex,
    providers.specialty_category,
    providers.is_pulmonary_disease,
    followed.index_at < providers.valid_from as is_provider_backfilled,

    -- follow-up and outcome
    followed.index_date,
    followed.fill_count,
    followed.last_fill_date,
    followed.discontinuation_date,
    followed.discontinuation_date is not null as is_discontinued,
    followed.follow_up_end_date,
    -- date minus date is a count of days in DuckDB and Snowflake alike
    followed.follow_up_end_date - followed.index_date as duration_days
from followed
left join providers
    on
        followed.prescriber_npi = providers.npi
        and followed.index_at >= providers.effective_from
        and followed.index_at < providers.effective_to
