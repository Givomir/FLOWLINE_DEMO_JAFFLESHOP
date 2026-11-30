# Conversion report

Source: FLOWLINE_DEMO_JAFFLESHOP.xml, folder FLOWLINE_DEMO_JAFFLESHOP.
Models: 16 (9 converted, 7 failed). Errors: 69. Warnings: 118.

A FAILED model raises a compile error in dbt; its file lists the reasons.

| Model | Mapping | Target | Status | Errors | Warnings | not_null tests |
|---|---|---|---|---|---|---|
| stg_customers | m_FL_JS_STAGING_FULL | STG_CUSTOMERS | converted | 0 | 0 |  |
| stg_locations | m_FL_JS_STAGING_FULL | STG_LOCATIONS | FAILED | 2 | 2 |  |
| stg_orders | m_FL_JS_STAGING_FULL | STG_ORDERS | converted with warnings | 0 | 6 |  |
| stg_order_items | m_FL_JS_STAGING_FULL | STG_ORDER_ITEMS | converted with warnings | 0 | 1 | order_id |
| stg_products | m_FL_JS_STAGING_FULL | STG_PRODUCTS | converted with warnings | 0 | 5 |  |
| stg_supplies | m_FL_JS_STAGING_FULL | STG_SUPPLIES | converted with warnings | 0 | 4 |  |
| customer_360 | m_FL_JS_MARTS_ENRICHED | CUSTOMER_360 | FAILED | 28 | 33 |  |
| order_financials | m_FL_JS_MARTS_ENRICHED | ORDER_FINANCIALS | FAILED | 14 | 18 |  |
| order_item_enriched | m_FL_JS_MARTS_ENRICHED | ORDER_ITEM_ENRICHED | FAILED | 6 | 5 |  |
| product_daily_performance | m_FL_JS_MARTS_ENRICHED | PRODUCT_DAILY_PERFORMANCE | FAILED | 3 | 12 |  |
| store_daily_kpis | m_FL_JS_MARTS_ENRICHED | STORE_DAILY_KPIS | FAILED | 15 | 24 |  |
| customers | m_FL_JS_MARTS_CORE | CUSTOMERS | converted with warnings | 0 | 1 |  |
| orders | m_FL_JS_MARTS_CORE | ORDERS | FAILED | 1 | 4 |  |
| order_items | m_FL_JS_MARTS_CORE | ORDER_ITEMS | converted with warnings | 0 | 2 |  |
| products | m_FL_JS_MARTS_CORE | PRODUCTS | converted with warnings | 0 | 1 |  |
| supplies | m_FL_JS_MARTS_CORE | SUPPLIES | converted | 0 | 0 |  |

## Folder-level issues

None.

## m_FL_JS_STAGING_FULL / stg_locations

- ERROR `UN_REGIONS`: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3)
- ERROR `RTR_REGION`: Router transformation is not supported yet (Tier 3)
- WARNING `EXP_LOCATIONS.TAX_RATE`: default ERROR('Transformation Error') rejects rows with a NULL input in Informatica; rows are kept and a not_null test is generated where the value reaches the target
- WARNING `EXP_LOCATIONS.TAX_RATE`: no target column carries this value unchanged; no not_null test generated

## m_FL_JS_STAGING_FULL / stg_orders

- WARNING `EXP_ORDERS`: output default values apply only on transformation errors and are not translated: ORDER_ID=NULL, CUSTOMER_ID=NULL, LOCATION_ID=NULL, ORDERED_AT_DAY=NULL, SUBTOTAL=NULL, TAX_PAID=NULL, ORDER_TOTAL=NULL, SUBTOTAL_CENTS=NULL, TAX_PAID_CENTS=NULL, ORDER_TOTAL_CENTS=NULL
- WARNING `STG_ORDERS.SUBTOTAL_CENTS`: cast can lose data: rounds double to decimal(15,0)
- WARNING `STG_ORDERS.TAX_PAID_CENTS`: cast can lose data: rounds double to decimal(15,0)
- WARNING `STG_ORDERS.SUBTOTAL`: cast can lose data: rounds double to decimal(15,0)
- WARNING `STG_ORDERS.TAX_PAID`: cast can lose data: rounds double to decimal(15,0)
- WARNING `STG_ORDERS.ORDER_TOTAL`: cast can lose data: decimal(12,0) may overflow decimal(12,2)

## m_FL_JS_STAGING_FULL / stg_order_items

- WARNING `EXP_ORDER_ITEMS.ORDER_ID`: default ERROR('Transformation Error') rejects rows with a NULL input in Informatica; rows are kept and a not_null test is generated where the value reaches the target

## m_FL_JS_STAGING_FULL / stg_products

- WARNING `EXP_PRODUCTS`: output default values apply only on transformation errors and are not translated: PRODUCT_ID=NULL, PRODUCT_NAME=NULL, PRODUCT_TYPE=NULL, PRODUCT_PRICE=NULL, PRODUCT_PRICE_CENTS=NULL, PRODUCT_DESCRIPTION=NULL, IS_FOOD_ITEM=NULL, IS_DRINK_ITEM=NULL
- WARNING `STG_PRODUCTS.PRODUCT_PRICE_CENTS`: cast can lose data: rounds double to decimal(15,0)
- WARNING `STG_PRODUCTS.PRODUCT_PRICE`: cast can lose data: rounds double to decimal(12,2)
- WARNING `STG_PRODUCTS.IS_FOOD_ITEM`: cast can lose data: integer may overflow decimal(1,0)
- WARNING `STG_PRODUCTS.IS_DRINK_ITEM`: cast can lose data: integer may overflow decimal(1,0)

## m_FL_JS_STAGING_FULL / stg_supplies

- WARNING `EXP_SUPPLIES`: output default values apply only on transformation errors and are not translated: SUPPLY_ID=NULL, SUPPLY_NAME=NULL, SUPPLY_COST=0, IS_PERISHABLE=0, PRODUCT_ID=NULL
- WARNING `STG_SUPPLIES.SUPPLY_COST_CENTS`: cast can lose data: rounds double to decimal(12,2)
- WARNING `STG_SUPPLIES.SUPPLY_COST`: cast can lose data: rounds double to decimal(12,2)
- WARNING `STG_SUPPLIES.IS_PERISHABLE`: cast can lose data: integer may overflow decimal(1,0)

## m_FL_JS_MARTS_ENRICHED / customer_360

- ERROR `EXP_RFM_SEGMENT.RFM_SEGMENT`: refers to variable port v_SEGMENT (variable ports are Tier 3)
- WARNING `EXP_RFM_SEGMENT.v_SEGMENT`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_RFM_SCORES.R_SCORE`: refers to variable port v_R_SCORE (variable ports are Tier 3)
- ERROR `EXP_RFM_SCORES.F_SCORE`: refers to variable port v_F_SCORE (variable ports are Tier 3)
- ERROR `EXP_RFM_SCORES.M_SCORE`: refers to variable port v_M_SCORE (variable ports are Tier 3)
- ERROR `EXP_RFM_SCORES.RFM_SCORE`: refers to variable port v_R_SCORE (variable ports are Tier 3)
- WARNING `EXP_RFM_SCORES.v_R_SCORE`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_RFM_SCORES.v_F_SCORE`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_RFM_SCORES.v_M_SCORE`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_RECENCY2.RECENCY_DAYS`: refers to variable port v_RECENCY_FINAL (variable ports are Tier 3)
- WARNING `EXP_RECENCY2.v_RECENCY_FINAL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_RECENCY1.RECENCY_DAYS_TEMP`: not converted (not on the path of a connected column): refers to variable port v_RECENCY_DAYS (variable ports are Tier 3)
- WARNING `EXP_RECENCY1.v_RECENCY_DAYS`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_CUSTOMER_METRICS.LIFETIME_SPEND`: refers to variable port v_SPEND_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.LIFETIME_SPEND_PRETAX`: refers to variable port v_SPEND_PRETAX_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.LIFETIME_TAX_PAID`: refers to variable port v_TAX_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.LIFETIME_COGS`: refers to variable port v_COGS_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.LIFETIME_GROSS_PROFIT`: refers to variable port v_PROFIT_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.AVG_ORDER_VALUE`: refers to variable port v_ORDERS_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.HIGH_VALUE_ORDERS`: refers to variable port v_HIGH_VALUE_CL (variable ports are Tier 3)
- ERROR `EXP_CUSTOMER_METRICS.CUSTOMER_TYPE`: refers to variable port v_ORDERS_CL (variable ports are Tier 3)
- WARNING `EXP_CUSTOMER_METRICS.v_ORDERS_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_SPEND_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_SPEND_PRETAX_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_TAX_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_COGS_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_PROFIT_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_METRICS.v_HIGH_VALUE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `AGGTRANS.CUSTOMER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `UN_ORDER_BANDS`: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3)
- ERROR `RTR_ORDER_VALUE_BAND`: Router transformation is not supported yet (Tier 3)
- ERROR `EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER`: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_PREV_CUSTOMER_ID`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_ORDER_SEQUENCE`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_REVENUE`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_COGS`: refers to variable port v_ORDER_COGS_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_PROFIT`: refers to variable port v_ORDER_GROSS_PROFIT_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_MARGIN_PCT`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_ITEM_LINES`: refers to variable port v_FOOD_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_ITEM_LINES`: refers to variable port v_DRINK_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_REVENUE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_COGS_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_GROSS_PROFIT_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_FOOD_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_DRINK_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_ITEMS_BY_ORDER.ORDER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_COGS`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT`: not converted (not on the path of a connected column): refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY`: not converted (not on the path of a connected column): refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.v_TAX_RATE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_SUPPLY_COST_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_HAS_PERISHABLE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_MARGIN_CALC`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_ENRICHED / order_financials

- ERROR `UN_ORDER_BANDS`: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3)
- ERROR `RTR_ORDER_VALUE_BAND`: Router transformation is not supported yet (Tier 3)
- ERROR `EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER`: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_PREV_CUSTOMER_ID`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_ORDER_SEQUENCE`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_REVENUE`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_COGS`: refers to variable port v_ORDER_COGS_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_PROFIT`: refers to variable port v_ORDER_GROSS_PROFIT_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_MARGIN_PCT`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_ITEM_LINES`: refers to variable port v_FOOD_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_ITEM_LINES`: refers to variable port v_DRINK_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_REVENUE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_COGS_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_GROSS_PROFIT_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_FOOD_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_DRINK_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_ITEMS_BY_ORDER.ORDER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_COGS`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT`: not converted (not on the path of a connected column): refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY`: not converted (not on the path of a connected column): refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.v_TAX_RATE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_SUPPLY_COST_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_HAS_PERISHABLE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_MARGIN_CALC`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_ENRICHED / order_item_enriched

- ERROR `EXP_ITEM_CALCULATIONS.ITEM_COGS`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT`: refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE`: refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE`: refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY`: refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.v_TAX_RATE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_SUPPLY_COST_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_HAS_PERISHABLE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_MARGIN_CALC`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_ENRICHED / product_daily_performance

- WARNING `AGG_BY_PRODUCT_DAY.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- WARNING `AGG_BY_PRODUCT_DAY.PRODUCT_NAME`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- WARNING `AGG_BY_PRODUCT_DAY.PRODUCT_TYPE`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- WARNING `AGG_BY_PRODUCT_DAY.ORDERED_AT_DAY`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_COGS`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY`: refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT`: not converted (not on the path of a connected column): refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.v_TAX_RATE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_SUPPLY_COST_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_HAS_PERISHABLE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_MARGIN_CALC`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_ENRICHED / store_daily_kpis

- WARNING `AGG_BY_LOCATION_DAY.LOCATION_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- WARNING `AGG_BY_LOCATION_DAY.ORDERED_AT_DAY`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `EXP_MARK_FIRST_CUSTOMER.IS_FIRST_CUSTOMER`: refers to variable port v_IS_FIRST_CUSTOMER (variable ports are Tier 3)
- WARNING `EXP_MARK_FIRST_CUSTOMER.v_PREV_LOCATION`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_MARK_FIRST_CUSTOMER.v_PREV_DAY`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_MARK_FIRST_CUSTOMER.v_PREV_CUSTOMER`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_MARK_FIRST_CUSTOMER.v_IS_FIRST_CUSTOMER`: variable port not converted (not on the path of a connected column)
- ERROR `UN_ORDER_BANDS`: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3)
- ERROR `RTR_ORDER_VALUE_BAND`: Router transformation is not supported yet (Tier 3)
- ERROR `EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER`: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_PREV_CUSTOMER_ID`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_ORDER_SEQUENCE`: variable port not converted (not on the path of a connected column)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ITEM_REVENUE`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_COGS`: refers to variable port v_ORDER_COGS_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_PROFIT`: refers to variable port v_ORDER_GROSS_PROFIT_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.ORDER_GROSS_MARGIN_PCT`: refers to variable port v_ITEM_REVENUE_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_ITEM_LINES`: refers to variable port v_FOOD_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_ITEM_LINES`: refers to variable port v_DRINK_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.FOOD_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- ERROR `EXP_ORDER_FINANCIALS.DRINK_SHARE_OF_LINES`: refers to variable port v_ITEM_LINES_CL (variable ports are Tier 3)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ITEM_REVENUE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_COGS_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_ORDER_GROSS_PROFIT_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_FOOD_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ORDER_FINANCIALS.v_DRINK_ITEM_LINES_CL`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_ITEMS_BY_ORDER.ORDER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_COGS`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- ERROR `EXP_ITEM_CALCULATIONS.ITEM_GROSS_PROFIT`: refers to variable port v_SUPPLY_COST_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_GROSS_MARGIN_PCT`: not converted (not on the path of a connected column): refers to variable port v_MARGIN_CALC (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TAX_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.ITEM_TOTAL_ESTIMATE`: not converted (not on the path of a connected column): refers to variable port v_TAX_RATE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.HAS_PERISHABLE_SUPPLY`: not converted (not on the path of a connected column): refers to variable port v_HAS_PERISHABLE_CL (variable ports are Tier 3)
- WARNING `EXP_ITEM_CALCULATIONS.v_TAX_RATE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_SUPPLY_COST_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_HAS_PERISHABLE_CL`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_ITEM_CALCULATIONS.v_MARGIN_CALC`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_CORE / customers

- WARNING `AGG_ORDERS_BY_CUSTOMER.CUSTOMER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_CORE / orders

- ERROR `EXP_CUSTOMER_ORDER_NUM.CUSTOMER_ORDER_NUMBER`: refers to variable port v_ORDER_SEQUENCE (variable ports are Tier 3)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_PREV_CUSTOMER_ID`: variable port not converted (not on the path of a connected column)
- WARNING `EXP_CUSTOMER_ORDER_NUM.v_ORDER_SEQUENCE`: variable port not converted (not on the path of a connected column)
- WARNING `AGG_ITEMS_BY_ORDER.ORDER_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL
- WARNING `AGG_SUPPLIES_BY_PRODUCT2.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_CORE / order_items

- WARNING `EXP_ORDER_ITEMS_CALC`: output default values apply only on transformation errors and are not translated: SUPPLY_COST_PER_PRODUCT=NULL, HAS_PERISHABLE_SUPPLY=NULL
- WARNING `AGG_SUPPLIES_BY_PRODUCT.PRODUCT_ID`: Informatica does not create a group for a NULL group-by value; SQL makes one group of them. A test checks this input is never NULL

## m_FL_JS_MARTS_CORE / products

- WARNING `PRODUCTS.PRODUCT_PRICE_CENTS`: cast can lose data: rounds double to decimal(15,0)
