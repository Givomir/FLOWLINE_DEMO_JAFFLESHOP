-- Generated from mapping m_FL_JS_MARTS_ENRICHED, target ORDER_ITEM_ENRICHED (instance ORDER_ITEM_ENRICHED). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_COGS: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT: refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE: refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE: refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
-- ERROR EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY: refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
-- ERROR AGG_SUPPLIES_BY_PRODUCT: Aggregator transformation is not supported yet (Tier 2)
-- depends_on: {{ ref('stg_customers') }}
-- depends_on: {{ ref('stg_locations') }}
-- depends_on: {{ ref('stg_orders') }}
-- depends_on: {{ ref('stg_order_items') }}
-- depends_on: {{ ref('stg_products') }}
-- depends_on: {{ ref('stg_supplies') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model order_item_enriched: EXP_ITEM_CALCULATIONS.ITEM_COGS: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3) (and 6 more); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
