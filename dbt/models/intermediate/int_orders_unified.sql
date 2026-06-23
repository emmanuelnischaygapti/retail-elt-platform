-- int_orders_unified.sql
-- Intermediate model: unifies all three sales channels into a single
-- consistent orders table.
--
-- This is the core cross-channel join that the mart models build on.
-- By centralising the UNION ALL here, the mart models stay clean and
-- don't each repeat the unification logic.
--
-- Note on customer_id:
--   - Web channel uses customer_email as identifier
--   - Marketplace uses an opaque buyer_id
--   - POS uses loyalty_card_num (nullable for anonymous customers)
--   All three are kept as-is here; dim_customers resolves them.

with web as (
    select
        order_id,
        customer_email  as customer_id,
        product_id,
        quantity,
        unit_price_usd,
        line_total_usd,
        ordered_at,
        channel,
        null            as store_id
    from {{ ref('stg_web_sales') }}
),

marketplace as (
    select
        order_id,
        customer_id,
        product_id,
        quantity,
        unit_price_usd,
        line_total_usd,
        ordered_at,
        channel,
        null            as store_id
    from {{ ref('stg_marketplace_sales') }}
),

pos as (
    select
        order_id,
        customer_id,
        product_id,
        quantity,
        unit_price_usd,
        line_total_usd,
        ordered_at,
        channel,
        store_id
    from {{ ref('stg_pos_transactions') }}
),

unified as (
    select * from web
    union all
    select * from marketplace
    union all
    select * from pos
)

select * from unified
