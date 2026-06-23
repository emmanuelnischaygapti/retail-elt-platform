-- fct_order_items.sql
-- Fact table at the line-item grain: one row per (order_id, product_id).
--
-- This is more granular than fct_orders (which is one row per order).
-- Use this table when you need product-level revenue analysis —
-- e.g. "top 10 products by revenue" or "revenue mix by product per channel".
--
-- Grain: order_id + product_id (composite natural key)

with orders as (
    select * from {{ ref('int_orders_unified') }}
)

select
    -- Surrogate key: unique identifier for this line item
    {{ generate_surrogate_key(['order_id', 'product_id']) }}  as order_item_id,

    order_id,
    customer_id,
    product_id,
    channel,
    ordered_at,
    quantity,
    unit_price_usd,
    line_total_usd,
    store_id   -- null for web + marketplace; populated for POS

from orders
