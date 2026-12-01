-- generate.py writes a fill every 30 days from the index date for as long
-- as a patient is followed, max(1, floor(days followed / 30)) of them, and
-- a discontinuation if the patient stops. A patient's fills therefore fix
-- their follow-up to one 30-day window, and duration_days must fall in it.
-- This catches a wrong censoring date, or a duration measured to the wrong
-- event, which no row count would notice. It encodes the synthetic
-- source's contract; real dispensing data would need a looser check.

select
    patient_id,
    fill_count,
    duration_days
from {{ ref('mart_survival_cohort') }}
where fill_count <> greatest(1, cast(floor(duration_days / 30.0) as integer))
