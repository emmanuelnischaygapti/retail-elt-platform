# Data Dictionary — Retail ELT Platform

## RAW Schema

Tables in the RAW schema are exact copies of the source files — no transformation,
no type casting, no renaming. The dbt staging models do all of that.

### RAW_WEB_SALES
| Column | Type | Description |
|---|---|---|
| order_id | VARCHAR | Unique order identifier (UUID) |
| customer_email | VARCHAR | Customer email address |
| product_sku | VARCHAR | Product SKU code (e.g. SKU-001) |
| qty | NUMBER | Quantity ordered |
| unit_price | FLOAT | Unit price in USD |
| order_date | VARCHAR | Order date as string YYYY-MM-DD (cast to DATE in staging) |
| discount_pct | NUMBER | Discount percentage, integer 0–20 |

### RAW_MARKETPLACE_SALES
| Column | Type | Description |
|---|---|---|
| transaction_id | VARCHAR | Unique transaction identifier (UUID) |
| buyer_id | VARCHAR | Opaque marketplace buyer ID (e.g. AMZ-BUYER-12345) |
| asin | VARCHAR | Marketplace product identifier (e.g. B001A) |
| quantity | NUMBER | Units purchased |
| sale_price | FLOAT | Sale price per unit in USD |
| transaction_date | NUMBER | Unix timestamp in seconds (converted to DATE in staging) |
| marketplace_fee | FLOAT | Marketplace commission = 15% of sale_price |

### RAW_POS_TRANSACTIONS
| Column | Type | Description |
|---|---|---|
| receipt_id | VARCHAR | POS receipt identifier (e.g. RCP-123456) |
| loyalty_card_num | VARCHAR | Loyalty card number, nullable (~30% of rows are empty) |
| item_code | VARCHAR | Store item code (e.g. ITM-001) |
| units | NUMBER | Units purchased |
| price_per_unit | FLOAT | Unit price in USD |
| txn_datetime | VARCHAR | Transaction datetime in European format DD/MM/YYYY HH:MM |
| store_id | VARCHAR | Store identifier (e.g. STORE-PAR-01) |

---

## STAGING Schema

Staging models clean, type-cast, and rename raw columns into a consistent schema.
One model per source. Materialised as views (no storage cost).

### stg_web_sales / stg_marketplace_sales / stg_pos_transactions

All staging models expose these standardised columns:

| Column | Type | Description |
|---|---|---|
| order_id | VARCHAR | Unique order identifier |
| customer_id | VARCHAR | Customer identifier — email (web), buyer_id (marketplace), loyalty_card_num (POS) |
| product_id | VARCHAR | Standardised product identifier — SKU / ASIN / item_code |
| quantity | NUMBER | Units ordered |
| unit_price_usd | FLOAT | Unit price in USD |
| line_total_usd | FLOAT | Total line value after discounts / fees |
| ordered_at | DATE | Order date, standardised to DATE |
| channel | VARCHAR | Sales channel: web / marketplace / pos |

Additional columns by model:

| Model | Extra columns |
|---|---|
| stg_web_sales | `discount_rate` FLOAT (discount_pct / 100) |
| stg_marketplace_sales | `marketplace_fee_usd` FLOAT |
| stg_pos_transactions | `store_id` VARCHAR |

---

## STAGING Schema — Intermediate

### int_orders_unified

UNION ALL of all three staging models. One row per order line, all channels combined.
Materialised as a view. All mart models build from this single source.

| Column | Type | Description |
|---|---|---|
| order_id | VARCHAR | Unique order identifier |
| customer_id | VARCHAR | Customer identifier (channel-specific format) |
| product_id | VARCHAR | Product identifier |
| quantity | NUMBER | Units ordered |
| unit_price_usd | FLOAT | Unit price in USD |
| line_total_usd | FLOAT | Line total in USD |
| ordered_at | DATE | Order date |
| channel | VARCHAR | web / marketplace / pos |
| store_id | VARCHAR | Store identifier, null for web + marketplace |

---

## MARTS Schema

Mart models are the analyst-facing layer. Materialised as tables. BI tools connect here.

### fct_orders

Grain: one row per order. Primary table for revenue reporting.

| Column | Type | Description |
|---|---|---|
| order_id | VARCHAR | Primary key |
| customer_id | VARCHAR | FK to dim_customers |
| channel_name | VARCHAR | Sales channel: web / marketplace / pos |
| ordered_at | DATE | Order date |
| order_item_count | NUMBER | Number of distinct line items in this order |
| total_quantity | NUMBER | Total units ordered |
| total_order_value_usd | FLOAT | Total order value in USD |
| avg_unit_price_usd | FLOAT | Average unit price across line items |

### fct_order_items

Grain: one row per (order_id, product_id). Use for product-level revenue analysis.

| Column | Type | Description |
|---|---|---|
| order_item_id | VARCHAR | Surrogate key: MD5 hash of order_id + product_id |
| order_id | VARCHAR | FK to fct_orders |
| customer_id | VARCHAR | FK to dim_customers |
| product_id | VARCHAR | FK to dim_products |
| channel | VARCHAR | Sales channel |
| ordered_at | DATE | Order date |
| quantity | NUMBER | Units ordered |
| unit_price_usd | FLOAT | Unit price in USD |
| line_total_usd | FLOAT | Line total in USD |
| store_id | VARCHAR | Store identifier (null for online channels) |

### dim_products

Grain: one row per product. Derived from transaction data (no external product catalogue).

| Column | Type | Description |
|---|---|---|
| product_id | VARCHAR | Primary key (SKU / ASIN / item_code) |
| total_revenue_usd | FLOAT | Lifetime revenue for this product |
| total_units_sold | NUMBER | Total units sold across all channels |
| total_orders | NUMBER | Number of distinct orders containing this product |
| first_sale_date | DATE | Date of first sale |
| last_sale_date | DATE | Date of most recent sale |

### dim_customers

Grain: one row per (customer_id, acquisition_channel). Anonymous POS transactions excluded.

| Column | Type | Description |
|---|---|---|
| customer_id | VARCHAR | Customer identifier (channel-specific format) |
| acquisition_channel | VARCHAR | Channel where this customer was first seen |
| total_orders | NUMBER | Total number of orders |
| total_spend_usd | FLOAT | Lifetime spend in USD |
| avg_order_value_usd | FLOAT | Average order value |
| first_order_date | DATE | Date of first order |
| last_order_date | DATE | Date of most recent order |
| customer_segment | VARCHAR | HIGH_VALUE (>$500) / MID_VALUE (>$100) / LOW_VALUE |

### dim_channels

Grain: one row per sales channel (three rows total).

| Column | Type | Description |
|---|---|---|
| channel_id | VARCHAR | Primary key: web / marketplace / pos |
| channel_name | VARCHAR | Human-readable name: Website / Marketplace / Point of Sale |
| channel_type | VARCHAR | Online / In-Store |
| total_orders | NUMBER | Total orders through this channel |
| total_revenue_usd | FLOAT | Total revenue through this channel |
| avg_order_value_usd | FLOAT | Average order value for this channel |
| total_customers | NUMBER | Distinct customers seen on this channel |
| first_sale_date | DATE | Date of first recorded sale |
| last_sale_date | DATE | Date of most recent sale |

### dim_date

Grain: one row per calendar date (2020-01-01 to 2029-12-31, 3,653 rows).
Generated from Snowflake's GENERATOR() — no CSV seed required.

| Column | Type | Description |
|---|---|---|
| date_id | NUMBER | Integer key in YYYYMMDD format |
| full_date | DATE | Calendar date |
| year | NUMBER | Calendar year |
| quarter | NUMBER | Calendar quarter (1–4) |
| month_num | NUMBER | Month number (1–12) |
| month_name | VARCHAR | Month name (Jan / Feb …) |
| week_of_year | NUMBER | ISO week number |
| day_of_year | NUMBER | Day of year (1–366) |
| day_of_month | NUMBER | Day of month (1–31) |
| day_of_week | NUMBER | Day of week (0=Sunday … 6=Saturday) |
| day_name | VARCHAR | Day name (Mon / Tue …) |
| is_weekend | BOOLEAN | True for Saturday and Sunday |
| month_year_label | VARCHAR | Label for BI axis: "Jun 2026" |
