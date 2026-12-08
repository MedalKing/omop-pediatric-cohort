# Cohort definition: paediatric asthma, first diagnosis

Written the way an OHDSI (ATLAS) cohort definition is described: concept sets, entry
event, inclusion rules, cohort exit. The SQL is in [dbt/models/cohort/](../dbt/models/cohort/);
the parameters (ages, observation days) are dbt variables in
[dbt/dbt_project.yml](../dbt/dbt_project.yml). Counts per step from the latest run are in
the [report](../reports/cohort_report.md#attrition).

| | |
| --- | --- |
| Cohort id | 1 (`asthma_cohort.cohort_definition_id`) |
| Population | Children and adolescents with a first recorded asthma diagnosis at 0–17 years |
| Data | OMOP CDM v5.4 tables (`condition_occurrence`, `observation_period`, `person`, vocabulary) |
| Output | `asthma_cohort`: `cohort_definition_id`, `subject_id`, `cohort_start_date`, `cohort_end_date` |

## Concept sets

Defined in [dbt/seeds/concept_set_items.csv](../dbt/seeds/concept_set_items.csv) and
resolved by [concept_sets.sql](../dbt/models/cohort/concept_sets.sql): each item plus, when
`include_descendants` is true, every descendant in `concept_ancestor`; items with
`is_excluded` true are removed with their descendants. Codes are SNOMED CT (conditions),
RxNorm (drugs) and the OMOP Visit vocabulary.

| Concept set | Item (concept_id, code) | Descendants | Used for |
| --- | --- | --- | --- |
| asthma | 317009 Asthma, SNOMED 195967001 | yes | entry event |
| cystic_fibrosis | 441267 Cystic fibrosis, SNOMED 190905008 | yes | exclusion |
| allergic_rhinitis | 257007 Allergic rhinitis, SNOMED 61582004 | yes | variable |
| atopic_dermatitis | 133834 Atopic dermatitis, SNOMED 24079001 | yes | variable |
| acute_bronchitis | 260139 Acute bronchitis, SNOMED 10509002 | yes | variable |
| pneumonia | 255848 Pneumonia, SNOMED 233604007 | yes | variable |
| inhaled_corticosteroid | 1149380 fluticasone (ingredient), RxNorm 41126 | yes | variable |
| short_acting_beta_agonist | 1154343 albuterol (ingredient), RxNorm 435 | yes | variable |
| oral_corticosteroid | 1551099 prednisone (ingredient), RxNorm 8640 | yes | variable |
| inpatient_visit | 9201 Inpatient Visit; 262 ER and Inpatient Visit | yes | variable |
| emergency_visit | 9203 Emergency Room Visit; 262 ER and Inpatient Visit | yes | variable |

In this dataset the asthma set resolves to Asthma (317009) and Childhood asthma (4051466,
SNOMED 233678006). The data's vocabulary is the subset of concepts its records use, so
some sets resolve to fewer members than they would against a full vocabulary. Two
consequences worth knowing before reusing these sets on real data:

- **Inhaled corticosteroids** are only fluticasone here, because it is the only inhaled
  corticosteroid in the data. With a full vocabulary the set should list every inhaled
  corticosteroid ingredient (or use the ATC class R03BA) and exclude nasal and topical
  forms, which share the ingredient.
- **Allergic rhinitis** (257007) is in `concept_ancestor` but not in the `concept` table
  of this data; its three descendants that occur in the data are.

## Entry event

The person's **first-ever** condition record in the *asthma* concept set (earliest
`condition_start_date`; ties broken by `condition_occurrence_id`). Its date is the
**index date**. Only the first diagnosis counts, so a person diagnosed first as an adult
does not enter later as a child, and nobody enters twice.

## Inclusion rules

Applied in this order; the attrition table counts the persons left after each.

1. **Index date within an observation period.** The index date lies between
   `observation_period_start_date` and `observation_period_end_date` of one of the
   person's observation periods. A record outside observed time is not a usable entry.
2. **Aged 0–17 on the index date.** Age in completed years from the date of birth
   (`birth_datetime`, or year/month/day of birth); a person is 18 from their 18th birthday.
3. **At least 365 days of observation before the index date**, in the same observation
   period. A look-back window for baseline variables and to make "first diagnosis" more
   likely to be first. For children this also removes those diagnosed in their first year
   of life, which a study might want to handle differently.
4. **At least 365 days of observation after the index date**, in the same period, so the
   follow-up window is fully observed. This conditions on remaining in the data for a year
   (no death or moving away), which a study of outcomes would have to justify.
5. **Exclusion: no cystic fibrosis** diagnosis on or before the index date. Cystic
   fibrosis causes airway disease that is not asthma and is treated differently. (There
   are no cystic fibrosis records in this dataset, so the rule removes nobody here; the
   fixture tests show that it works.)

## Cohort exit

`cohort_end_date` = index date + 365 days: a fixed follow-up window, which rule 4 keeps
inside observation. The follow-up variables use the window from the index date to the
exit date, both included.

## What this definition is not

It is a demonstration of how a cohort is specified, built and checked, on synthetic data.
A clinical study would refine it with clinicians: for example require a second diagnosis
or an asthma drug to confirm the diagnosis, handle wheeze in infants, and validate the
phenotype against chart review or a reference standard.
