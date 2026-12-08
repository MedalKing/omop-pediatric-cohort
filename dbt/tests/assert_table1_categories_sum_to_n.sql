-- Every categorical section of Table 1 adds up to the cohort size.
with n as (
    select n from {{ ref('cohort_table1') }} where section = 'Cohort'
),

sections as (
    select section, sum(n) as total
    from {{ ref('cohort_table1') }}
    where section_order between 11 and 19
    group by section
)

select s.section, s.total, n.n
from sections as s
cross join n
where s.total <> n.n
