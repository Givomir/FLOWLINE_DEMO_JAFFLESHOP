-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_ORDER_ITEMS (instance STG_ORDER_ITEMS). Do not edit by hand.

with

sq_raw_items as (
    select
        cast(id as varchar) as id,
        cast(order_id as varchar) as order_id,
        cast(sku as varchar) as sku
    from {{ source('raw', 'raw_items') }}
),

exp_order_items as (
    select
        sq_raw_items.id as order_item_id,
        sq_raw_items.order_id as order_id,
        sq_raw_items.sku as product_id
    from sq_raw_items
)

select
    cast(exp_order_items.order_item_id as varchar) as order_item_id,
    cast(exp_order_items.order_id as varchar) as order_id,
    cast(exp_order_items.product_id as varchar) as product_id
from exp_order_items
