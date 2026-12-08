# Data quality and coverage checks

The checks run in the pipeline as the dbt model
[dq_results](../dbt/models/dq/dq_results.sql), modelled on the
[OHDSI Data Quality Dashboard](https://ohdsi.github.io/DataQualityDashboard/) (DQD) but much
smaller. Each check is one row: the number of rows that violate it, the number of rows it
was evaluated on, the percentage, a threshold, and whether it passed
(`pct_violated <= threshold_pct`). Results of the latest run are in the
[report](../reports/cohort_report.md#data-quality-checks).

**Severity.** `error` checks guard assumptions the cohort logic depends on (unique keys,
values that loaded, birth years, observation periods). If one fails, the dbt test
[assert_no_error_level_dq_failures](../dbt/tests/assert_no_error_level_dq_failures.sql)
fails and the job stops before the report. `warn` checks are reported with their numbers:
the cohort's joins are not broken by them, but anyone using the data should know.

## Checks

The categories follow Kahn et al.'s harmonised data quality framework, as DQD does, plus
observation-period coverage. "Event tables" are `visit_occurrence`, `condition_occurrence`,
`drug_exposure`, `procedure_occurrence`, `measurement` and `observation`.

| Check | Category | Tables | Severity, threshold | What it checks |
| --- | --- | --- | --- | --- |
| `load_fields_present` | Conformance | all loaded | warn, 0% | Every CDM v5.4 field was in the source file (the loader adds missing optional fields as null and fails on missing required ones). |
| `load_values_cast` | Conformance | all loaded | error, 0% | Every non-blank value cast to its CDM v5.4 type. |
| `primary_key_unique` | Conformance | person, observation_period, event tables | error, 0% | The primary key is unique and not null. |
| `person_exists` | Conformance | observation_period, death, event tables | warn, 0% | `person_id` refers to a person. |
| `visit_exists` | Conformance | event tables except visits | warn, 0% | A non-null `visit_occurrence_id` refers to a visit. |
| `concept_exists` | Conformance | event tables; person gender, race, ethnicity | warn, 0% | A non-zero concept id refers to a row in `concept`. |
| `standard_concept_in_domain` | Conformance | visits, conditions, drugs | warn, 0% | The concept is standard and in the table's domain. |
| `concept_mapped` | Completeness | event tables | warn, 5% | Records are mapped (concept id is not 0): the "unmapped concepts" check. |
| `gender_recorded` | Completeness | person | warn, 0% | Gender is recorded. |
| `year_of_birth_recorded` | Completeness | person | error, 0% | Year of birth is recorded. |
| `person_has_observation_period` | Completeness | observation_period | error, 0% | Every person has at least one observation period. |
| `year_of_birth_plausible` | Plausibility | person | warn, 0% | Year of birth between 1850 and now. |
| `after_birth` | Plausibility | observation_period, event tables | warn, 1% | Start dates are not before the date of birth. |
| `end_not_before_start` | Plausibility | observation_period (error, 0%), events with an end date (warn, 1%) | | End date is not before start date. |
| `before_death` | Plausibility | visits, conditions, drugs | warn, 1% | Not later than 60 days after death (DQD's convention). |
| `not_in_future` | Plausibility | observation_period, event tables | warn, 0% | Dates are not in the future. |
| `observation_periods_disjoint` | Plausibility | observation_period | warn, 0% | A person's observation periods do not overlap. |
| `within_observation_period` | Coverage | visits, conditions, drugs, procedures | warn, 5% | Records fall inside one of the person's observation periods. |

Thresholds follow DQD's defaults where it has an equivalent (for example 1% for
plausibility of dates, 5% for unmapped records) and are 0% otherwise. They are
parameters of a check, not facts about the data: a study would agree on them for its
question.

[coverage_summary](../dbt/models/dq/coverage_summary.sql) adds descriptive coverage for a
paediatric question: how many persons are observed from birth, the person-years observed
before age 18, the calendar years covered, which visit types exist at all, and how many
condition records link to a visit.

## Other tests

dbt also runs schema tests (unique, not null, relationships, accepted values, ranges) and
singular tests on the cohort itself:

- [assert_attrition_never_increases](../dbt/tests/assert_attrition_never_increases.sql)
- [assert_attrition_matches_cohort](../dbt/tests/assert_attrition_matches_cohort.sql):
  attrition, cohort table, variables and Table 1 agree on N.
- [assert_table1_categories_sum_to_n](../dbt/tests/assert_table1_categories_sum_to_n.sql)
- [assert_site_export_has_no_small_counts](../dbt/tests/assert_site_export_has_no_small_counts.sql)
- [assert_federated_sum_matches_pooled](../dbt/tests/assert_federated_sum_matches_pooled.sql)

The Python tests run the whole dbt project on DuckDB against a hand-made fixture of ten
persons, each built to test one rule ([tests/fixture_cdm.py](../tests/fixture_cdm.py)), and
check the attrition, the cohort, the variables and the data quality flags against known
answers.

## What these checks don't cover

DQD runs several thousand checks across every table and field, including value ranges
for measurements against clinical limits and per-concept plausibility (for example
pregnancy codes only for females). This is a small, readable subset chosen for what the
cohort uses. Checks against an external reference (does the asthma prevalence look like
the population's?) are discussed in the README's limitations rather than automated.
