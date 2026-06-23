-- stg_web_sales.sql
-- Staging model for web channel orders.
--
-- What this model does:
--   1. Renames columns to the project's standard naming convention
--   2. Casts types properly (order_date string → DATE, discount_pct → FLOAT ratio)
--   3. Adds channel identifier so downstream models know where this row came from
--   4. Derives revenue fields needed by mart models
--
-- Source: RAW.RAW_WEB_SALES

with source as (
    select * from {{ source('raw', 'raw_web_sales') }}
),

renamed as (
    select
        order_id,
        customer_email,
        product_sku                                          as product_id,
        qty                                                  as quantity,
        unit_price                                           as unit_price_usd,
        try_to_date(order_date, 'YYYY-MM-DD')               as ordered_at,
        discount_pct / 100.0                                 as discount_rate,
        -- Derived: line total after discount
        round(qty * unit_price * (1 - discount_pct / 100.0), 2) as line_total_usd,
        'web'                                                as channel
    from source
)

select * from renamed
