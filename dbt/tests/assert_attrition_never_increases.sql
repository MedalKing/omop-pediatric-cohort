-- Each cohort step can only keep or remove persons.
select step, persons, removed
from {{ ref('cohort_attrition') }}
where removed < 0
