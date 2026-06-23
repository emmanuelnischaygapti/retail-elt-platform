-- stg_pos_transactions.sql
-- Staging model for point-of-sale (in-store) transactions.
--
-- Key transformations:
--   - txn_datetime is in European format DD/MM/YYYY HH:MM → parse to TIMESTAMP
--   - item_code → renamed to product_id
--   - units → renamed to quantity
--   - loyalty_card_num is nullable → keep nulls (not every customer scans card)
--   - store_id retained for store-level analysis
--
-- Source: RAW.RAW_POS_TRANSACTIONS

with source as (
    select * from {{ source('raw', 'raw_pos_transactions') }}
),

renamed as (
    select
        receipt_id                                                         as order_id,
        -- loyalty card number is optional — null means anonymous transaction
        nullif(loyalty_card_num, '')                                      as customer_id,
        item_code                                                          as product_id,
        units                                                              as quantity,
        price_per_unit                                                     as unit_price_usd,
        -- Parse European datetime format: DD/MM/YYYY HH:MM
        try_to_timestamp(txn_datetime, 'DD/MM/YYYY HH24:MI')::date        as ordered_at,
        store_id,
        round(units * price_per_unit, 2)                                  as line_total_usd,
        'pos'                                                              as channel
    from source
)

select * from renamed
