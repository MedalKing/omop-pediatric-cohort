-- Data quality checks on the loaded OMOP CDM, one row per check, in the spirit of the
-- OHDSI Data Quality Dashboard (Kahn framework: conformance, completeness,
-- plausibility) plus observation-period coverage. docs/data_quality.md lists them.
-- For every check, num_denominator_rows counts the same unit as num_violated_rows and
-- only the rows the check can be evaluated on; a check with no such rows is
-- "not evaluable", not passed.
--   severity = error: the cohort logic would be wrong if this failed (duplicate keys,
--                     values that did not load, missing birth years or observation
--                     periods); tests/assert_no_error_level_dq_failures.sql stops the run.
--   severity = warn:  reported with its result. Rows that break these are left out by
--                     the cohort's joins or do not affect it, but a study should know.
{%- set events = [
    {'table': 'visit_occurrence', 'id': 'visit_occurrence_id', 'start': 'visit_start_date',
     'end': 'visit_end_date', 'concept': 'visit_concept_id', 'domain': 'Visit'},
    {'table': 'condition_occurrence', 'id': 'condition_occurrence_id',
     'start': 'condition_start_date', 'end': 'condition_end_date',
     'concept': 'condition_concept_id', 'domain': 'Condition'},
    {'table': 'drug_exposure', 'id': 'drug_exposure_id', 'start': 'drug_exposure_start_date',
     'end': 'drug_exposure_end_date', 'concept': 'drug_concept_id', 'domain': 'Drug'},
    {'table': 'procedure_occurrence', 'id': 'procedure_occurrence_id',
     'start': 'procedure_date', 'end': 'procedure_end_date',
     'concept': 'procedure_concept_id', 'domain': 'Procedure'},
    {'table': 'measurement', 'id': 'measurement_id', 'start': 'measurement_date',
     'end': none, 'concept': 'measurement_concept_id', 'domain': 'Measurement'},
    {'table': 'observation', 'id': 'observation_id', 'start': 'observation_date',
     'end': none, 'concept': 'observation_concept_id', 'domain': 'Observation'},
] -%}
{%- set op = source('cdm', 'observation_period') -%}
{%- set person = source('cdm', 'person') -%}
{%- set concept = source('cdm', 'concept') -%}
{%- set log = source('cdm', 'etl_load_log') %}

with checks as (

-- Conformance ------------------------------------------------------------------------
{{ dq_check('load_fields_present', 'Conformance', 'all', 'all',
    'Every CDM v5.4 field exists in the source file (missing optional fields were added as null)',
    'warn', 0,
    'select coalesce(sum(missing_field_count), 0) from ' ~ log,
    'select coalesce(sum(cdm_fields), 0) from ' ~ log) }}
union all
{{ dq_check('load_values_cast', 'Conformance', 'all', 'all',
    'Every non-blank source value of a non-text field casts to its CDM v5.4 data type',
    'error', 0,
    'select coalesce(sum(cast_failure_count), 0) from ' ~ log,
    'select coalesce(sum(checked_value_count), 0) from ' ~ log) }}
{%- for t in [{'table': 'person', 'id': 'person_id'},
              {'table': 'observation_period', 'id': 'observation_period_id'}] + events %}
union all
{{ dq_check('primary_key_unique', 'Conformance', t.table, t.id,
    'The primary key ' ~ t.id ~ ' is not null and not shared with another row',
    'error', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' where ' ~ t.id ~ ' is null or '
        ~ t.id ~ ' in (select ' ~ t.id ~ ' from ' ~ source('cdm', t.table) ~ ' group by '
        ~ t.id ~ ' having count(*) > 1)',
    'select count(*) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
{%- for t in [{'table': 'observation_period'}, {'table': 'death'}] + events %}
union all
{{ dq_check('person_exists', 'Conformance', t.table, 'person_id',
    'person_id refers to a row in person',
    'warn', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t left join ' ~ person
        ~ ' as p on p.person_id = t.person_id where p.person_id is null',
    'select count(*) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
{%- for t in events if t.table != 'visit_occurrence' %}
union all
{{ dq_check('visit_exists', 'Conformance', t.table, 'visit_occurrence_id',
    'A non-null visit_occurrence_id refers to a row in visit_occurrence',
    'warn', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t left join '
        ~ source('cdm', 'visit_occurrence') ~ ' as v on v.visit_occurrence_id = t.visit_occurrence_id'
        ~ ' where t.visit_occurrence_id is not null and v.visit_occurrence_id is null',
    'select count(visit_occurrence_id) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
{%- for t in events + [{'table': 'person', 'concept': 'gender_concept_id'},
                       {'table': 'person', 'concept': 'race_concept_id'},
                       {'table': 'person', 'concept': 'ethnicity_concept_id'}] %}
union all
{{ dq_check('concept_exists', 'Conformance', t.table, t.concept,
    'A non-zero ' ~ t.concept ~ ' refers to a row in concept',
    'warn', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t left join ' ~ concept
        ~ ' as c on c.concept_id = t.' ~ t.concept
        ~ ' where t.' ~ t.concept ~ ' <> 0 and c.concept_id is null',
    'select count(*) from ' ~ source('cdm', t.table) ~ ' where ' ~ t.concept ~ ' <> 0') }}
{%- endfor %}
{%- for t in events if t.table in ('visit_occurrence', 'condition_occurrence', 'drug_exposure') %}
union all
{{ dq_check('standard_concept_in_domain', 'Conformance', t.table, t.concept,
    'A non-zero ' ~ t.concept ~ ' found in concept is a standard concept of the '
        ~ t.domain ~ ' domain',
    'warn', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join ' ~ concept
        ~ ' as c on c.concept_id = t.' ~ t.concept ~ ' where t.' ~ t.concept ~ ' <> 0'
        ~ " and (coalesce(c.standard_concept, '') <> 'S' or c.domain_id <> '" ~ t.domain ~ "')",
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join ' ~ concept
        ~ ' as c on c.concept_id = t.' ~ t.concept ~ ' where t.' ~ t.concept ~ ' <> 0') }}
{%- endfor %}

-- Completeness -----------------------------------------------------------------------
{%- for table in ['person', 'observation_period', 'visit_occurrence', 'condition_occurrence',
                  'drug_exposure', 'procedure_occurrence', 'measurement', 'observation',
                  'death'] %}
union all
{{ dq_check('required_fields_not_null', 'Completeness', table, 'required fields',
    'Fields the CDM v5.4 specification marks required are not null',
    'error', 0,
    "select coalesce(sum(required_null_count), 0) from " ~ log ~ " where table_name = '" ~ table ~ "'",
    "select coalesce(sum(required_value_count), 0) from " ~ log ~ " where table_name = '" ~ table ~ "'") }}
{%- endfor %}
union all
{{ dq_check('birth_date_complete', 'Completeness', 'person', 'birth_datetime',
    'The full date of birth is known (birth_datetime, or month and day of birth); otherwise age is computed from 1 January or the 1st of the month',
    'warn', 0,
    'select count(*) from ' ~ person
        ~ ' where birth_datetime is null and (month_of_birth is null or day_of_birth is null)',
    'select count(*) from ' ~ person) }}
{%- for t in events %}
union all
{{ dq_check('concept_mapped', 'Completeness', t.table, t.concept,
    'Records mapped to a standard concept (' ~ t.concept ~ ' is not 0)',
    'warn', 5,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' where coalesce(' ~ t.concept ~ ', 0) = 0',
    'select count(*) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
union all
{{ dq_check('gender_recorded', 'Completeness', 'person', 'gender_concept_id',
    'gender_concept_id is recorded (not null or 0)',
    'warn', 0,
    'select count(*) from ' ~ person ~ ' where coalesce(gender_concept_id, 0) = 0',
    'select count(*) from ' ~ person) }}
union all
{{ dq_check('year_of_birth_recorded', 'Completeness', 'person', 'year_of_birth',
    'year_of_birth is recorded (age-based rules need it)',
    'error', 0,
    'select count(*) from ' ~ person ~ ' where year_of_birth is null',
    'select count(*) from ' ~ person) }}
union all
{{ dq_check('person_has_observation_period', 'Completeness', 'observation_period', 'person_id',
    'Every person has at least one observation period',
    'error', 0,
    'select count(*) from ' ~ person ~ ' as p left join (select distinct person_id from '
        ~ op ~ ') as o on o.person_id = p.person_id where o.person_id is null',
    'select count(*) from ' ~ person) }}

-- Plausibility -----------------------------------------------------------------------
union all
{{ dq_check('year_of_birth_plausible', 'Plausibility', 'person', 'year_of_birth',
    'year_of_birth is between 1850 and the current year',
    'warn', 0,
    'select count(*) from ' ~ person
        ~ ' where year_of_birth < 1850 or year_of_birth > year(current_date)',
    'select count(year_of_birth) from ' ~ person) }}
{%- for t in [{'table': 'observation_period', 'start': 'observation_period_start_date'}] + events %}
union all
{{ dq_check('after_birth', 'Plausibility', t.table, t.start,
    t.start ~ ' is on or after the date of birth (rows of persons in person)',
    'warn', 1,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join ' ~ person
        ~ ' as p on p.person_id = t.person_id where t.' ~ t.start ~ ' < ' ~ birth_date('p'),
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join ' ~ person
        ~ ' as p on p.person_id = t.person_id') }}
{%- endfor %}
{%- for t in [{'table': 'observation_period', 'start': 'observation_period_start_date',
               'end': 'observation_period_end_date'}] + events if t.end %}
union all
{{ dq_check('end_not_before_start', 'Plausibility', t.table, t.end,
    t.end ~ ' is not before ' ~ t.start,
    'error' if t.table == 'observation_period' else 'warn',
    0 if t.table == 'observation_period' else 1,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' where ' ~ t.end ~ ' < ' ~ t.start,
    'select count(' ~ t.end ~ ') from ' ~ source('cdm', t.table)) }}
{%- endfor %}
{%- for t in events if t.table in ('visit_occurrence', 'condition_occurrence', 'drug_exposure') %}
union all
{{ dq_check('before_death', 'Plausibility', t.table, t.start,
    t.start ~ ' is no later than 60 days after death (rows of persons with a death record)',
    'warn', 1,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join '
        ~ source('cdm', 'death') ~ ' as d on d.person_id = t.person_id where t.' ~ t.start
        ~ ' > ' ~ dbt.dateadd('day', 60, 'd.death_date'),
    'select count(*) from ' ~ source('cdm', t.table) ~ ' as t inner join '
        ~ source('cdm', 'death') ~ ' as d on d.person_id = t.person_id') }}
{%- endfor %}
{%- for t in [{'table': 'observation_period', 'start': 'observation_period_end_date'}] + events %}
union all
{{ dq_check('not_in_future', 'Plausibility', t.table, t.start,
    t.start ~ ' is not in the future',
    'warn', 0,
    'select count(*) from ' ~ source('cdm', t.table) ~ ' where ' ~ t.start ~ ' > current_date',
    'select count(*) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
union all
{{ dq_check('observation_periods_disjoint', 'Plausibility', 'observation_period',
    'observation_period_start_date',
    "A person's observation periods do not overlap",
    'warn', 0,
    'select count(distinct a.observation_period_id) from ' ~ op ~ ' as a inner join ' ~ op
        ~ ' as b on a.person_id = b.person_id'
        ~ ' and a.observation_period_id <> b.observation_period_id'
        ~ ' and a.observation_period_start_date <= b.observation_period_end_date'
        ~ ' and b.observation_period_start_date <= a.observation_period_end_date',
    'select count(*) from ' ~ op) }}

-- Coverage ---------------------------------------------------------------------------
{%- for t in events if t.table in ('visit_occurrence', 'condition_occurrence', 'drug_exposure',
                                   'procedure_occurrence') %}
union all
{{ dq_check('within_observation_period', 'Coverage', t.table, t.start,
    "The record falls within one of the person's observation periods",
    'warn', 5,
    '(select count(*) from ' ~ source('cdm', t.table) ~ ') - (select count(distinct t.'
        ~ t.id ~ ') from ' ~ source('cdm', t.table) ~ ' as t inner join ' ~ op
        ~ ' as o on o.person_id = t.person_id and t.' ~ t.start
        ~ ' between o.observation_period_start_date and o.observation_period_end_date)',
    'select count(*) from ' ~ source('cdm', t.table)) }}
{%- endfor %}
)

select
    row_number() over (order by category, check_id, cdm_table, cdm_field) as check_number,
    checks.*,
    round(100.0 * num_violated_rows / nullif(num_denominator_rows, 0), 3) as pct_violated,
    case when coalesce(num_denominator_rows, 0) = 0 then 'not evaluable'
         when 100.0 * num_violated_rows / num_denominator_rows <= threshold_pct then 'pass'
         else 'fail' end as status,
    -- null when the check could not be evaluated (no rows to evaluate it on)
    case when coalesce(num_denominator_rows, 0) = 0 then null
         else 100.0 * num_violated_rows / num_denominator_rows <= threshold_pct end as passed
from checks
