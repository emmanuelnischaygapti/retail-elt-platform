-- fct_orders.sql
-- Fact table: one row per order, with grain = order_id + channel.
--
-- This is the primary table BI tools query for revenue reporting.
-- Aggregates line-level detail from int_orders_unified to order level.

with orders as (
    select * from {{ ref('int_orders_unified') }}
)

select
    order_id,
    customer_id,
    channel                             as channel_name,
    ordered_at,
    count(*)                            as order_item_count,
    sum(quantity)                       as total_quantity,
    sum(line_total_usd)                 as total_order_value_usd,
    avg(unit_price_usd)                 as avg_unit_price_usd
from orders
group by
    order_id,
    customer_id,
    channel,
    ordered_at
