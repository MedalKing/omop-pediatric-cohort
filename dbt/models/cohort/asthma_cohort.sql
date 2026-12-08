-- The cohort in the OHDSI cohort table layout: one row per person who passes every rule.
-- Cohort start = index date (first recorded asthma diagnosis); cohort end = the end of
-- the fixed follow-up window (index + followup_days), or the end of the observation
-- period if that comes first. With the default parameters rule 4 already guarantees
-- 365 days of observation, so the cap only matters if followup_days is set longer than
-- post_observation_days.
select
    1 as cohort_definition_id,
    person_id as subject_id,
    index_date as cohort_start_date,
    least(
        cast({{ dbt.dateadd('day', var('followup_days'), 'index_date') }} as date),
        observation_period_end_date
    ) as cohort_end_date
from {{ ref('cohort_inclusion') }}
where rule_in_observation
  and rule_age
  and rule_prior_observation
  and rule_post_observation
  and rule_no_cystic_fibrosis
