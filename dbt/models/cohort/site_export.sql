-- What a site sends to the coordinator in the federated demo: aggregate counts only, no
-- person-level rows, with statistical disclosure control applied to every count:
--
--   0                               exported as 0
--   1 to min_cell_count - 1         hidden (n = null, suppression = 'primary')
--   min_cell_count or more          rounded to the nearest rounding_base (default 5)
--
-- Hiding small counts alone is not enough: they can be recovered by subtraction, e.g.
-- two consecutive attrition steps (50 -> 48 reveals 2 persons), or a category that is
-- the only hidden one in its section (the cohort size minus the others). Rounding every
-- other count makes such differences a range instead of an exact number. Hiding
-- further cells instead (secondary suppression) cascades along the attrition chain and,
-- on a cohort this size, hides almost everything. Medians and quartiles are not
-- exported: they cannot be combined across sites from counts.
--
-- These rules are a demonstration, in the style of e.g. OpenSAFELY's; a real release
-- follows the rules agreed with the data permit authority (in Finland, Findata).
{%- set min_n = var('min_cell_count') %}
{%- set base = var('rounding_base') %}

with attrition as (
    select 'attrition' as kind, step as sort_order, cast(null as string) as section,
           description as label, persons as n
    from {{ ref('cohort_attrition') }}
),

table1 as (
    select 'table1' as kind, section_order * 1000 + sort_order as sort_order, section,
           characteristic as label, n
    from {{ ref('cohort_table1') }}
    where row_type = 'count'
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
    case when n = 0 then 0
         when n < {{ min_n }} then null
         else cast(round(n / {{ base }}.0) * {{ base }} as bigint) end as n,
    n > 0 and n < {{ min_n }} as suppressed,
    case when n = 0 then null
         when n < {{ min_n }} then 'primary'
         else 'rounded' end as suppression
from unioned
