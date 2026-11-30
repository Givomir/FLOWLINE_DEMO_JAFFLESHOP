-- Generated from mapping m_FL_JS_MARTS_CORE, target ORDERS (instance ORDERS). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3)
-- ERROR AGG_ITEMS_BY_ORDER: Aggregator transformation is not supported yet (Tier 2)
-- ERROR AGG_SUPPLIES_BY_PRODUCT2: Aggregator transformation is not supported yet (Tier 2)
-- depends_on: {{ ref('stg_order_items') }}
-- depends_on: {{ ref('stg_supplies') }}
-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('stg_orders') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model orders: EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3) (and 2 more); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
