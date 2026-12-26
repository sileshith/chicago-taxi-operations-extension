"""Offline synthetic smoke DAG; not a production data run."""
import os
from pathlib import Path
import subprocess
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(os.environ.get("TAXI_PIPELINE_PYTHON", ROOT / ".venv/bin/python")).resolve()

def synthetic_test():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("SOCRATA_APP_TOKEN", None)
    subprocess.run([str(PYTHON), "-m", "unittest", "discover", "-s", "tests",
                    "-p", "test_download.py", "-v"], cwd=ROOT, env=env, check=True)

with DAG("taxi_pipeline_smoke", start_date=pendulum.datetime(2025, 7, 1, tz="UTC"),
         schedule=None, catchup=False, is_paused_upon_creation=True,
         tags=["chicago-taxi", "synthetic"]) as smoke:
    PythonOperator(task_id="mocked_download_resume", python_callable=synthetic_test)
