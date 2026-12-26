"""Offline Airflow wiring demo: synthetic records only, no source or outputs."""
import logging
from datetime import timedelta
import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

def extract(mode, data_interval_end, **_):
    if mode == "backfill":
        months = [f"2024-{m:02d}" for m in range(1, 13)]
        months += [f"2025-{m:02d}" for m in range(1, 7)]
    else:
        months = [data_interval_end.subtract(months=1).strftime("%Y-%m")]
    logging.info("Synthetic extraction for %s; no City data downloaded", months)
    return [{"partition": m, "trip_id": f"sample-{m}", "trip_total": 1.0} for m in months]

def quality_check(ti, **_):
    rows = ti.xcom_pull(task_ids="extract")
    ids = [row["trip_id"] for row in rows]
    if not rows or len(ids) != len(set(ids)) or any(row["trip_total"] < 0 for row in rows):
        raise ValueError("Synthetic data-quality check failed")
    logging.info("Synthetic checks passed; real counts, nulls and source drift are TODO")
    return rows

def transform(ti, **_):
    rows = ti.xcom_pull(task_ids="quality_check")
    return {"partitions": [r["partition"] for r in rows], "synthetic_rows": len(rows)}

def publish(ti, **_):
    logging.info("Dry-run only; nothing published: %s", ti.xcom_pull(task_ids="transform"))

def make_dag(dag_id, schedule, mode):
    with DAG(
        dag_id=dag_id, start_date=pendulum.datetime(2025, 7, 15, tz="UTC"),
        schedule=schedule, catchup=False, max_active_runs=1,
        is_paused_upon_creation=True,
        default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
        tags=["chicago-taxi", "local", "synthetic"],
    ) as dag:
        a = PythonOperator(task_id="extract", python_callable=extract, op_kwargs={"mode": mode})
        b = PythonOperator(task_id="quality_check", python_callable=quality_check)
        c = PythonOperator(task_id="transform", python_callable=transform)
        d = PythonOperator(task_id="publish", python_callable=publish)
        a >> b >> c >> d
    return dag

backfill = make_dag("taxi_local_backfill", None, "backfill")
updates = make_dag("taxi_local_updates", "0 6 15 * *", "update")
