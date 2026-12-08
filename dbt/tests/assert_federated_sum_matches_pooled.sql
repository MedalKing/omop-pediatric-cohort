-- Simulation check only possible here: the sites partition one database, so their
-- totals must match the pooled run, for the attrition steps and for every count line of
-- Table 1, up to the rounding (at most rounding_base / 2 per site). A real federated
-- network has no pooled data to compare with.
{{ config(tags=['federated']) }}
{%- set tolerance = 2 * (var('rounding_base') // 2) %}
with pooled as (
    select 'attrition' as kind, step as sort_order, description as label, persons as n
    from {{ ref('cohort_attrition') }}
    union all
    select 'table1', section_order * 1000 + sort_order, characteristic, n
    from {{ ref('cohort_table1') }}
    where row_type = 'count'
)

select f.kind, f.sort_order, f.label, f.total_n, p.n as pooled_n
from {{ ref('federated_summary') }} as f
inner join pooled as p
    on p.kind = f.kind and p.sort_order = f.sort_order and p.label = f.label
where f.total_n is not null
  and abs(f.total_n - p.n) > {{ tolerance }}
