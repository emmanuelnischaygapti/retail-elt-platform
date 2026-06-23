-- stg_marketplace_sales.sql
-- Staging model for marketplace channel orders.
--
-- Key transformations vs web sales:
--   - transaction_date is a Unix timestamp (seconds) → convert to TIMESTAMP
--   - buyer_id is an opaque ID, not an email → keep as-is, handled in dim_customers
--   - asin → renamed to product_id for consistency
--   - marketplace_fee tracked (not in other channels)
--
-- Source: RAW.RAW_MARKETPLACE_SALES

with source as (
    select * from {{ source('raw', 'raw_marketplace_sales') }}
),

renamed as (
    select
        transaction_id                                                    as order_id,
        buyer_id                                                          as customer_id,
        asin                                                              as product_id,
        quantity,
        sale_price                                                        as unit_price_usd,
        -- Unix timestamp → TIMESTAMP_NTZ (no timezone) → cast to DATE for consistency
        to_timestamp(transaction_date)::date                              as ordered_at,
        marketplace_fee                                                   as marketplace_fee_usd,
        -- Net revenue = sale price - marketplace fee
        round((sale_price - marketplace_fee) * quantity, 2)              as line_total_usd,
        'marketplace'                                                     as channel
    from source
)

select * from renamed
