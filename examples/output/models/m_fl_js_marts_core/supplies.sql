-- Generated from mapping m_FL_JS_MARTS_CORE, target SUPPLIES (instance SUPPLIES). Do not edit by hand.

with

sq_stg_supplies as (
    select
        cast(supply_id as varchar) as supply_id,
        cast(supply_name as varchar) as supply_name,
        cast(supply_cost_cents as decimal(12,2)) as supply_cost_cents,
        cast(supply_cost as decimal(12,2)) as supply_cost,
        cast(is_perishable as decimal(1,0)) as is_perishable,
        cast(product_id as varchar) as product_id
    from {{ ref('stg_supplies') }}
)

select
    cast(sq_stg_supplies.supply_id as varchar) as supply_id,
    cast(sq_stg_supplies.supply_name as varchar) as supply_name,
    cast(sq_stg_supplies.supply_cost_cents as decimal(12,2)) as supply_cost_cents,
    cast(sq_stg_supplies.supply_cost as decimal(12,2)) as supply_cost,
    cast(sq_stg_supplies.is_perishable as decimal(1,0)) as is_perishable,
    cast(sq_stg_supplies.product_id as varchar) as product_id
from sq_stg_supplies
