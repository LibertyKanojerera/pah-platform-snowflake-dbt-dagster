-- Each patient discontinues at most once. generate.py writes one
-- discontinuation for each patient who stops, and mart_survival_cohort
-- takes its date as the patient's outcome; a second one would make the
-- outcome ambiguous.

select
    patient_id,
    count(*) as discontinuations
from {{ ref('fct_patient_events') }}
where event_type = 'discontinuation'
group by patient_id
having count(*) > 1
