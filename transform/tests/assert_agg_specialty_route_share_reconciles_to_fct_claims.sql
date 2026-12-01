-- Every drug claim in the claims fact is counted once in the aggregate:
-- claims and claim rows agree year by year. Catches a join that drops or
-- repeats rows, and an accessory counted as a drug (ADR-022).

with fact_years as (
    select
        fct.data_year,
        sum(fct.total_claims) as claims,
        count(*) as claim_rows
    from {{ ref('fct_claims') }} as fct
    inner join {{ ref('dim_drug') }} as drugs
        on fct.drug_key = drugs.drug_key
    where drugs.product_type = 'drug'
    group by fct.data_year
),

aggregate_years as (
    select
        data_year,
        sum(claims) as claims,
        sum(claim_rows) as claim_rows
    from {{ ref('agg_specialty_route_share') }}
    group by data_year
)

select
    coalesce(fact_years.data_year, aggregate_years.data_year) as data_year,
    fact_years.claims as fact_claims,
    aggregate_years.claims as aggregate_claims
from fact_years
full outer join aggregate_years
    on fact_years.data_year = aggregate_years.data_year
where
    fact_years.claims is distinct from aggregate_years.claims
    or fact_years.claim_rows is distinct from aggregate_years.claim_rows
