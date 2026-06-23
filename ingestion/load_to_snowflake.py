"""
load_to_snowflake.py

Loads the three generated source files into Snowflake's RAW schema.

Strategy: COPY INTO from a Snowflake internal stage.
  1. Create tables in RAW schema if they don't exist
  2. PUT the local files into a Snowflake internal stage
  3. COPY INTO the target tables from the stage
  4. Clean up the stage

This is the standard Snowflake bulk-load pattern — faster and more
reliable than row-by-row inserts for files of this size.

Credentials are read from environment variables — never hardcoded.
Set these before running:

    export SNOWFLAKE_ACCOUNT=your_account_identifier
    export SNOWFLAKE_USER=your_username
    export SNOWFLAKE_PASSWORD=your_password
    export SNOWFLAKE_WAREHOUSE=your_warehouse
    export SNOWFLAKE_DATABASE=RETAIL_DB
    export SNOWFLAKE_ROLE=your_role       (optional)

Usage:
    python ingestion/load_to_snowflake.py
"""

import json
import os

import snowflake.connector

# --- Read credentials from environment (never hardcode) ---------------
SNOWFLAKE_CONFIG = {
    "account":   os.environ["SNOWFLAKE_ACCOUNT"],
    "user":      os.environ["SNOWFLAKE_USER"],
    "password":  os.environ["SNOWFLAKE_PASSWORD"],
    "warehouse": os.environ["SNOWFLAKE_WAREHOUSE"],
    "database":  os.environ.get("SNOWFLAKE_DATABASE", "RETAIL_DB"),
    "role":      os.environ.get("SNOWFLAKE_ROLE", ""),
}

DATA_DIR = "data"

# --- DDL: RAW schema table definitions --------------------------------
# These match EXACTLY the column names from the generator — no cleaning,
# no renaming. Raw = as-received. The staging dbt models do the cleaning.

DDL_STATEMENTS = [
    "CREATE SCHEMA IF NOT EXISTS RAW",

    """
    CREATE TABLE IF NOT EXISTS RAW.RAW_WEB_SALES (
        order_id        VARCHAR,
        customer_email  VARCHAR,
        product_sku     VARCHAR,
        qty             NUMBER,
        unit_price      FLOAT,
        order_date      VARCHAR,   -- stored as string; dbt staging casts to DATE
        discount_pct    NUMBER
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS RAW.RAW_MARKETPLACE_SALES (
        transaction_id    VARCHAR,
        buyer_id          VARCHAR,
        asin              VARCHAR,
        quantity          NUMBER,
        sale_price        FLOAT,
        transaction_date  NUMBER,   -- Unix timestamp; dbt staging converts to TIMESTAMP
        marketplace_fee   FLOAT
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS RAW.RAW_POS_TRANSACTIONS (
        receipt_id        VARCHAR,
        loyalty_card_num  VARCHAR,
        item_code         VARCHAR,
        units             NUMBER,
        price_per_unit    FLOAT,
        txn_datetime      VARCHAR,  -- DD/MM/YYYY HH:MM; dbt staging parses this
        store_id          VARCHAR
    )
    """,
]


def get_connection():
    """Create and return a Snowflake connection."""
    conn_params = {k: v for k, v in SNOWFLAKE_CONFIG.items() if v}
    return snowflake.connector.connect(**conn_params)


def setup_schema(cursor) -> None:
    """Create RAW schema and tables if they don't already exist."""
    print("Setting up RAW schema and tables...")
    for ddl in DDL_STATEMENTS:
        cursor.execute(ddl)
    print("  Schema ready.")


def _file_uri(filepath: str) -> str:
    """Convert a local path to a file:// URI that Snowflake's PUT accepts on all platforms."""
    abs_path = os.path.abspath(filepath)
    # Windows: C:\foo\bar → /C:/foo/bar  (forward slashes, leading slash before drive)
    uri_path = abs_path.replace("\\", "/")
    if not uri_path.startswith("/"):
        uri_path = "/" + uri_path
    return f"file://{uri_path}"


def load_csv_to_table(cursor, filepath: str, table: str) -> None:
    """
    Load a CSV file into a Snowflake table via internal stage.
    Uses TRUNCATE + reload strategy (appropriate for daily full refresh
    of small synthetic source files).
    """
    stage = f"@%{table}"
    print(f"  Loading {filepath} → RAW.{table}")

    cursor.execute(f"TRUNCATE TABLE RAW.{table}")
    cursor.execute(f"PUT '{_file_uri(filepath)}' {stage} AUTO_COMPRESS=TRUE OVERWRITE=TRUE")
    cursor.execute(f"""
        COPY INTO RAW.{table}
        FROM {stage}
        FILE_FORMAT = (
            TYPE = 'CSV'
            FIELD_OPTIONALLY_ENCLOSED_BY = '"'
            SKIP_HEADER = 1
            EMPTY_FIELD_AS_NULL = TRUE
        )
        PURGE = TRUE
    """)
    print(f"  Done.")


def load_json_to_table(cursor, filepath: str, table: str) -> None:
    """
    Load a JSON file into Snowflake via internal stage.
    The file is an array of objects — we load each top-level object
    as a VARIANT row, then the staging dbt model extracts individual fields.

    This is a common pattern for semi-structured data in Snowflake:
    land raw JSON in a VARIANT column, parse in dbt.
    """
    # For simplicity in the learning project, we convert JSON to CSV for loading.
    # In production you'd use a VARIANT column + JSON file format.
    # We document this as a simplification in the runbook.
    import csv
    import tempfile

    print(f"  Loading {filepath} → RAW.{table}")

    with open(filepath, encoding="utf-8") as f:
        records = json.load(f)

    if not records:
        print("  No records to load.")
        return

    # Write to a temp CSV for bulk loading
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".csv", delete=False, encoding="utf-8"
    ) as tmp:
        writer = csv.DictWriter(tmp, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
        tmp_path = tmp.name

    stage = f"@%{table}"
    cursor.execute(f"TRUNCATE TABLE RAW.{table}")
    cursor.execute(f"PUT '{_file_uri(tmp_path)}' {stage} AUTO_COMPRESS=TRUE OVERWRITE=TRUE")
    cursor.execute(f"""
        COPY INTO RAW.{table}
        FROM {stage}
        FILE_FORMAT = (
            TYPE = 'CSV'
            FIELD_OPTIONALLY_ENCLOSED_BY = '"'
            SKIP_HEADER = 1
            EMPTY_FIELD_AS_NULL = TRUE
        )
        PURGE = TRUE
    """)
    os.unlink(tmp_path)
    print(f"  Done.")


def main() -> None:
    print("Connecting to Snowflake...")
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(f"USE DATABASE {SNOWFLAKE_CONFIG['database']}")
        if SNOWFLAKE_CONFIG.get("warehouse"):
            cursor.execute(f"USE WAREHOUSE {SNOWFLAKE_CONFIG['warehouse']}")

        setup_schema(cursor)
        cursor.execute("USE SCHEMA RAW")

        print("\nLoading source files into RAW schema...")
        load_csv_to_table(cursor, f"{DATA_DIR}/web_sales.csv",       "RAW_WEB_SALES")
        load_json_to_table(cursor, f"{DATA_DIR}/marketplace_sales.json", "RAW_MARKETPLACE_SALES")
        load_csv_to_table(cursor, f"{DATA_DIR}/pos_transactions.csv", "RAW_POS_TRANSACTIONS")

        print("\nAll files loaded successfully.")
        print("Next step: run dbt run --select staging to build staging models.")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
