-- generate_surrogate_key.sql
--
-- Creates a stable surrogate key by MD5-hashing a pipe-delimited
-- concatenation of the supplied field list.
--
-- Usage (in a model):
--   {{ generate_surrogate_key(['order_id', 'product_id']) }}
--
-- Why not use dbt_utils.generate_surrogate_key?
-- dbt_utils does the same thing but pulls in the whole package for one macro.
-- For a learning project it's cleaner to own this explicitly so you can
-- explain every line of it. In production, prefer dbt_utils.

{% macro generate_surrogate_key(field_list) %}
    md5(
        concat_ws(
            '|',
            {% for field in field_list %}
                coalesce(cast({{ field }} as varchar), '_null_')
                {% if not loop.last %},{% endif %}
            {% endfor %}
        )
    )
{% endmacro %}
