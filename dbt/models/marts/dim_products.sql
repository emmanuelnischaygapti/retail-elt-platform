-- dim_products.sql
-- Dimension table: one row per product, with revenue stats.
--
-- In a production system, product master data would come from a separate
-- source (e.g. an ERP or product catalogue system). Here we derive it
-- from the transactions themselves — acceptable for a synthetic project.

with orders as (
    select * from {{ ref('int_orders_unified') }}
),

product_stats as (
    select
        product_id,
        sum(line_total_usd)     as total_revenue_usd,
        sum(quantity)           as total_units_sold,
        count(distinct order_id) as total_orders,
        min(ordered_at)         as first_sale_date,
        max(ordered_at)         as last_sale_date
    from orders
    group by product_id
)

select
    product_id,
    total_revenue_usd,
    total_units_sold,
    total_orders,
    first_sale_date,
    last_sale_date
from product_stats
