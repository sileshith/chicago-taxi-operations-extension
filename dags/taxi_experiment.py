"""Reproducible analysis of the SIMULATED allocation experiment.

Checks inputs, runs the validation simulation, and writes a report. It is manual
only, cannot score the test period, cannot freeze a protocol, and has no step that
launches a pilot or promotes a policy. Those need a person.
"""
import hashlib
import os
from datetime import timedelta
from pathlib import Path
import subprocess
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

ROOT = Path(__file__).resolve().parents[1]
PYTHON = os.environ.get("TAXI_PIPELINE_PYTHON", str(ROOT / "scripts/pipeline_python"))
BASE = Path(os.environ.get("TAXI_EXPERIMENT_BASE", ROOT / "outputs/airflow-experiment"))

def target(run_id, try_number):
    return BASE / f"{hashlib.sha256(run_id.encode()).hexdigest()[:16]}-try{try_number}"

def call(*args):
    subprocess.run([PYTHON, *args], cwd=ROOT, check=True)

def check_inputs(**_):
    call("-c", "import json; from taxi import experiment as e; e.inputs(json.loads(e.CONFIG.read_text())); print('checksums ok')")

def simulate(dag_run, ti, params, **_):
    BASE.mkdir(parents=True, exist_ok=True)
    out = target(dag_run.run_id, ti.try_number)
    call("-m", "taxi.experiment", "validate", "--output", str(out), "--workers", "4",
         "--replications", str(int(params["replications"])))
    return str(out)

def report(ti, **_):
    call("-m", "taxi.experiment_report", ti.xcom_pull(task_ids="simulate_validation"))

with DAG("taxi_allocation_experiment", start_date=pendulum.datetime(2025, 7, 1, tz="UTC"), schedule=None,
         catchup=False, max_active_runs=1, is_paused_upon_creation=True, params={"replications": 20},
         default_args={"retries": 1, "retry_delay": timedelta(minutes=1), "execution_timeout": timedelta(minutes=30)},
         tags=["chicago-taxi", "experiment", "simulated"]) as dag:
    a = PythonOperator(task_id="check_inputs", python_callable=check_inputs)
    b = PythonOperator(task_id="simulate_validation", python_callable=simulate)
    c = PythonOperator(task_id="write_report", python_callable=report)
    a >> b >> c
