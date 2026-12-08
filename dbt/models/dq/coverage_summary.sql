-- Coverage of the data for a paediatric question: who is observed, from when, at which
-- ages, and which visit types exist at all. Descriptive, not pass/fail. Percentages are
-- of all persons in `person`; observation periods of persons who are not in `person`
-- are counted separately and otherwise left out.
{%- set op = source('cdm', 'observation_period') %}
with person as (
    select p.person_id, {{ birth_date('p') }} as birth_date
    from {{ source('cdm', 'person') }} as p
),

periods as (
    -- periods of persons in `person`, clipped to [birth, 18th birthday)
    select o.person_id, o.observation_period_start_date as s,
           o.observation_period_end_date as e, p.birth_date,
           greatest(o.observation_period_start_date, p.birth_date) as child_start,
           least(o.observation_period_end_date,
                 cast({{ dbt.dateadd('day', -1, dbt.dateadd('year', 18, 'p.birth_date')) }} as date))
               as child_end
    from {{ op }} as o
    inner join person as p on p.person_id = o.person_id
),

first_period as (
    select person_id, min(s) as first_start, min(birth_date) as birth_date
    from periods
    group by person_id
),

child_time as (
    -- observed days before the 18th birthday, both ends of a period included
    select person_id,
           case when child_end >= child_start
                then {{ dbt.datediff('child_start', 'child_end', 'day') }} + 1 else 0 end
               as child_days
    from periods
),

n as (
    select count(*) as persons from person
),

metrics as (
    select 10 as sort_order, 'Persons' as metric, cast(persons as double) as value from n
    union all
    select 11, 'Observation periods of persons in person', cast(count(*) as double)
    from periods
    union all
    select 12, 'Observation periods of persons not in person (orphans)',
           cast(count(*) as double)
    from {{ op }} as o
    left join person as p on p.person_id = o.person_id
    where p.person_id is null
    union all
    select 13, 'Persons with more than one observation period', cast(count(*) as double)
    from (select person_id from periods group by person_id having count(*) > 1) as x
    union all
    select 14, 'Persons without an observation period', cast(count(*) as double)
    from person as p
    left join first_period as f on f.person_id = p.person_id
    where f.person_id is null
    union all
    select 20, 'Earliest observation period start (year)', cast(min(year(s)) as double)
    from periods
    union all
    select 21, 'Latest observation period end (year)', cast(max(year(e)) as double)
    from periods
    union all
    select 22, 'Latest year of birth', cast(max(year(birth_date)) as double) from person
    union all
    select 30, 'Persons observed from birth (first period starts 0-30 days after birth), %',
           round(100.0 * count_if({{ dbt.datediff('birth_date', 'first_start', 'day') }}
                                  between 0 and 30)
                 / nullif((select persons from n), 0), 1)
    from first_period
    union all
    select 31, 'Persons with any observation before age 18, %',
           round(100.0 * count(distinct case when child_days > 0 then person_id end)
                 / nullif((select persons from n), 0), 1)
    from child_time
    union all
    select 32, 'Person-years observed before age 18', round(sum(child_days) / 365.25, 0)
    from child_time
    {%- for concept_id, name in [(9201, 'Inpatient'), (9202, 'Outpatient'), (9203, 'Emergency room')] %}
    union all
    select {{ 40 + loop.index }}, '{{ name }} visits ({{ concept_id }}) in visit_occurrence',
           cast(count(*) as double)
    from {{ source('cdm', 'visit_occurrence') }}
    where visit_concept_id = {{ concept_id }}
    {%- endfor %}
    union all
    select 50, 'Condition records linked to a visit_occurrence row, %',
           round(100.0 * count(v.visit_occurrence_id) / nullif(count(*), 0), 1)
    from {{ source('cdm', 'condition_occurrence') }} as co
    left join {{ source('cdm', 'visit_occurrence') }} as v
        on v.visit_occurrence_id = co.visit_occurrence_id
)

select '{{ var("site_id") }}' as site_id, sort_order, metric, value from metrics
