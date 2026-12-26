# Chicago Taxi Operations | Full-data Extension

![Chicago Taxi Operations Banner](docs/banner.png)

**9.79 million reported trips. 18 months. One independent extension from sample capstone to production-oriented portfolio.**

## Executive Summary

This project takes the original DAT 490 Quad Analytics capstone (sampled data) and rebuilds the analysis on the full City of Chicago taxi dataset: **9,793,810 reported trips** from January 2024 through June 2025.

Key results:
- Community area 8 accounts for ~21.2% of all pickups (2.07M trips).
- Simple chronological baselines achieve pickup WAPE of 32.3% (validation) and 27.4% (test).
- A pickup-area mean model for trip totals improves MAE by ~$7 over a global mean on both validation and test.
- 275,650 trips have unknown pickup area; an unresolved 800-record gap remains in null trip totals.

The notebook, aggregates, and documentation form a reproducible foundation. The Airflow orchestration, Streamlit app, and allocation simulation are designed but not yet deployed. This is an independent extension; original team materials are untouched.

## Attribution

Sileshi Hirpa independently extended the DAT 490 Quad Analytics capstone by Abdulrahman Kittaneh, Nardos Haile, Spartakus Kaviani, and Sileshi Hirpa. The original team worked with a sample. This repository is not a team-authored full-data submission.

## Results at a Glance

| Metric | Value |
|--------|-------|
| Total reported trips | 9,793,810 |
| Time span | Jan 2024 – Jun 2025 (18 months) |
| Unknown pickup area | 275,650 trips |
| Top community area (8) | 2,072,058 pickups (~21.2%) |
| Pickup WAPE (val / test) | 32.3% / 27.4% (baselines) |
| Trip-total MAE improvement | ~$7 vs global mean |

Counts reflect City-reported completed trips only.

## How to Reproduce

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt jupyter numpy matplotlib geopandas
.venv/bin/jupyter notebook notebooks/chicago-taxi-operations-full-data.ipynb
```

Supply the four aggregate Parquet files in `data/snapshots/mixed-aggregate-20261226-0413/` and the clean trip files listed in the provenance manifest. Large data files are gitignored. See the notebook and data status notes for paths.

## Data and Limitations

Source: City of Chicago Taxi Trips. The source is mutable, timestamps are rounded to 15 minutes, and some locations are suppressed.  
Null trip totals: 24,083 verified (earlier count 24,883; 800-record gap unresolved).  
Results are descriptive. They do not establish causality or measured operational benefit.

## Structure and Next Steps

- `notebooks/` — flagship analysis  
- `docs/` — portfolio deck and materials  
- `airflow-local/` — synthetic Airflow demo (see `AIRFLOW.md`)  
- `data/snapshots/` — local ignored inputs  

**Next:** idempotent Airflow ingestion with real data-quality gates, read-only Streamlit view, and constrained allocation replay. None of these are live or validated in this repository.

## Local Airflow Demo

See [airflow-local/AIRFLOW.md](airflow-local/AIRFLOW.md) for the synthetic Docker Compose setup (`taxi_local_backfill` and `taxi_local_updates`). Both DAGs are paused and use synthetic data only.

