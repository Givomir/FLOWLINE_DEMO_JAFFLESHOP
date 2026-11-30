-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_PRODUCTS (instance STG_PRODUCTS). Do not edit by hand.

with

sq_raw_products as (
    select
        cast(sku as varchar) as sku,
        cast(name as varchar) as name,
        cast(type as varchar) as type,
        cast(price as decimal(15,0)) as price,
        cast(description as varchar) as description
    from {{ source('raw', 'raw_products') }}
),

exp_products as (
    select
        sq_raw_products.sku as product_id,
        sq_raw_products.name as product_name,
        sq_raw_products.type as product_type,
        sq_raw_products.price / 100 as product_price,
        sq_raw_products.price as product_price_cents,
        sq_raw_products.description as product_description,
        case when upper(ltrim(rtrim(sq_raw_products.type))) = 'JAFFLE' then 1 else 0 end as is_food_item,
        case when upper(ltrim(rtrim(sq_raw_products.type))) = 'BEVERAGE' then 1 else 0 end as is_drink_item
    from sq_raw_products
)

select
    cast(exp_products.product_id as varchar) as product_id,
    cast(exp_products.product_name as varchar) as product_name,
    cast(exp_products.product_type as varchar) as product_type,
    cast(exp_products.product_price as decimal(15,0)) as product_price_cents,
    cast(exp_products.product_price_cents as decimal(12,2)) as product_price,
    cast(exp_products.product_description as varchar) as product_description,
    cast(exp_products.is_food_item as decimal(1,0)) as is_food_item,
    cast(exp_products.is_drink_item as decimal(1,0)) as is_drink_item
from exp_products
