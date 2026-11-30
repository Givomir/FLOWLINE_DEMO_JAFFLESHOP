-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_CUSTOMERS (instance STG_CUSTOMERS). Do not edit by hand.

with

sq_raw_customers as (
    select
        cast(id as varchar) as id,
        cast(name as varchar) as name
    from {{ source('raw', 'raw_customers') }}
)

select
    cast(sq_raw_customers.id as varchar) as customer_id,
    cast(sq_raw_customers.name as varchar) as customer_name
from sq_raw_customers
