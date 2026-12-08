-- The last attrition step, the cohort table, the variables and Table 1 agree on N.
with last_step as (
    select persons from {{ ref('cohort_attrition') }}
    where step = (select max(step) from {{ ref('cohort_attrition') }})
),

counts as (
    select
        (select persons from last_step) as attrition_n,
        (select count(*) from {{ ref('asthma_cohort') }}) as cohort_n,
        (select count(*) from {{ ref('cohort_variables') }}) as variables_n,
        (select n from {{ ref('cohort_table1') }} where section = 'Cohort') as table1_n
)

select * from counts
where attrition_n <> cohort_n or cohort_n <> variables_n or variables_n <> table1_n
