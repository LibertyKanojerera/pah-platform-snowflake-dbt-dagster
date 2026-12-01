-- Research question one: how each specialty's Part D prescribing of the
-- four PAH molecules divides across routes, by data year. One row per
-- specialty category, route and data year that has claims.
--
-- Drug claims only: accessories (Tyvaso Refill Kit) are left out here, at
-- the point of counting (ADR-022). The specialty is the provider version
-- each claim joined as at the end of its data year (ADR-024). Every claim
-- year predates the NPPES history, so backfilled_claim_rows equals
-- claim_rows today (ADR-023).
--
-- claims, claim_rows, drug_cost and the two row counts add up across any
-- grouping. The shares and prescribers do not: route_share_of_specialty
-- divides by the specialty's claims in the year, specialty_share_of_route
-- by the route's, and a prescriber with claims on two routes counts once
-- in each. Re-aggregate from claims; never sum or average the shares.

with claims as (
    select
        fct.data_year,
        fct.prescriber_npi,
        fct.total_claims,
        fct.total_drug_cost,
        fct.is_beneficiaries_suppressed,
        fct.is_provider_backfilled,
        providers.specialty_category,
        drugs.route
    from {{ ref('fct_claims') }} as fct
    inner join {{ ref('dim_provider') }} as providers
        on fct.provider_key = providers.provider_key
    inner join {{ ref('dim_drug') }} as drugs
        on fct.drug_key = drugs.drug_key
    where drugs.product_type = 'drug'
),

cells as (
    select
        specialty_category,
        route,
        data_year,
        sum(total_claims) as claims,
        count(*) as claim_rows,
        count(distinct prescriber_npi) as prescribers,
        sum(total_drug_cost) as drug_cost,
        sum(case when is_beneficiaries_suppressed then 1 else 0 end) as beneficiaries_suppressed_rows,
        sum(case when is_provider_backfilled then 1 else 0 end) as backfilled_claim_rows
    from claims
    group by specialty_category, route, data_year
)

select
    specialty_category,
    route,
    data_year,
    claims,
    cast(claims as double) / sum(claims) over (
        partition by specialty_category, data_year
    ) as route_share_of_specialty,
    cast(claims as double) / sum(claims) over (
        partition by route, data_year
    ) as specialty_share_of_route,
    claim_rows,
    prescribers,
    drug_cost,
    beneficiaries_suppressed_rows,
    backfilled_claim_rows
from cells
