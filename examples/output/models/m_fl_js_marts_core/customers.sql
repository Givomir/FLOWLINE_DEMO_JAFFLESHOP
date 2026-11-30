-- Generated from mapping m_FL_JS_MARTS_CORE, target CUSTOMERS (instance CUSTOMERS). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR AGG_ORDERS_BY_CUSTOMER: Aggregator transformation is not supported yet (Tier 2)
-- depends_on: {{ ref('stg_orders') }}
-- depends_on: {{ ref('stg_customers') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model customers: AGG_ORDERS_BY_CUSTOMER: Aggregator transformation is not supported yet (Tier 2); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
