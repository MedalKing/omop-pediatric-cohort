-- What a site sends to the coordinator in the federated demo: aggregate counts only, no
-- person-level rows. Counts from 1 to min_cell_count - 1 are suppressed (n = null,
-- suppressed = true), a common rule for sharing counts from health data. Medians and
-- quartiles are not exported: they cannot be combined across sites from counts alone.
with attrition as (
    select 'attrition' as kind, step as sort_order, description as label,
           cast(null as string) as section, persons as n
    from {{ ref('cohort_attrition') }}
),

table1 as (
    select 'table1' as kind, section_order * 1000 + sort_order as sort_order,
           characteristic as label, section, n
    from {{ ref('cohort_table1') }}
    where median is null
),

unioned as (
    select * from attrition
    union all
    select * from table1
)

select
    '{{ var("site_id") }}' as site_id,
    kind,
    sort_order,
    section,
    label,
    case when n > 0 and n < {{ var('min_cell_count') }} then null else n end as n,
    n > 0 and n < {{ var('min_cell_count') }} as suppressed
from unioned
