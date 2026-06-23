-- dim_channels.sql
-- Channel dimension: one row per sales channel with descriptive metadata
-- and aggregated performance stats.
--
-- In a production system with many channels this would be driven by a
-- config/seed file. Here we hardcode the three known channels and enrich
-- them with stats from the transaction data.

with channel_stats as (
    select
        channel,
        count(distinct order_id)    as total_orders,
        sum(line_total_usd)         as total_revenue_usd,
        avg(line_total_usd)         as avg_order_value_usd,
        count(distinct customer_id) as total_customers,
        min(ordered_at)             as first_sale_date,
        max(ordered_at)             as last_sale_date
    from {{ ref('int_orders_unified') }}
    group by channel
),

channel_meta as (
    select 'web'         as channel, 'Website'         as channel_name, 'Online'  as channel_type union all
    select 'marketplace' as channel, 'Marketplace'     as channel_name, 'Online'  as channel_type union all
    select 'pos'         as channel, 'Point of Sale'   as channel_name, 'In-Store' as channel_type
)

select
    m.channel                               as channel_id,
    m.channel_name,
    m.channel_type,
    coalesce(s.total_orders, 0)             as total_orders,
    coalesce(s.total_revenue_usd, 0)        as total_revenue_usd,
    s.avg_order_value_usd,
    coalesce(s.total_customers, 0)          as total_customers,
    s.first_sale_date,
    s.last_sale_date
from channel_meta m
left join channel_stats s on s.channel = m.channel
