# Retail Orchestrated ELT Platform

> End-to-end ELT pipeline for a multi-channel retail business — Airflow-orchestrated, dbt-transformed, Snowflake-warehoused, with automated data quality testing and CI/CD.

**Status:** ✅ Complete and running

## Business Problem

A mid-size e-commerce retailer sells across three channels: their own website, a third-party marketplace, and physical stores. Each channel generates sales data in a different format. Without a unified pipeline, analysts spend hours manually reconciling CSVs instead of generating insights.

This project builds a single source of truth: raw data from all three channels flows into Snowflake, gets cleaned and unified by dbt, and surfaces in a BI dashboard — refreshed automatically every day via Airflow, with data quality tests catching problems before they reach analysts.

## Architecture

```
Python Generator → 3 source files (CSV/JSON)
       ↓
Python Ingestion script → Snowflake RAW schema
       ↓
dbt (staging models) → Snowflake STAGING schema
       ↓
dbt (mart models) → Snowflake MARTS schema (star schema)
       ↓
BI Dashboard (Metabase / Power BI)

Orchestration: Apache Airflow (Docker Compose) — daily @ 6am
CI/CD: GitHub Actions — dbt compile + test on every push
```

## Tech Stack

| Layer | Technology |
|---|---|
| Orchestration | Apache Airflow 2.x (Docker Compose) |
| Transformation | dbt Core |
| Warehouse | Snowflake |
| Data generation | Python |
| Ingestion | Python + Snowflake Connector |
| Containerisation | Docker + Docker Compose |
| CI/CD | GitHub Actions |
| BI | Metabase (Docker) |

## Repository Structure

```
retail-elt-platform/
├── airflow/
│   └── dags/
│       └── retail_elt_dag.py       ← main Airflow DAG
├── dbt/
│   ├── models/
│   │   ├── staging/                ← one model per source, typed + renamed
│   │   ├── intermediate/           ← unified cross-channel orders
│   │   └── marts/                  ← star schema: facts + dimensions
│   ├── seeds/                      ← dim_date seed file
│   └── macros/                     ← reusable SQL macros
├── generator/
│   └── generate_source_files.py    ← synthetic retail data generator
├── ingestion/
│   └── load_to_snowflake.py        ← loads raw files into Snowflake
├── .github/workflows/
│   └── dbt_ci.yml                  ← CI: dbt compile + test on every push
└── docs/
    ├── data_dictionary.md
    └── runbook.md
```

## KPIs Tracked

- Total revenue by channel (web / marketplace / POS)
- Top 10 products by revenue
- Monthly active customers
- Average order value by channel
- Pipeline reliability (% of daily DAG runs succeeding)

## Prerequisites

- Docker Desktop installed and running
- Snowflake account (free trial sufficient)
- Python 3.8+
- dbt Core (`pip install dbt-snowflake`)

## Live Results

| Layer | What's running |
|---|---|
| Snowflake RAW | 200 web + 150 marketplace + 100 POS records loaded |
| Snowflake STAGING | 3 views (stg_web_sales, stg_marketplace_sales, stg_pos_transactions) |
| Snowflake MARTS | 6 tables — fct_orders (450), fct_order_items (450), dim_customers (418), dim_products (24), dim_channels (3), dim_date (3,653) |
| dbt tests | 43/43 passing |
| Unit tests | 22/22 passing |
| Airflow | DAG `retail_elt_pipeline` running on Docker Compose, scheduled daily @ 06:00 UTC |

## Getting Started

See [`docs/runbook.md`](docs/runbook.md) for full step-by-step setup instructions.

## Security Notes

- Snowflake credentials are stored in Airflow's encrypted connections store — never in DAG code
- `dbt/profiles.yml` is gitignored — only `profiles.yml.example` is committed
- GitHub Actions uses GitHub Secrets for CI credentials

## Cost

- Snowflake: free 30-day trial ($400 credits)
- Airflow: runs locally via Docker Compose — zero cloud cost
- GitHub Actions: free tier sufficient

## Future Improvements

- Migrate Airflow to AWS MWAA for production-grade managed orchestration
- Add Great Expectations for deeper data profiling
- Add dbt Exposures to link mart models to dashboard consumers
- Implement dbt snapshots for slowly changing dimensions

## Author

Emmanuel Nischay Gapti — MSc Data Science & Analytics, EPITA Paris
