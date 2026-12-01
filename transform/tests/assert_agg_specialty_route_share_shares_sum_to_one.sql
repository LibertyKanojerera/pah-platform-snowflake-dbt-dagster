-- Each share sums to one over the group it divides by: route shares over a
-- specialty's year, specialty shares over a route's year. A share divided
-- by the wrong total still looks like a plausible fraction row by row.

with by_specialty as (
    select
        'route_share_of_specialty' as share_name,
        specialty_category as share_group,
        data_year,
        sum(route_share_of_specialty) as total_share
    from {{ ref('agg_specialty_route_share') }}
    group by specialty_category, data_year
),

by_route as (
    select
        'specialty_share_of_route' as share_name,
        route as share_group,
        data_year,
        sum(specialty_share_of_route) as total_share
    from {{ ref('agg_specialty_route_share') }}
    group by route, data_year
)

select
    share_name,
    share_group,
    data_year,
    total_share
from by_specialty
where abs(total_share - 1) > 0.000000001

union all

select
    share_name,
    share_group,
    data_year,
    total_share
from by_route
where abs(total_share - 1) > 0.000000001
