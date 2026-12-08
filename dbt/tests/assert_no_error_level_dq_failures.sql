-- Stops the run when a data quality check of severity "error" fails: the cohort would
-- be built on data that breaks its assumptions. Warn-level failures are reported only.
select check_id, cdm_table, cdm_field, num_violated_rows, pct_violated
from {{ ref('dq_results') }}
where severity = 'error' and status = 'fail'
