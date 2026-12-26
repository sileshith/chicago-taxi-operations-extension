# Local Airflow: synthetic wiring

This isolated Compose project demonstrates orchestration only. It mounts only `airflow-local/dags`, not the older repository-level ingestion DAGs. It downloads no City data and publishes nothing. Both DAGs are paused on creation.

- `taxi_local_backfill`: manual flow over synthetic Jan 2024–Jun 2025 partitions.
- `taxi_local_updates`: monthly on the 15th at 06:00 UTC, selecting the previous calendar month.
- Each uses extract -> quality_check -> transform -> publish, two retries with a one-minute delay, and one active run. The quality task checks only the tiny synthetic sample; real data checks are placeholders.

## Run with Docker Compose

Prerequisite: Docker Desktop with Compose. From the repository root:

```sh
cd airflow-local
docker compose up -d
docker compose logs airflow
docker compose exec airflow cat /opt/airflow/standalone_admin_password.txt
```

The official Apache Airflow 2.10.5 image is pulled on first start. Once ready, open http://localhost:8080 and log in as `admin` with the generated password (also shown in startup logs). This is a local SQLite/SequentialExecutor demo, not a production scheduler. The scheduled DAG remains paused unless explicitly enabled.

Smoke both flows without unpausing them:

```sh
docker compose exec airflow airflow dags list-import-errors
docker compose exec airflow airflow dags test taxi_local_backfill 2025-07-15
docker compose exec airflow airflow dags test taxi_local_updates 2025-08-15T06:00:00+00:00
docker compose down
```

`down` stops the demo and retains its named volume. Both DAG tests succeeded with isolated native Airflow 2.10.5 on this Mac. Docker was unavailable, so Compose runtime remains untested.

## Before production

Replace synthetic steps with partitioned ingestion and verified snapshot/aggregation work, with stable run IDs, idempotent retries, atomic outputs and provenance. Implement gates for schema, partition coverage, source/count drift, duplicate IDs, nulls and ranges; reconcile the unresolved 24,083 versus 24,883 missing-total count. Add alerting, ownership, secrets management, a durable metadata database and executor, monitoring, recovery tests and deployment controls. Full simulation, clean-environment reproduction and live deployment remain deferred.


## Before connecting real data or unpausing

Keep both DAGs paused until the following work is complete:

- Replace the synthetic steps with authorized partitioned ingestion, verified snapshots and aggregation, and versioned publication. Add stable run IDs, idempotent retries, atomic outputs and provenance.
- Implement and test real quality gates for schema, coverage, source/count drift, duplicate IDs, nulls and ranges. Reconcile the 24,083 versus 24,883 missing-total counts.
- Configure secrets and storage, a durable metadata database and executor, ownership, monitoring, alerts, recovery and deployment controls; validate end to end in a clean environment.
- Review source access and schedules, test backfills and reruns, and explicitly approve activation before unpausing. This demo does not connect real data or publish outputs.
