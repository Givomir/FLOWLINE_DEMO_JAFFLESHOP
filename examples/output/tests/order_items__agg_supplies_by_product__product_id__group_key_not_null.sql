-- Generated test for model order_items (mapping m_FL_JS_MARTS_CORE). Returns the failing rows.

with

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
)

select *
from srt_supplies
where srt_supplies.product_id is null
