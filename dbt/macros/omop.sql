{#- Small helpers that Databricks SQL and DuckDB both understand. -#}

{#- Date of birth: birth_datetime if present, else year/month/day of birth (month and day
    default to 1 when missing, which the data quality checks count). -#}
{% macro birth_date(alias='p') -%}
    coalesce(
        cast({{ alias }}.birth_datetime as date),
        make_date(
            cast({{ alias }}.year_of_birth as int),
            cast(coalesce({{ alias }}.month_of_birth, 1) as int),
            cast(coalesce({{ alias }}.day_of_birth, 1) as int)
        )
    )
{%- endmacro %}

{#- Completed years of age on date `at` (the birthday counts on the day itself). -#}
{% macro age_in_years(birth, at) -%}
    (year({{ at }}) - year({{ birth }})
     - case when month({{ at }}) * 100 + dayofmonth({{ at }})
                 < month({{ birth }}) * 100 + dayofmonth({{ birth }})
            then 1 else 0 end)
{%- endmacro %}

{#- A continuous quantile (linear interpolation), as percentile() / quantile_cont(). -#}
{% macro quantile(expr, p) -%}
    {{ return(adapter.dispatch('quantile', 'omop_pediatric')(expr, p)) }}
{%- endmacro %}

{% macro default__quantile(expr, p) -%}
    percentile({{ expr }}, {{ p }})
{%- endmacro %}

{% macro duckdb__quantile(expr, p) -%}
    quantile_cont({{ expr }}, {{ p }})
{%- endmacro %}

{#- Members of a concept set (seeds/concept_set_items.csv, resolved in concept_sets). -#}
{% macro in_concept_set(column, concept_set) -%}
    {{ column }} in (
        select concept_id from {{ ref('concept_sets') }} where concept_set = '{{ concept_set }}'
    )
{%- endmacro %}
