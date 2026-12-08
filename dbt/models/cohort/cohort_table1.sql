-- "Table 1": the cohort's characteristics, one row per line of the table. row_type says
-- what a row holds: 'count' rows have n and pct (of the cohort); 'continuous' rows have
-- median, q1, q3, min and max. The report (src/omop_cohort/report.py) formats them.
{%- set fu = 'index to +' ~ var('followup_days') ~ ' days' -%}
{%- set flags = [
    (20, 'Baseline conditions (any time up to index)', 'Allergic rhinitis', 'allergic_rhinitis'),
    (20, 'Baseline conditions (any time up to index)', 'Atopic dermatitis', 'atopic_dermatitis'),
    (20, 'Baseline conditions (any time up to index)', 'Acute bronchitis', 'acute_bronchitis'),
    (20, 'Baseline conditions (any time up to index)', 'Pneumonia', 'pneumonia'),
    (21, 'Drugs in follow-up (' ~ fu ~ ')',
     'Inhaled corticosteroid (fluticasone-containing)', 'ics_followup'),
    (21, 'Drugs in follow-up (' ~ fu ~ ')',
     'Short-acting beta-agonist (albuterol)', 'saba_followup'),
    (21, 'Drugs in follow-up (' ~ fu ~ ')',
     'Oral corticosteroid (prednisone)', 'ocs_followup'),
    (22, 'Visits in follow-up (' ~ fu ~ ')',
     'Any inpatient visit', 'case when inpatient_visits_followup > 0 then 1 else 0 end'),
    (22, 'Visits in follow-up (' ~ fu ~ ')',
     'Any emergency room visit', 'case when emergency_visits_followup > 0 then 1 else 0 end'),
] -%}
{%- set continuous = [
    ('Age at index, years', 'age_at_index'),
    ('Observation before index, days', 'prior_observation_days'),
    ('Observation after index, days', 'post_observation_days'),
    ('Calendar year of index', 'index_year'),
] -%}
{%- set categorical = [
    ('Age group, years', 'age_group'),
    ('Sex', 'sex'),
    ('Race (Synthea source value)', 'race_source_value'),
    ('Index diagnosis concept', 'index_concept_name'),
] %}

with v as (
    select * from {{ ref('cohort_variables') }}
),

n as (
    select count(*) as total from v
),

rows_ as (
    select 'count' as row_type, 0 as section_order, 'Cohort' as section,
           'Persons' as characteristic, 0 as sort_order, count(*) as n,
           cast(null as double) as median, cast(null as double) as q1,
           cast(null as double) as q3, cast(null as double) as min_value,
           cast(null as double) as max_value
    from v

    {%- for label, col in continuous %}
    union all
    select 'continuous', {{ loop.index }}, '{{ label }}', 'Median [IQR]', 0, count({{ col }}),
           cast({{ quantile(col, 0.5) }} as double),
           cast({{ quantile(col, 0.25) }} as double),
           cast({{ quantile(col, 0.75) }} as double),
           cast(min({{ col }}) as double),
           cast(max({{ col }}) as double)
    from v
    {%- endfor %}

    {%- for label, col in categorical %}
    union all
    select 'count', {{ 10 + loop.index }}, '{{ label }}', cast({{ col }} as string), 0,
           count(*), null, null, null, null, null
    from v
    group by {{ col }}
    {%- endfor %}

    {%- for order, section, label, expr in flags %}
    union all
    select 'count', {{ order }}, '{{ section }}', '{{ label }}', {{ loop.index }},
           sum({{ expr }}), null, null, null, null, null
    from v
    {%- endfor %}
)

select
    '{{ var("site_id") }}' as site_id,
    r.row_type,
    r.section_order,
    r.section,
    r.characteristic,
    r.sort_order,
    cast(coalesce(r.n, 0) as bigint) as n,
    case when r.row_type = 'count' and n.total > 0
         then round(100.0 * coalesce(r.n, 0) / n.total, 1) end as pct,
    r.median,
    r.q1,
    r.q3,
    r.min_value,
    r.max_value
from rows_ as r
cross join n
