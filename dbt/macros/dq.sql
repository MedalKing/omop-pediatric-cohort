{#- One data quality check as one row, in the spirit of the OHDSI Data Quality Dashboard:
    the number of rows that violate the check, the rows it was evaluated on, and the
    threshold (percent of violating rows) under which it passes. `violated` and
    `denominator` are scalar SQL expressions. -#}
{% macro dq_check(check_id, category, cdm_table, cdm_field, description, severity,
                  threshold_pct, violated, denominator) -%}
    select
        '{{ check_id }}' as check_id,
        '{{ category }}' as category,
        '{{ cdm_table }}' as cdm_table,
        '{{ cdm_field }}' as cdm_field,
        '{{ description | replace("'", "''") }}' as description,
        '{{ severity }}' as severity,
        cast({{ threshold_pct }} as double) as threshold_pct,
        cast(({{ violated }}) as bigint) as num_violated_rows,
        cast(({{ denominator }}) as bigint) as num_denominator_rows
{%- endmacro %}
