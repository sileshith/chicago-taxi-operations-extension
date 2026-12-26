"""Chicago Taxi ingestion DAGs. Run with a separate pipeline environment."""
import hashlib
import logging
import os
from pathlib import Path
import subprocess
from datetime import timedelta
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(os.environ.get("TAXI_PIPELINE_PYTHON", ROOT / ".venv/bin/python")).resolve()
BASE = Path(os.environ.get("TAXI_SNAPSHOT_BASE", ROOT / "data/airflow-snapshots")).resolve()
DEFAULTS = {"retries": 2, "retry_delay": timedelta(minutes=5),
            "execution_timeout": timedelta(hours=12)}

def ingest(month, dag_run, **context):
    # A stable ID per DAG run means retries resume. A new run creates a snapshot.
    key = f"{dag_run.dag_id}|{dag_run.run_id}"
    snapshot_id = "af-" + hashlib.sha256(key.encode()).hexdigest()[:24]
    logging.info("partition=%s snapshot=%s base=%s", month, snapshot_id, BASE)
    if not PYTHON.is_file():
        raise RuntimeError(f"Pipeline Python missing: {PYTHON}")
    subprocess.run([str(PYTHON), "-m", "taxi.download", month, snapshot_id,
                    "--base", str(BASE), "--page-size", "5000"], cwd=ROOT, check=True)

def ingest_previous_month(data_interval_end, dag_run, **context):
    # At the 15th-of-month scheduled run, refresh the previous calendar month.
    month = data_interval_end.subtract(months=1).strftime("%Y-%m")
    ingest(month=month, dag_run=dag_run)

with DAG("taxi_historical_backfill", start_date=pendulum.datetime(2025, 7, 1, tz="UTC"),
         schedule=None, catchup=False, max_active_runs=1, max_active_tasks=1,
         default_args=DEFAULTS, is_paused_upon_creation=True,
         tags=["chicago-taxi", "backfill"]) as historical:
    previous = None
    for month in [f"2024-{m:02d}" for m in range(1, 13)] + [f"2025-{m:02d}" for m in range(1, 7)]:
        task = PythonOperator(task_id=f"partition_{month.replace('-', '_')}",
                              python_callable=ingest, op_kwargs={"month": month})
        if previous is not None:
            previous >> task
        previous = task

with DAG("taxi_scheduled_updates", start_date=pendulum.datetime(2025, 7, 15, tz="UTC"),
         schedule="0 6 15 * *", catchup=False, max_active_runs=1, max_active_tasks=1,
         default_args=DEFAULTS, is_paused_upon_creation=True,
         tags=["chicago-taxi", "update"]) as updates:
    PythonOperator(task_id="previous_month", python_callable=ingest_previous_month)
