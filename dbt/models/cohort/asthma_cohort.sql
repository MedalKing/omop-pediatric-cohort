-- The cohort in the OHDSI cohort table layout: one row per person who passes every rule.
-- Cohort start = index date (first asthma diagnosis); cohort end = the end of the
-- fixed follow-up window (index + followup_days), which rule 4 keeps inside observation.
select
    1 as cohort_definition_id,
    person_id as subject_id,
    index_date as cohort_start_date,
    cast({{ dbt.dateadd('day', var('followup_days'), 'index_date') }} as date) as cohort_end_date
from {{ ref('cohort_inclusion') }}
where rule_in_observation
  and rule_age
  and rule_prior_observation
  and rule_post_observation
  and rule_no_cystic_fibrosis
