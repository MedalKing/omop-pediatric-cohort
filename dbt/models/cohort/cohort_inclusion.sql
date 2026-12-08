-- One row per person with an entry event, with a flag per inclusion rule. The rules are
-- applied in this order in cohort_attrition; docs/cohort_definition.md explains them.
with entry as (
    select * from {{ ref('cohort_entry_events') }}
),

person as (
    select p.person_id, {{ birth_date('p') }} as birth_date
    from {{ source('cdm', 'person') }} as p
),

first_cf as (
    select co.person_id, min(co.condition_start_date) as first_cf_date
    from {{ source('cdm', 'condition_occurrence') }} as co
    where {{ in_concept_set('co.condition_concept_id', 'cystic_fibrosis') }}
    group by co.person_id
)

select
    e.person_id,
    e.index_date,
    e.index_concept_id,
    p.birth_date,
    e.observation_period_start_date,
    e.observation_period_end_date,
    {{ age_in_years('p.birth_date', 'e.index_date') }} as age_at_index,
    {{ dbt.datediff('e.observation_period_start_date', 'e.index_date', 'day') }}
        as prior_observation_days,
    {{ dbt.datediff('e.index_date', 'e.observation_period_end_date', 'day') }}
        as post_observation_days,
    -- Rule 1: the index date lies in an observation period.
    e.observation_period_start_date is not null as rule_in_observation,
    -- Rule 2: aged min_age..max_age (completed years) on the index date.
    coalesce({{ age_in_years('p.birth_date', 'e.index_date') }}
             between {{ var('min_age') }} and {{ var('max_age') }}, false) as rule_age,
    -- Rule 3: at least prior_observation_days of observation before the index date.
    coalesce({{ dbt.datediff('e.observation_period_start_date', 'e.index_date', 'day') }}
             >= {{ var('prior_observation_days') }}, false) as rule_prior_observation,
    -- Rule 4: at least post_observation_days of observation after the index date.
    coalesce({{ dbt.datediff('e.index_date', 'e.observation_period_end_date', 'day') }}
             >= {{ var('post_observation_days') }}, false) as rule_post_observation,
    -- Rule 5 (exclusion): no cystic fibrosis diagnosis on or before the index date.
    (cf.first_cf_date is null or cf.first_cf_date > e.index_date) as rule_no_cystic_fibrosis
from entry as e
inner join person as p on p.person_id = e.person_id
left join first_cf as cf on cf.person_id = e.person_id
