# omop-pediatric-cohort

A paediatric research cohort built on the OMOP Common Data Model, in Databricks, from
**synthetic** patient data. It loads a public Synthea-generated OMOP dataset into Delta
tables, defines a cohort of children with a first asthma diagnosis the way an OHDSI cohort
definition is written, derives documented research variables, checks the source data's
quality and coverage, and writes a cohort report with an attrition table and a "Table 1".
One Databricks job, deployed with an Asset Bundle, runs it end to end.

It is a small portfolio project: about two days of work, built with AI coding agents
(Claude Code). No real patient data is used anywhere, and the results say nothing about
real patients.

## Results

From job run __RUN__ on Databricks (Free Edition, serverless and a SQL warehouse); the
full report is [reports/cohort_report.md](reports/cohort_report.md).

__RESULTS__

## How it works

```
GitHub (OHDSI/EunomiaDatasets, pinned commit)
  │  ingest: download, verify SHA-256, unpack            → UC volume  omop_raw.files   (raw CSV)
  │  load:   PySpark, cast to the CDM v5.4 field spec    → Delta      omop_cdm.*       (13 CDM tables + load log)
  │          split persons into two simulated sites      → Delta      omop_site_a.*, omop_site_b.*
  │  dbt_build (SQL warehouse):
  │     pooled:  data quality checks, coverage, concept sets, cohort, variables, Table 1, tests
  │     site A, site B: the same cohort models, unchanged  → omop_site_{a,b}_results.*
  │     coordinator: reads only the sites' aggregate exports → omop_results.federated_summary
  │  report: Markdown from the result tables             → UC volume  omop_raw.files/reports
```

| Step | Code |
| --- | --- |
| Dataset pin (URL, commit, SHA-256, licence) | [src/omop_cohort/source.py](src/omop_cohort/source.py) |
| Raw layer: download, verify, unpack; idempotent | [src/omop_cohort/ingest.py](src/omop_cohort/ingest.py) |
| OMOP layer: CSV → Delta per CDM v5.4 table, typed from the official field spec; load log | [src/omop_cohort/load.py](src/omop_cohort/load.py), [cdm.py](src/omop_cohort/cdm.py) |
| Concept sets with descendants via `concept_ancestor` | [dbt/seeds/concept_set_items.csv](dbt/seeds/concept_set_items.csv), [concept_sets.sql](dbt/models/cohort/concept_sets.sql) |
| Cohort: entry event, inclusion rules, attrition, cohort table | [dbt/models/cohort/](dbt/models/cohort/), definition in [docs/cohort_definition.md](docs/cohort_definition.md) |
| Research variables and Table 1 | [cohort_variables.sql](dbt/models/cohort/cohort_variables.sql), [cohort_table1.sql](dbt/models/cohort/cohort_table1.sql), [docs/variables.md](docs/variables.md) |
| Data quality and coverage checks | [dbt/models/dq/](dbt/models/dq/), [docs/data_quality.md](docs/data_quality.md) |
| Federated-style demo (simulation) | [site_export.sql](dbt/models/cohort/site_export.sql), [federated_summary.sql](dbt/models/federated/federated_summary.sql), [docs/federated.md](docs/federated.md) |
| Report | [src/omop_cohort/report.py](src/omop_cohort/report.py) |
| Job and bundle | [databricks.yml](databricks.yml), [resources/omop_pipeline.job.yml](resources/omop_pipeline.job.yml) |

Every step can be re-run: the ingest skips a dataset whose manifest and checksum are
already in the volume, the load overwrites its tables, and dbt rebuilds its models.

The dbt SQL sticks to what both Databricks SQL and DuckDB support (plus dbt's
cross-database macros), so the same models also run locally and in CI on DuckDB.

## Tests and CI

- **Python tests** ([tests/](tests/)): the ingest (checksum, unpacking, re-runs), the Spark
  loader on local Spark with Delta (types, dropped fields, cast failures, site split), and
  the report.
- **The dbt project on a fixture with known answers**
  ([tests/test_dbt_fixture.py](tests/test_dbt_fixture.py)): ten hand-made persons, each
  built to test one rule (age 17 vs. 18 on the index day, too little observation before or
  after, cystic fibrosis before vs. after the index date, a descendant concept as the first
  diagnosis, a diagnosis outside observation). The whole dbt project runs on DuckDB,
  including both site runs and the coordinator, and the tests compare attrition, cohort,
  variables and data quality flags with the expected values.
- **dbt tests** in the pipeline: schema tests and singular tests (attrition never
  increases; attrition, cohort, variables and Table 1 agree on N; Table 1 categories add
  up; no small counts leave a site; site sums equal the pooled counts), and the
  error-level data quality checks.
- **GitHub Actions** ([.github/workflows/ci.yml](.github/workflows/ci.yml)): ruff, pytest
  (Python 3.12 and JDK 17, as on Databricks serverless), and `dbt parse` with the
  Databricks adapter.

## Running it

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), and for the Spark tests a
JDK 17.

```bash
uv venv -p 3.12 && uv pip install -e '.[dev]'
pytest                       # Python tests, and dbt on DuckDB against the fixture
scripts/run_local.sh         # the whole pipeline on DuckDB -> reports/local_report.md
```

On Databricks (the workspace comes from `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, or a
CLI profile; the job uses serverless compute and the SQL warehouse named in
`databricks.yml`):

```bash
databricks bundle deploy
databricks bundle run omop_pipeline
scripts/fetch_report.sh      # copy the report from the volume into reports/
```

Schemas, the catalog and the warehouse are bundle variables in
[databricks.yml](databricks.yml). A run on the Free Edition workspace took about
__DURATION__ minutes, most of it the dbt task on the small SQL warehouse.

## Data and licences

- **Dataset:** OHDSI Eunomia "GiBleed", CDM v5.5 export
  ([OHDSI/EunomiaDatasets](https://github.com/OHDSI/EunomiaDatasets), Apache License 2.0),
  pinned to commit `3d349dc` and SHA-256 `341fe73f…`. 2,694 synthetic persons generated with
  [Synthea](https://github.com/synthetichealth/synthea) (Apache License 2.0) and converted
  with ETL-Synthea, with the subset of the OMOP vocabulary that its records use. The data
  is not committed to this repository: the pipeline downloads and verifies it.
- **CDM v5.5 → v5.4:** the tables used have the same fields in v5.4 and v5.5 except a few
  extra v5.5 fields in `measurement`, `observation` and `cdm_source`, which the loader
  drops and logs. Everything is loaded to the CDM v5.4 field specification.
- **CDM specification:** [src/omop_cohort/cdm_v54_fields.csv](src/omop_cohort/cdm_v54_fields.csv)
  is a subset of `OMOP_CDMv5.4_Field_Level.csv` from
  [OHDSI/CommonDataModel](https://github.com/OHDSI/CommonDataModel) (Apache License 2.0).
- **This repository:** MIT ([LICENSE](LICENSE)).

**Why this dataset.** I first looked at the larger Synthea OMOP sets that OHDSI's
CDMConnector hosts (10,000 persons each). Their condition tables turned out to contain only
a handful of cardiovascular concepts and no asthma at all, so they could not support a
paediatric respiratory cohort. GiBleed is smaller but has the full set of Synthea's
childhood conditions, and every person is observed from birth.

## Limitations

- **Synthetic data.** Every number here describes Synthea's simulation, not patients.
  Synthea generates people from US demographic statistics and moves them through
  hand-written disease and care modules. Its asthma module gives a diagnosis in early
  childhood and then guideline care, so every simulated child in the cohort is aged 2–4 at
  diagnosis and receives an inhaled corticosteroid and a reliever. Real data would show
  later onset, diagnostic uncertainty, non-adherence and differences between services.
- **This extract's coverage.** The persons were born 1908–1986 and are observed from birth
  to their last record (at the latest 2019), so the index dates fall between 1914 and 1988. `visit_occurrence` holds
  only inpatient visits (no outpatient or emergency visits), and almost no condition or
  drug record links to a visit; the visit variables are near zero for that reason. The
  data quality checks report these findings; they would need to be resolved before using
  such data for visit-based outcomes.
- **Small cohort.** __COHORT__ persons. Enough to show the method and the report, too few
  for any estimate.
- **Vocabulary subset.** Only the concepts the data uses are present, so some concept sets
  resolve to fewer members than against a full vocabulary (see
  [docs/cohort_definition.md](docs/cohort_definition.md#concept-sets)).
- **Simplified definition.** The cohort definition is a demonstration; a study would
  refine and validate it with clinicians.
- **The federated part is a simulation** inside one workspace, on two halves of one
  database ([docs/federated.md](docs/federated.md)).
- **Smaller than DQD.** The data quality checks are a readable subset of what the OHDSI
  Data Quality Dashboard runs.
