-- Generated from mapping m_FL_JS_MARTS_ENRICHED, target PRODUCT_DAILY_PERFORMANCE (instance PRODUCT_DAILY_PERFORMANCE). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR AGG_BY_PRODUCT_DAY: Aggregator transformation is not supported yet (Tier 2)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_COGS: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY: refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
-- ERROR AGG_SUPPLIES_BY_PRODUCT: Aggregator transformation is not supported yet (Tier 2)
-- depends_on: {{ ref('stg_customers') }}
-- depends_on: {{ ref('stg_locations') }}
-- depends_on: {{ ref('stg_orders') }}
-- depends_on: {{ ref('stg_order_items') }}
-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('stg_supplies') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model product_daily_performance: AGG_BY_PRODUCT_DAY: Aggregator transformation is not supported yet (Tier 2) (and 4 more); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
