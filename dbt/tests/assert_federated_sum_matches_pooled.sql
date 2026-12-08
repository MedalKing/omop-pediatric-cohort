-- Simulation check only possible here: the sites partition one database, so the sum of
-- their unsuppressed attrition counts must equal the pooled run's counts. A real
-- federated network has no pooled data to compare with.
{{ config(tags=['federated']) }}
select f.sort_order, f.label, f.total_n, p.persons
from {{ ref('federated_summary') }} as f
inner join {{ ref('cohort_attrition') }} as p on p.step = f.sort_order
where f.kind = 'attrition'
  and f.total_n is not null
  and f.total_n <> p.persons
