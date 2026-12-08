#!/usr/bin/env bash
# The whole pipeline without Databricks: download and verify the dataset, load it into a
# DuckDB file, run the dbt project (pooled, both simulated sites, coordinator) and write
# the report to reports/local_report.md. Spark is not used: the DuckDB loader follows the
# same CDM v5.4 rules as the Spark loader the job runs.
set -euo pipefail
cd "$(dirname "$0")/.."
raw=data/raw
db=data/omop.duckdb
export DBT_DUCKDB_PATH="$PWD/$db"

dir=$(python -c "from pathlib import Path; from omop_cohort.ingest import ingest; print(ingest(Path('$raw')))" | tail -1)
rm -f "$db"
python -m omop_cohort.local_duckdb --raw-dir "$dir" --db "$db" --sites omop_site_a,omop_site_b >/dev/null

cd dbt
dbt build --target duckdb --profiles-dir . --exclude tag:federated
for site in a b; do
  dbt build --target duckdb --profiles-dir . --select tag:cohort --indirect-selection cautious \
    --vars "{cdm_schema: omop_site_$site, results_schema: omop_site_${site}_results, site_id: site_$site}"
done
dbt build --target duckdb --profiles-dir . --select tag:federated
cd ..
python -m omop_cohort.report --duckdb "$db" --run "local DuckDB run" --out reports/local_report.md
