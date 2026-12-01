-- Four brands in the vocabulary reached the US market after CMS's first
-- data year, 2013. None can have prescribing before its launch year: such
-- a row means a release was mapped to the wrong data year (the
-- year-to-UUID question open since S10) or a name was matched to the wrong
-- product. The two oral brands are pharmacy-dispensed under the Part D
-- benefit, so every data year from their launch on also has prescribers
-- with 11 or more claims for them; a year with none means the molecule's
-- filter stopped matching and the gap would otherwise read as zero
-- prescribing (ADR-015). Nebulised and infused products are not held to
-- that floor: Medicare covers them mostly under Part B (docs/sources.md,
-- Route), so a Part D year without them is legitimate. Ventavis leaves
-- Part D after 2019, though it was sold until 2025.
--
-- Launch years: Orenitram ER, approved 20 December 2013 and sold from
-- 2014; Uptravi, approved December 2015 and sold from January 2016;
-- treprostinil injection, the first generic of Remodulin, launched by
-- Sandoz in March 2019; Tyvaso DPI, approved May 2022 and dispensed from
-- June 2022. A brand launched before 2013 cannot fail this test, so it is
-- not listed.

with launches as (
    select
        launch.brand_name,
        launch.us_launch_year,
        launch.is_oral_part_d
    from (
        values
        ('Orenitram Er', 2014, true),
        ('Uptravi', 2016, true),
        ('Treprostinil', 2019, false),
        ('Tyvaso Dpi', 2022, false)
    ) as launch (brand_name, us_launch_year, is_oral_part_d)
),

claim_years as (
    select distinct data_year
    from {{ ref('stg_cms__part_d_claims') }}
),

brand_years as (
    select
        brand_name,
        data_year,
        count(*) as claim_rows
    from {{ ref('stg_cms__part_d_claims') }}
    group by brand_name, data_year
),

before_launch as (
    select
        brand_years.brand_name,
        brand_years.data_year,
        launches.us_launch_year,
        brand_years.claim_rows,
        'rows before launch' as violation
    from brand_years
    inner join launches
        on brand_years.brand_name = launches.brand_name
    where brand_years.data_year < launches.us_launch_year
),

absent_since_launch as (
    select
        launches.brand_name,
        claim_years.data_year,
        launches.us_launch_year,
        0 as claim_rows,
        'no rows since launch' as violation
    from launches
    inner join claim_years
        on launches.us_launch_year <= claim_years.data_year
    left join brand_years
        on
            launches.brand_name = brand_years.brand_name
            and claim_years.data_year = brand_years.data_year
    where
        launches.is_oral_part_d
        and brand_years.brand_name is null
)

select
    brand_name,
    data_year,
    us_launch_year,
    claim_rows,
    violation
from before_launch

union all

select
    brand_name,
    data_year,
    us_launch_year,
    claim_rows,
    violation
from absent_since_launch
