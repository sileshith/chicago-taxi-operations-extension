# Local Airflow (experimental)
Run from the project root on a fresh checkout with Python 3.11. Do not reuse an existing Airflow home or research environment. The commands below assume `.venv` is already installed using README.md.
```sh
test ! -e data/airflow-venv && python3.11 -m venv data/airflow-venv
data/airflow-venv/bin/pip install 'apache-airflow==2.10.5' --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.11.txt
mkdir data/airflow-home
export AIRFLOW_HOME="$PWD/data/airflow-home"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False AIRFLOW__CORE__EXECUTOR=SequentialExecutor
export TAXI_PIPELINE_PYTHON="$PWD/scripts/pipeline_python" PYTHONDONTWRITEBYTECODE=1
unset SOCRATA_APP_TOKEN
data/airflow-venv/bin/airflow db migrate
data/airflow-venv/bin/airflow dags list
data/airflow-venv/bin/airflow dags test taxi_pipeline_smoke 2025-07-02
```
If the new venv or home path already exists, choose a new path rather than replacing it. Install only into the separate Airflow venv. `scripts/pipeline_python` is required: the DAG currently resolves interpreter paths and would otherwise follow the `.venv` symlink to a Python without DuckDB. Ensure the wrapper is executable.
`taxi_pipeline_smoke` is offline and runs two mocked downloader tests. On this Mac it succeeded on 2026-12-26 with the wrapper: local evidence is `data/airflow-smoke-wrapper-20261226.log`, ignored by Git. An earlier attempt without the wrapper failed to import DuckDB: `data/airflow-smoke-20261226.log`. Neither is a production-data DAG run.
`taxi_historical_backfill` defines 18 sequential monthly tasks, with two retries and a stable snapshot ID for a DAG run. `taxi_scheduled_updates` is initially paused and defines a prior-month refresh on the 15th at 06:00 UTC. Both call the downloader; retries resume the same run, while a new DAG run creates a new snapshot. Neither has been executed end to end or scheduled here. Review source and disk/network needs before running; source revisions and count drift can prevent completion. No scheduler was started.

`taxi_allocation_experiment` checks inputs, runs the simulated allocation analysis on the validation period and writes a report. On 2026-12-26 it completed with `airflow dags test taxi_allocation_experiment 2025-07-02 -c '{"replications": 2}'`. It is manual, paused, and cannot score the test period or promote a policy.
