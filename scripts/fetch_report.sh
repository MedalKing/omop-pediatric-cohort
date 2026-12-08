#!/usr/bin/env bash
# Copy the report that the job's last task wrote to the volume into reports/.
# Needs the Databricks CLI with DATABRICKS_HOST and DATABRICKS_TOKEN (or a profile).
set -euo pipefail
volume="${1:-/Volumes/workspace/omop_raw/files}"
cd "$(dirname "$0")/.."
databricks fs cp --overwrite "dbfs:${volume}/reports/cohort_report.md" reports/cohort_report.md
echo "reports/cohort_report.md updated"
