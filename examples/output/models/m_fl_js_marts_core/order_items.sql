-- Generated from mapping m_FL_JS_MARTS_CORE, target ORDER_ITEMS (instance ORDER_ITEMS). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR AGG_SUPPLIES_BY_PRODUCT: Aggregator transformation is not supported yet (Tier 2)
-- depends_on: {{ ref('stg_order_items') }}
-- depends_on: {{ ref('stg_orders') }}
-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('stg_supplies') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model order_items: AGG_SUPPLIES_BY_PRODUCT: Aggregator transformation is not supported yet (Tier 2); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
