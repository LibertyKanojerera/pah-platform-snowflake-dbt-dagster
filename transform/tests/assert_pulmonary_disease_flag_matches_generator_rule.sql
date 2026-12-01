-- is_pulmonary_disease, research question two's prescriber covariate, must
-- match the rule infra/postgres/generate.py used to build the cohort's
-- ground truth: an NPPES taxonomy description containing "pulmonary". The
-- model keys on the code (207RP1001X) because NUCC rewords descriptions.
-- This test fails the day the two rules disagree, for example when a
-- pediatric pulmonology code appears, so the covariate is then decided
-- deliberately instead of drifting from the coefficients S46 must recover.
-- It reads each provider's current version against the description the
-- same lookup returned, which staging keeps.

select
    dim.npi,
    dim.taxonomy_code,
    nppes.taxonomy_desc,
    dim.is_pulmonary_disease
from {{ ref('dim_provider') }} as dim
inner join {{ ref('stg_nppes__providers') }} as nppes
    on dim.npi = nppes.npi
where
    dim.is_current
    and dim.is_pulmonary_disease <> (coalesce(nppes.taxonomy_desc, '') ilike '%pulmonary%')
