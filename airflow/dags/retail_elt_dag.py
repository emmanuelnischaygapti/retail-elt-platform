"""
retail_elt_dag.py

Airflow DAG: retail_elt_pipeline

Orchestrates the full daily ELT pipeline for the retail platform:

  1. generate_source_files  — create synthetic source CSVs/JSON for the run date
  2. load_to_snowflake_raw  — bulk-load files into Snowflake RAW schema
  3. dbt_run_staging        — dbt run --select staging
  4. dbt_test_staging       — dbt test --select staging (halts pipeline on failure)
  5. dbt_run_intermediate   — dbt run --select intermediate
  6. dbt_run_marts          — dbt run --select marts
  7. dbt_test_marts         — dbt test --select marts
  8. notify_success         — log success (extend to Slack/email in production)

On any task failure: on_failure_callback fires and logs an alert.

Schedule: daily at 06:00 UTC
"""

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.models import Variable
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

# --- Default args applied to every task -----------------------------------
default_args = {
    "owner": "emmanuel",
    "depends_on_past": False,
    "start_date": datetime(2026, 6, 1),
    "email_on_failure": False,   # set True + configure SMTP for production alerting
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

# Paths inside the Airflow container (mounted via docker-compose.yml volumes)
DBT_PROJECT_DIR  = "/opt/airflow/dbt"
DBT_PROFILES_DIR = "/opt/airflow/dbt"
DATA_DIR         = "/opt/airflow/data"


def on_failure_callback(context):
    """
    Called automatically by Airflow when any task fails.
    Extend this to send a Slack message or email in production.
    """
    task_id        = context["task_instance"].task_id
    dag_id         = context["task_instance"].dag_id
    execution_date = context["execution_date"]
    print(
        f"PIPELINE FAILURE ALERT\n"
        f"  DAG:  {dag_id}\n"
        f"  Task: {task_id}\n"
        f"  Date: {execution_date}\n"
        f"  Action: check task logs in Airflow UI → http://localhost:8080"
    )


def _snowflake_env() -> dict:
    """
    Build the Snowflake credential env dict for subprocess calls.

    Credentials are injected into the container via docker-compose env_file (.env).
    We read them here from os.environ so they're never hardcoded in this file.
    """
    return {
        **os.environ,   # pass through all existing env vars (PATH etc.)
        "SNOWFLAKE_ACCOUNT":   os.environ.get("SNOWFLAKE_ACCOUNT", ""),
        "SNOWFLAKE_USER":      os.environ.get("SNOWFLAKE_USER", ""),
        "SNOWFLAKE_PASSWORD":  os.environ.get("SNOWFLAKE_PASSWORD", ""),
        "SNOWFLAKE_WAREHOUSE": os.environ.get("SNOWFLAKE_WAREHOUSE", ""),
        "SNOWFLAKE_DATABASE":  os.environ.get("SNOWFLAKE_DATABASE", "RETAIL_DB"),
        "SNOWFLAKE_ROLE":      os.environ.get("SNOWFLAKE_ROLE", ""),
    }


def run_generate_source_files(**context):
    """
    Generates synthetic source files for the Airflow execution date.

    Reads the Airflow Variable 'generator_mode' (default: 'incremental').
    Set it to 'full' in the Airflow UI (Admin → Variables) for the initial
    30-day history load, then leave it as 'incremental' for daily runs.
    """
    import subprocess

    execution_date = context["ds"]   # YYYY-MM-DD string from Airflow

    # Variable.get() is the correct Airflow 2.x API for reading DAG variables.
    # The default_var means the DAG still works if the variable isn't set.
    mode = Variable.get("generator_mode", default_var="incremental")

    result = subprocess.run(
        [
            "python",
            "/opt/airflow/generator/generate_source_files.py",
            "--mode",       mode,
            "--date",       execution_date,
            "--output-dir", DATA_DIR,
        ],
        capture_output=True,
        text=True,
    )
    print(result.stdout)
    if result.returncode != 0:
        raise RuntimeError(f"Generator failed:\n{result.stderr}")


def run_load_to_snowflake(**context):
    """
    Loads the generated source files into Snowflake's RAW schema.
    Snowflake credentials are passed via environment variables (from .env file).
    """
    import subprocess

    result = subprocess.run(
        ["python", "/opt/airflow/ingestion/load_to_snowflake.py"],
        capture_output=True,
        text=True,
        env=_snowflake_env(),
    )
    print(result.stdout)
    if result.returncode != 0:
        raise RuntimeError(f"Ingestion failed:\n{result.stderr}")


def notify_success_fn(**context):
    """Log pipeline success. Extend to Slack/email in production."""
    print(
        f"PIPELINE SUCCESS\n"
        f"  DAG:            retail_elt_pipeline\n"
        f"  Execution date: {context['ds']}\n"
        f"  All tasks completed. Mart tables are up to date."
    )


# --- DAG definition -------------------------------------------------------
with DAG(
    dag_id="retail_elt_pipeline",
    default_args=default_args,
    description="Daily ELT: generate source files → load → dbt staging → dbt marts",
    schedule_interval="0 6 * * *",   # daily at 06:00 UTC
    catchup=False,                    # never backfill historical runs automatically
    tags=["retail", "elt", "dbt", "snowflake"],
    on_failure_callback=on_failure_callback,
) as dag:

    # Task 1: Generate synthetic source files for today's execution date
    generate_source_files = PythonOperator(
        task_id="generate_source_files",
        python_callable=run_generate_source_files,
        provide_context=True,
    )

    # Task 2: Load raw files into Snowflake RAW schema
    load_to_snowflake_raw = PythonOperator(
        task_id="load_to_snowflake_raw",
        python_callable=run_load_to_snowflake,
        provide_context=True,
    )

    # Task 3: Run dbt staging models (view layer — rename, cast, add channel)
    dbt_run_staging = BashOperator(
        task_id="dbt_run_staging",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} && "
            f"dbt run --select staging --profiles-dir {DBT_PROFILES_DIR}"
        ),
    )

    # Task 4: Test staging models — pipeline halts here if any test fails.
    # This prevents bad data from ever reaching the mart tables.
    dbt_test_staging = BashOperator(
        task_id="dbt_test_staging",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} && "
            f"dbt test --select staging --profiles-dir {DBT_PROFILES_DIR}"
        ),
    )

    # Task 5: Run intermediate model (cross-channel UNION ALL)
    dbt_run_intermediate = BashOperator(
        task_id="dbt_run_intermediate",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} && "
            f"dbt run --select intermediate --profiles-dir {DBT_PROFILES_DIR}"
        ),
    )

    # Task 6: Run mart models (fact + dimension tables)
    dbt_run_marts = BashOperator(
        task_id="dbt_run_marts",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} && "
            f"dbt run --select marts --profiles-dir {DBT_PROFILES_DIR}"
        ),
    )

    # Task 7: Test mart models — confirms referential integrity and business rules
    dbt_test_marts = BashOperator(
        task_id="dbt_test_marts",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} && "
            f"dbt test --select marts --profiles-dir {DBT_PROFILES_DIR}"
        ),
    )

    # Task 8: Notify success
    notify_success = PythonOperator(
        task_id="notify_success",
        python_callable=notify_success_fn,
        provide_context=True,
    )

    # --- Task dependencies (the DAG shape) --------------------------------
    # >> means "runs after". This chain defines the DAG's directed graph.
    (
        generate_source_files
        >> load_to_snowflake_raw
        >> dbt_run_staging
        >> dbt_test_staging
        >> dbt_run_intermediate
        >> dbt_run_marts
        >> dbt_test_marts
        >> notify_success
    )
