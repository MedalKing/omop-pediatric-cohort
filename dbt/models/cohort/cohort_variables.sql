-- Research variables: one row per cohort member. docs/variables.md documents each one
-- (source table, concept set, time window, logic).
--   baseline:   on or before the index date (any time prior, index day included)
--   follow-up:  index date to index + followup_days, both included
with cohort as (
    select c.subject_id as person_id, c.cohort_start_date as index_date,
           c.cohort_end_date as followup_end_date,
           i.index_concept_id, i.birth_date, i.age_at_index,
           i.prior_observation_days, i.post_observation_days
    from {{ ref('asthma_cohort') }} as c
    inner join {{ ref('cohort_inclusion') }} as i on i.person_id = c.subject_id
),

conditions as (
    select co.person_id, cs.concept_set, co.condition_start_date
    from {{ source('cdm', 'condition_occurrence') }} as co
    inner join {{ ref('concept_sets') }} as cs on cs.concept_id = co.condition_concept_id
    where cs.concept_set in ('allergic_rhinitis', 'atopic_dermatitis', 'acute_bronchitis',
                             'pneumonia')
),

baseline_conditions as (
    select c.person_id,
           max(case when x.concept_set = 'allergic_rhinitis' then 1 else 0 end)
               as allergic_rhinitis,
           max(case when x.concept_set = 'atopic_dermatitis' then 1 else 0 end)
               as atopic_dermatitis,
           max(case when x.concept_set = 'acute_bronchitis' then 1 else 0 end)
               as acute_bronchitis,
           max(case when x.concept_set = 'pneumonia' then 1 else 0 end) as pneumonia
    from cohort as c
    inner join conditions as x
        on x.person_id = c.person_id and x.condition_start_date <= c.index_date
    group by c.person_id
),

drugs as (
    select de.person_id, cs.concept_set, de.drug_exposure_start_date
    from {{ source('cdm', 'drug_exposure') }} as de
    inner join {{ ref('concept_sets') }} as cs on cs.concept_id = de.drug_concept_id
    where cs.concept_set in ('inhaled_corticosteroid', 'short_acting_beta_agonist',
                             'oral_corticosteroid')
),

followup_drugs as (
    select c.person_id,
           sum(case when d.concept_set = 'inhaled_corticosteroid' then 1 else 0 end)
               as ics_records,
           sum(case when d.concept_set = 'short_acting_beta_agonist' then 1 else 0 end)
               as saba_records,
           sum(case when d.concept_set = 'oral_corticosteroid' then 1 else 0 end)
               as ocs_records
    from cohort as c
    inner join drugs as d
        on d.person_id = c.person_id
       and d.drug_exposure_start_date between c.index_date and c.followup_end_date
    group by c.person_id
),

visits as (
    select vo.person_id, cs.concept_set, vo.visit_start_date
    from {{ source('cdm', 'visit_occurrence') }} as vo
    inner join {{ ref('concept_sets') }} as cs on cs.concept_id = vo.visit_concept_id
    where cs.concept_set in ('inpatient_visit', 'emergency_visit')
),

followup_visits as (
    select c.person_id,
           sum(case when v.concept_set = 'inpatient_visit' then 1 else 0 end)
               as inpatient_visits,
           sum(case when v.concept_set = 'emergency_visit' then 1 else 0 end)
               as emergency_visits
    from cohort as c
    inner join visits as v
        on v.person_id = c.person_id
       and v.visit_start_date between c.index_date and c.followup_end_date
    group by c.person_id
)

select
    c.person_id,
    c.index_date,
    c.index_concept_id,
    -- The concept id when the vocabulary lacks the concept (a subset vocabulary can).
    coalesce(ic.concept_name, 'concept ' || cast(c.index_concept_id as string))
        as index_concept_name,
    c.age_at_index,
    case when c.age_at_index <= 4 then '0-4'
         when c.age_at_index <= 11 then '5-11'
         else '12-17' end as age_group,
    -- The two standard OMOP gender concepts; anything else, including 0 ("No matching
    -- concept") and unknown ids, is Unknown.
    case p.gender_concept_id when 8507 then 'MALE' when 8532 then 'FEMALE'
         else 'Unknown' end as sex,
    coalesce(p.race_source_value, 'Unknown') as race_source_value,
    year(c.index_date) as index_year,
    c.prior_observation_days,
    c.post_observation_days,
    coalesce(bc.allergic_rhinitis, 0) as allergic_rhinitis,
    coalesce(bc.atopic_dermatitis, 0) as atopic_dermatitis,
    coalesce(bc.acute_bronchitis, 0) as acute_bronchitis,
    coalesce(bc.pneumonia, 0) as pneumonia,
    case when coalesce(fd.ics_records, 0) > 0 then 1 else 0 end as ics_followup,
    coalesce(fd.ics_records, 0) as ics_records_followup,
    case when coalesce(fd.saba_records, 0) > 0 then 1 else 0 end as saba_followup,
    case when coalesce(fd.ocs_records, 0) > 0 then 1 else 0 end as ocs_followup,
    coalesce(fv.inpatient_visits, 0) as inpatient_visits_followup,
    coalesce(fv.emergency_visits, 0) as emergency_visits_followup
from cohort as c
inner join {{ source('cdm', 'person') }} as p on p.person_id = c.person_id
left join {{ source('cdm', 'concept') }} as ic on ic.concept_id = c.index_concept_id
left join baseline_conditions as bc on bc.person_id = c.person_id
left join followup_drugs as fd on fd.person_id = c.person_id
left join followup_visits as fv on fv.person_id = c.person_id
