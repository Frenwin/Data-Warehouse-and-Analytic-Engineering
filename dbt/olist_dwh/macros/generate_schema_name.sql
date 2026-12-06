{#
  Pakai nama schema custom apa adanya (staging / intermediate / marts / dq_audit),
  bukan <target_schema>_<custom_schema> seperti default dbt.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {%- if custom_schema_name is none -%}
    {{ target.schema }}
  {%- else -%}
    {{ custom_schema_name | trim }}
  {%- endif -%}
{%- endmacro %}
