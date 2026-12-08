# Research variables

One row per cohort member in `cohort_variables`
([dbt/models/cohort/cohort_variables.sql](../dbt/models/cohort/cohort_variables.sql)); the
report's Table 1 ([cohort_table1.sql](../dbt/models/cohort/cohort_table1.sql)) summarises
them. Concept sets are described in [cohort_definition.md](cohort_definition.md#concept-sets).

Time windows, relative to the index date (day 0):

- **Baseline:** any time before the index date, day 0 included. This is the person's whole
  recorded history, not only the 365 days of observation the cohort requires, so a child
  with a longer history has more chance of a recorded comorbidity. A study would usually
  fix the window (for example 365 days) to make members comparable.
- **Follow-up:** day 0 to day 365 (the cohort exit date), both included.

Table 1 shows continuous variables as median [IQR] and range (minimum–maximum).

| Variable | Type | Source table(s) | Concepts | Logic |
| --- | --- | --- | --- | --- |
| `person_id` | id | `asthma_cohort` | | Cohort member (`subject_id`). |
| `index_date` | date | `condition_occurrence` | asthma | First recorded asthma diagnosis (cohort start). |
| `index_concept_id`, `index_concept_name` | concept | `condition_occurrence`, `concept` | asthma | The concept recorded on the index date (Asthma or a descendant, such as Childhood asthma); "concept *id*" if the vocabulary has no row for it. |
| `age_at_index` | integer, years | `person` | | Completed years from the date of birth to the index date. |
| `age_group` | category | derived | | 0–4, 5–11, 12–17 years. |
| `sex` | category | `person` | `gender_concept_id` | MALE (8507), FEMALE (8532), else Unknown (including 0 and other concepts). |
| `race_source_value` | category | `person` | | Synthea's race value. The race concepts (`race_concept_id`) are not in this data's `concept` table, so the source value is used; see the data quality report. |
| `index_year` | integer | derived | | Calendar year of the index date. |
| `prior_observation_days` | integer, days | `observation_period` | | Days from the start of the observation period to the index date. |
| `post_observation_days` | integer, days | `observation_period` | | Days from the index date to the end of the observation period. |
| `allergic_rhinitis` | 0/1 | `condition_occurrence` | allergic_rhinitis | Any record in the baseline window. |
| `atopic_dermatitis` | 0/1 | `condition_occurrence` | atopic_dermatitis | Any record in the baseline window. |
| `acute_bronchitis` | 0/1 | `condition_occurrence` | acute_bronchitis | Any record in the baseline window. |
| `pneumonia` | 0/1 | `condition_occurrence` | pneumonia | Any record in the baseline window. |
| `ics_followup` | 0/1 | `drug_exposure` | inhaled_corticosteroid | Any exposure starting in follow-up. |
| `ics_records_followup` | count | `drug_exposure` | inhaled_corticosteroid | Number of such exposure records. |
| `saba_followup` | 0/1 | `drug_exposure` | short_acting_beta_agonist | Any exposure starting in follow-up. |
| `ocs_followup` | 0/1 | `drug_exposure` | oral_corticosteroid | Any exposure starting in follow-up. |
| `inpatient_visits_followup` | count | `visit_occurrence` | inpatient_visit | Visits starting in follow-up. |
| `emergency_visits_followup` | count | `visit_occurrence` | emergency_visit | Visits starting in follow-up. An "ER and inpatient" visit (262) counts in both. |

## Caveats specific to this data

- **Visits.** `visit_occurrence` in this dataset holds only inpatient visits: there are no
  outpatient or emergency visits at all, and almost no condition or drug record links to a
  visit that exists (see [the report's coverage section](../reports/cohort_report.md#coverage)).
  The visit variables are therefore close to zero by construction, not because the
  simulated children had no emergency care. In real data these would be among the most
  important outcome variables, and they would need the source's visit coverage checked first.
- **Drugs.** Synthea follows care guidelines deterministically, so every simulated child
  with asthma gets an inhaled corticosteroid and a reliever. Real prescribing and
  dispensing would show the variation a study is interested in.
- **Missing means absent.** As usual with records-based data, "no record" is coded 0: it
  means not recorded, not proven absent.
