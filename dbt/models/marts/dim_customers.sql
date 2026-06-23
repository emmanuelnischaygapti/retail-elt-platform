-- dim_customers.sql
-- Dimension table: one row per customer with purchase history summary.
--
-- customer_id across channels:
--   web       → customer_email (e.g. alice123@gmail.com)
--   marketplace → opaque buyer_id (e.g. AMZ-BUYER-12345)
--   pos       → loyalty_card_num (e.g. LYL-12345) or NULL for anonymous

with orders as (
    select * from {{ ref('int_orders_unified') }}
),

customer_stats as (
    select
        customer_id,
        channel                             as acquisition_channel,
        count(distinct order_id)            as total_orders,
        sum(line_total_usd)                 as total_spend_usd,
        avg(line_total_usd)                 as avg_order_value_usd,
        min(ordered_at)                     as first_order_date,
        max(ordered_at)                     as last_order_date,
        -- Simple RFM-style segmentation based on total spend
        case
            when sum(line_total_usd) > 500  then 'HIGH_VALUE'
            when sum(line_total_usd) > 100  then 'MID_VALUE'
            else                                 'LOW_VALUE'
        end                                 as customer_segment
    from orders
    where customer_id is not null           -- exclude anonymous POS transactions
    group by customer_id, channel
)

select * from customer_stats
