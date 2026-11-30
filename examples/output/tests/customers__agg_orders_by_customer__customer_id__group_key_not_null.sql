-- Generated test for model customers (mapping m_FL_JS_MARTS_CORE). Returns the failing rows.

with

sq_stg_orders2 as (
    select
        cast(order_id as varchar) as order_id,
        cast(customer_id as varchar) as customer_id,
        cast(ordered_at_day as timestamp) as ordered_at_day,
        cast(subtotal as decimal(15,0)) as subtotal,
        cast(tax_paid as decimal(15,0)) as tax_paid,
        cast(order_total as decimal(12,2)) as order_total
    from {{ ref('stg_orders') }}
)

select *
from sq_stg_orders2
where sq_stg_orders2.customer_id is null
