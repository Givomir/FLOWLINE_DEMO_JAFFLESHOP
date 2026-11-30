-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_SUPPLIES (instance STG_SUPPLIES). Do not edit by hand.

with

sq_raw_supplies as (
    select
        cast(id as varchar) as id,
        cast(name as varchar) as name,
        cast(cost as decimal(15,0)) as cost,
        cast(perishable as varchar) as perishable,
        cast(sku as varchar) as sku
    from {{ source('raw', 'raw_supplies') }}
),

sq_raw_products1 as (
    select
        cast(sku as varchar) as sku
    from {{ source('raw', 'raw_products') }}
),

jnr_supplies_products as (
    select
        d.id as id,
        d.name as name,
        d.cost as cost,
        d.perishable as perishable,
        d.sku as sku
    from sq_raw_supplies as d
    inner join sq_raw_products1 as m
        on d.sku = m.sku
),

exp_supplies as (
    select
        jnr_supplies_products.id as supply_id,
        jnr_supplies_products.name as supply_name,
        jnr_supplies_products.cost as supply_cost_cents,
        jnr_supplies_products.cost / 100 as supply_cost,
        case when (jnr_supplies_products.perishable = 'Y') or (jnr_supplies_products.perishable = '1') then 1 else 0 end as is_perishable,
        jnr_supplies_products.sku as product_id
    from jnr_supplies_products
)

select
    cast(exp_supplies.supply_id as varchar) as supply_id,
    cast(exp_supplies.supply_name as varchar) as supply_name,
    cast(exp_supplies.supply_cost_cents as decimal(12,2)) as supply_cost_cents,
    cast(exp_supplies.supply_cost as decimal(12,2)) as supply_cost,
    cast(exp_supplies.is_perishable as decimal(1,0)) as is_perishable,
    cast(exp_supplies.product_id as varchar) as product_id
from exp_supplies
