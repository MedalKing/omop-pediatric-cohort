-- Entry event: each person's first recorded asthma diagnosis (any member of the asthma
-- concept set), with the observation period that contains it, if any. One row per
-- person with at least one asthma record.
--
-- The first record is taken before looking at observation time, so a person whose first
-- asthma record lies outside observation does not enter with a later one (rule 1 then
-- removes them). ATLAS by default takes the first event *within* observation instead;
-- docs/cohort_definition.md explains the choice. If observation periods overlap (a
-- data error the quality checks report), the one that starts first is used, so the
-- person still gets one row.
with asthma as (
    select co.person_id, co.condition_start_date, co.condition_concept_id,
           row_number() over (
               partition by co.person_id
               order by co.condition_start_date, co.condition_occurrence_id
           ) as rn
    from {{ source('cdm', 'condition_occurrence') }} as co
    where {{ in_concept_set('co.condition_concept_id', 'asthma') }}
),

first_asthma as (
    select person_id, condition_start_date as index_date,
           condition_concept_id as index_concept_id
    from asthma
    where rn = 1
),

containing_periods as (
    select f.person_id, f.index_date, f.index_concept_id,
           op.observation_period_start_date, op.observation_period_end_date,
           row_number() over (
               partition by f.person_id
               order by op.observation_period_start_date, op.observation_period_end_date desc,
                        op.observation_period_id
           ) as period_rank
    from first_asthma as f
    left join {{ source('cdm', 'observation_period') }} as op
        on op.person_id = f.person_id
       and f.index_date between op.observation_period_start_date
                            and op.observation_period_end_date
)

select person_id, index_date, index_concept_id,
       observation_period_start_date, observation_period_end_date
from containing_periods
where period_rank = 1
