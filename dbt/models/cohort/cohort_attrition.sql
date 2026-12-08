-- Attrition: how many persons remain after each step, and how many each step removes.
-- Steps 0 and 1 describe the database and the entry event; 2-6 are the rules of
-- cohort_inclusion, applied cumulatively in this order.
with r as (
    select * from {{ ref('cohort_inclusion') }}
),

steps as (
    select 0 as step, 'Persons in the database' as description,
           (select count(*) from {{ source('cdm', 'person') }}) as persons
    union all
    select 1, 'Entry event: first recorded asthma diagnosis (any age)', count(*) from r
    union all
    select 2, 'Index date within an observation period',
           coalesce(count_if(rule_in_observation), 0) from r
    union all
    select 3, 'Aged {{ var("min_age") }}-{{ var("max_age") }} years on the index date',
           coalesce(count_if(rule_in_observation and rule_age), 0) from r
    union all
    select 4, '>= {{ var("prior_observation_days") }} days of observation before index',
           coalesce(count_if(rule_in_observation and rule_age and rule_prior_observation), 0) from r
    union all
    select 5, '>= {{ var("post_observation_days") }} days of observation after index',
           coalesce(count_if(rule_in_observation and rule_age and rule_prior_observation
                    and rule_post_observation), 0) from r
    union all
    select 6, 'Exclude: cystic fibrosis on or before index',
           coalesce(count_if(rule_in_observation and rule_age and rule_prior_observation
                    and rule_post_observation and rule_no_cystic_fibrosis), 0) from r
)

select
    '{{ var("site_id") }}' as site_id,
    step,
    description,
    cast(persons as bigint) as persons,
    cast(lag(persons) over (order by step) - persons as bigint) as removed,
    round(100.0 * persons / nullif(first_value(persons) over (order by step), 0), 2)
        as pct_of_database
from steps
