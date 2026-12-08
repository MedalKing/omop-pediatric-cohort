{#- A model goes to var('results_schema') when it is set (the site runs of the federated
    demo), else to the target schema. A model with its own +schema goes to exactly that
    schema, without dbt's default "<target>_<custom>" prefix. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is not none -%}
        {{ custom_schema_name | trim }}
    {%- else -%}
        {{ var('results_schema', target.schema) }}
    {%- endif -%}
{%- endmacro %}
