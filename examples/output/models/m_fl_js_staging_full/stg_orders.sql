-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_ORDERS (instance STG_ORDERS). Do not edit by hand.

with

sq_raw_orders as (
    select
        cast(id as varchar) as id,
        cast(customer as varchar) as customer,
        cast(ordered_at as timestamp) as ordered_at,
        cast(store_id as varchar) as store_id,
        cast(subtotal as decimal(15,0)) as subtotal,
        cast(tax_paid as decimal(15,0)) as tax_paid,
        cast(order_total as decimal(12,2)) as order_total
    from {{ source('raw', 'raw_orders') }}
),

exp_orders as (
    select
        sq_raw_orders.id as order_id,
        sq_raw_orders.customer as customer_id,
        sq_raw_orders.store_id as location_id,
        strptime(strftime(sq_raw_orders.ordered_at, '%d-%m-%y'), '%d-%m-%y') as ordered_at_day,
        sq_raw_orders.subtotal / 100 as subtotal,
        sq_raw_orders.tax_paid / 100 as tax_paid,
        sq_raw_orders.order_total / 100 as order_total,
        sq_raw_orders.subtotal as subtotal_cents,
        sq_raw_orders.tax_paid as tax_paid_cents,
        sq_raw_orders.order_total as order_total_cents
    from sq_raw_orders
),

srt_orders as (
    select
        exp_orders.order_id as order_id,
        exp_orders.customer_id as customer_id,
        exp_orders.location_id as location_id,
        exp_orders.ordered_at_day as ordered_at_day,
        exp_orders.subtotal as subtotal,
        exp_orders.tax_paid as tax_paid,
        exp_orders.order_total as order_total,
        exp_orders.subtotal_cents as subtotal_cents,
        exp_orders.tax_paid_cents as tax_paid_cents,
        exp_orders.order_total_cents as order_total_cents
    from exp_orders
)

select
    cast(srt_orders.order_id as varchar) as order_id,
    cast(srt_orders.customer_id as varchar) as customer_id,
    cast(srt_orders.location_id as varchar) as location_id,
    cast(srt_orders.ordered_at_day as timestamp) as ordered_at_day,
    cast(srt_orders.subtotal as decimal(15,0)) as subtotal_cents,
    cast(srt_orders.tax_paid as decimal(15,0)) as tax_paid_cents,
    cast(srt_orders.order_total as decimal(12,2)) as order_total_cents,
    cast(srt_orders.subtotal_cents as decimal(15,0)) as subtotal,
    cast(srt_orders.tax_paid_cents as decimal(15,0)) as tax_paid,
    cast(srt_orders.order_total_cents as decimal(12,2)) as order_total
from srt_orders
