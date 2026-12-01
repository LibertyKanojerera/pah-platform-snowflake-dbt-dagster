-- CMS withholds a prescriber-drug row's beneficiary count when it is 1 to
-- 10: Tot_Benes arrives blank, and staging sets is_beneficiaries_suppressed
-- (docs/sources.md, Suppression). In a rare disease few prescribers treat
-- more than ten patients with one drug in a year, so most rows are
-- suppressed: 93.6% across all years at S25, 88.1% for 2024 alone in the
-- Databricks build. The band holds every data year to two claims:
--
--   At least 80% suppressed. Reading the blank wrongly (an IS NULL check
--   classifies every row as unsuppressed) or admitting common drugs, whose
--   rows mostly report their counts, pulls a year below it.
--   Not 100% suppressed, once a year is large enough to expect a count.
--   Some centres treat more than ten patients with one of these drugs, so
--   a large year with no count at all has lost its counts (a renamed
--   Tot_Benes in one release, say) rather than had them withheld. Large
--   enough means that at a typical year's 95% rate the chance of every row
--   being suppressed is under 1 in 1,000: 0.95 ^ rows < 0.001, from 135
--   rows. 2013 and 2014 fall below that. 2013's 25 rows, all suppressed,
--   predate the oral products in Part D, and at 95% a year that small is
--   fully suppressed about one time in four.
--
-- One row per data year outside the band.

with yearly as (
    select
        data_year,
        count(*) as claim_rows,
        sum(case when is_beneficiaries_suppressed then 1 else 0 end) as suppressed_rows
    from {{ ref('stg_cms__part_d_claims') }}
    group by data_year
)

select
    data_year,
    claim_rows,
    suppressed_rows,
    round(suppressed_rows * 1.0 / claim_rows, 4) as suppression_rate
from yearly
where
    suppressed_rows * 1.0 / claim_rows < 0.80
    or (suppressed_rows = claim_rows and power(0.95, claim_rows) < 0.001)
