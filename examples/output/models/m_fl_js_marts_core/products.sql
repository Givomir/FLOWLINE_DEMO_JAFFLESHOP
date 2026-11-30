-- Generated from mapping m_FL_JS_MARTS_CORE, target PRODUCTS (instance PRODUCTS). Do not edit by hand.

with

sq_stg_products as (
    select
        cast(product_id as varchar) as product_id,
        cast(product_name as varchar) as product_name,
        cast(product_type as varchar) as product_type,
        cast(product_price_cents as decimal(15,0)) as product_price_cents,
        cast(product_price as decimal(12,2)) as product_price,
        cast(product_description as varchar) as product_description,
        cast(is_food_item as decimal(1,0)) as is_food_item,
        cast(is_drink_item as decimal(1,0)) as is_drink_item
    from {{ ref('stg_products') }}
)

select
    cast(sq_stg_products.product_id as varchar) as product_id,
    cast(sq_stg_products.product_name as varchar) as product_name,
    cast(sq_stg_products.product_type as varchar) as product_type,
    cast(sq_stg_products.product_price_cents as decimal(15,0)) as product_price_cents,
    cast(sq_stg_products.product_price as decimal(12,2)) as product_price,
    cast(sq_stg_products.product_description as varchar) as product_description,
    cast(sq_stg_products.is_food_item as decimal(1,0)) as is_food_item,
    cast(sq_stg_products.is_drink_item as decimal(1,0)) as is_drink_item
from sq_stg_products
