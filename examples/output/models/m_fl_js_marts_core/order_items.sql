-- Generated from mapping m_FL_JS_MARTS_CORE, target ORDER_ITEMS (instance ORDER_ITEMS). Do not edit by hand.

with

sq_stg_order_items as (
    select
        cast(order_item_id as varchar) as order_item_id,
        cast(order_id as varchar) as order_id,
        cast(product_id as varchar) as product_id
    from {{ ref('stg_order_items') }}
),

sq_stg_orders as (
    select
        cast(order_id as varchar) as order_id,
        cast(ordered_at_day as timestamp) as ordered_at_day
    from {{ ref('stg_orders') }}
),

jnr_order_items_orders as (
    select
        d.order_item_id as order_item_id,
        d.order_id as order_id,
        d.product_id as product_id,
        m.ordered_at_day as ordered_at_day
    from sq_stg_order_items as d
    inner join sq_stg_orders as m
        on d.order_id = m.order_id
),

sq_stg_products1 as (
    select
        cast(product_id as varchar) as product_id,
        cast(product_name as varchar) as product_name,
        cast(product_type as varchar) as product_type,
        cast(product_price as decimal(12,2)) as product_price,
        cast(is_food_item as decimal(1,0)) as is_food_item,
        cast(is_drink_item as decimal(1,0)) as is_drink_item
    from {{ ref('stg_products') }}
),

jnr_add_products as (
    select
        d.order_item_id as order_item_id,
        d.order_id as order_id,
        d.product_id as product_id,
        d.ordered_at_day as ordered_at_day,
        m.product_name as product_name,
        m.product_type as product_type,
        m.product_price as product_price,
        m.is_food_item as is_food_item,
        m.is_drink_item as is_drink_item
    from jnr_order_items_orders as d
    inner join sq_stg_products1 as m
        on d.product_id = m.product_id
),

sq_stg_supplies1 as (
    select
        cast(supply_cost as decimal(12,2)) as supply_cost,
        cast(is_perishable as decimal(1,0)) as is_perishable,
        cast(product_id as varchar) as product_id
    from {{ ref('stg_supplies') }}
),

srt_supplies as (
    select
        sq_stg_supplies1.supply_cost as supply_cost,
        sq_stg_supplies1.is_perishable as is_perishable,
        sq_stg_supplies1.product_id as product_id
    from sq_stg_supplies1
),

agg_supplies_by_product as (
    select
        srt_supplies.product_id as product_id,
        sum(srt_supplies.supply_cost) as supply_cost_per_product,
        max(srt_supplies.is_perishable) as has_perishable_supply
    from srt_supplies
    group by srt_supplies.product_id
),

jnr_add_supply_cost as (
    select
        m.order_item_id as order_item_id,
        m.order_id as order_id,
        d.product_id as product_id,
        m.ordered_at_day as ordered_at_day,
        m.product_name as product_name,
        m.product_type as product_type,
        m.product_price as product_price,
        m.is_food_item as is_food_item,
        m.is_drink_item as is_drink_item,
        d.supply_cost_per_product as supply_cost_per_product,
        d.has_perishable_supply as has_perishable_supply
    from agg_supplies_by_product as d
    left join jnr_add_products as m
        on d.product_id = m.product_id
),

exp_order_items_calc as (
    select
        jnr_add_supply_cost.order_item_id as order_item_id,
        jnr_add_supply_cost.order_id as order_id,
        jnr_add_supply_cost.product_id as product_id,
        jnr_add_supply_cost.ordered_at_day as ordered_at_day,
        jnr_add_supply_cost.product_name as product_name,
        jnr_add_supply_cost.product_type as product_type,
        jnr_add_supply_cost.product_price as product_price,
        jnr_add_supply_cost.is_food_item as is_food_item,
        jnr_add_supply_cost.is_drink_item as is_drink_item,
        case when jnr_add_supply_cost.supply_cost_per_product is null then 0 else jnr_add_supply_cost.supply_cost_per_product end as supply_cost_per_product,
        case when jnr_add_supply_cost.has_perishable_supply is null then 0 else jnr_add_supply_cost.has_perishable_supply end as has_perishable_supply
    from jnr_add_supply_cost
)

select
    cast(exp_order_items_calc.order_item_id as varchar) as order_item_id,
    cast(exp_order_items_calc.order_id as varchar) as order_id,
    cast(exp_order_items_calc.product_id as varchar) as product_id,
    cast(exp_order_items_calc.ordered_at_day as timestamp) as ordered_at_day,
    cast(exp_order_items_calc.product_name as varchar) as product_name,
    cast(exp_order_items_calc.product_type as varchar) as product_type,
    cast(exp_order_items_calc.product_price as decimal(12,2)) as product_price,
    cast(exp_order_items_calc.is_food_item as decimal(1,0)) as is_food_item,
    cast(exp_order_items_calc.is_drink_item as decimal(1,0)) as is_drink_item,
    cast(exp_order_items_calc.supply_cost_per_product as decimal(12,2)) as supply_cost_per_product,
    cast(exp_order_items_calc.has_perishable_supply as decimal(1,0)) as has_perishable_supply
from exp_order_items_calc
