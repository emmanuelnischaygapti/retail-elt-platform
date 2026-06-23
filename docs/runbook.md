# Runbook — Retail ELT Platform

Step-by-step setup and run guide. Follow in order on first setup.

---

## Prerequisites

- Python 3.8+
- Docker Desktop (running)
- Snowflake account (free 30-day trial is enough)
- Git

---

## Step 1 — Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/retail-elt-platform.git
cd retail-elt-platform
```

---

## Step 2 — Set up Snowflake

Log into your Snowflake account and run this SQL (Worksheets → new worksheet):

```sql
CREATE DATABASE RETAIL_DB;
CREATE WAREHOUSE COMPUTE_WH WITH WAREHOUSE_SIZE = 'XSMALL' AUTO_SUSPEND = 60;
CREATE ROLE TRANSFORMER;

GRANT USAGE ON DATABASE RETAIL_DB TO ROLE TRANSFORMER;
GRANT CREATE SCHEMA ON DATABASE RETAIL_DB TO ROLE TRANSFORMER;
GRANT ROLE TRANSFORMER TO USER YOUR_USERNAME;   -- replace with your Snowflake username
```

---

## Step 3 — Create your .env file (credentials for Docker Compose)

```bash
cp .env.example .env
# Edit .env and fill in your real Snowflake credentials
```

`.env.example` template (also create this file):
```
SNOWFLAKE_ACCOUNT=your_account_identifier   # e.g. xy12345.eu-west-1
SNOWFLAKE_USER=your_username
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=RETAIL_DB
SNOWFLAKE_ROLE=TRANSFORMER
```

`.env` is gitignored — it will never be committed.

---

## Step 4 — Set up dbt profiles.yml (for local dbt runs outside Docker)

```bash
cp dbt/profiles.yml.example dbt/profiles.yml
# Edit dbt/profiles.yml with your real Snowflake credentials
# This file is gitignored — it will never be committed
```

---

## Step 5 — Install Python dependencies

```bash
pip install dbt-snowflake snowflake-connector-python pytest
```

---

## Step 6 — Generate synthetic source files

```bash
# Full historical load (run once at project start — generates 30 days of data)
python generator/generate_source_files.py --mode full

# You should see timestamped log output and three files created:
#   data/web_sales.csv
#   data/marketplace_sales.json
#   data/pos_transactions.csv
```

---

## Step 7 — Load raw data into Snowflake

```bash
# Set credentials as env vars (or use the .env file with dotenv)
export SNOWFLAKE_ACCOUNT=your_account
export SNOWFLAKE_USER=your_user
export SNOWFLAKE_PASSWORD=your_password
export SNOWFLAKE_WAREHOUSE=COMPUTE_WH
export SNOWFLAKE_DATABASE=RETAIL_DB
export SNOWFLAKE_ROLE=TRANSFORMER

python ingestion/load_to_snowflake.py
```

Expected output: confirmation that RAW_WEB_SALES, RAW_MARKETPLACE_SALES, and RAW_POS_TRANSACTIONS were loaded.

---

## Step 8 — Run dbt transformations

```bash
cd dbt
dbt deps          # install dbt_utils package
dbt run           # build all models (staging → intermediate → marts)
dbt test          # run all data quality tests
dbt docs generate # build lineage documentation
dbt docs serve    # open lineage graph at http://localhost:8080
```

---

## Step 9 — Run unit tests

```bash
# From the project root
pytest tests/ -v
```

All tests should pass without any AWS or Snowflake credentials.

---

## Step 10 — Start Airflow (Docker Compose)

```bash
# First time only — initialise the Airflow metadata DB and create admin user
docker-compose up airflow-init

# Wait for it to finish (you'll see "airflow-init exited with code 0"), then:
docker-compose up -d

# Open the Airflow UI
# http://localhost:8080  (username: airflow  password: airflow)
```

In the Airflow UI:
1. **Admin → Variables** → create variable `generator_mode` with value `incremental`
   (for the initial run, set it to `full`, trigger the DAG, then change back to `incremental`)
2. **DAGs** → enable `retail_elt_pipeline`
3. Click the play button → **Trigger DAG** to run it manually and verify the full pipeline

---

## Step 11 — Set up GitHub Actions CI (optional but recommended)

1. Go to your GitHub repo → Settings → Secrets and variables → Actions
2. Add these secrets:
   - `SNOWFLAKE_ACCOUNT`
   - `SNOWFLAKE_USER`
   - `SNOWFLAKE_PASSWORD`
   - `SNOWFLAKE_WAREHOUSE`
   - `SNOWFLAKE_ROLE`
3. Push to `main` — the CI workflow triggers automatically and runs `dbt compile` + `dbt test`

---

## Stopping and cleaning up

```bash
# Stop Airflow
docker-compose down

# Stop Airflow AND delete the metadata database (full reset)
docker-compose down --volumes
```

---

## Infrastructure log

| Date | Action |
|---|---|
| 2026-06-21 | Project scaffolded — folder structure, generator, ingestion, dbt models |
| 2026-06-23 | Generator upgraded: argparse, --mode incremental/full, --date, logging |
| 2026-06-23 | Added missing mart models: fct_order_items, dim_channels, dim_date |
| 2026-06-23 | Added generate_surrogate_key macro, unit tests, fixed docker-compose |
