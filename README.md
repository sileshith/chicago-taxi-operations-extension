# Chicago Taxi Operations | Full-data Extension

![Chicago Taxi Operations Banner](docs/banner.png)

**9.79 million reported trips. 18 months. One independent extension from sample capstone to production-oriented portfolio.**

## Executive Summary

This project takes the original DAT 490 Quad Analytics capstone (sampled data) and rebuilds the analysis on the full City of Chicago taxi dataset: **9,793,810 reported trips** from January 2024 through June 2025.

Key results:
- Community area 8 accounts for ~21.2% of all pickups (2.07M trips).
- A 2024 area-weekday-hour mean achieves pickup WAPE of 32.4% (validation) and 27.4% (test).
- A pickup-area mean model for trip totals improves MAE by ~$7 over a global mean on both validation and test.
- 275,650 trips have unknown pickup area; 24,083 have no trip total.
- A day-ahead forecast cut test WAPE to 24.2% (2024 profile: 27.4%), but in **simulation** it did not serve more requests: -0.07 pp, 95% CI [-0.13, -0.01]. See [the allocation experiment](experiments/allocation/README.md).

The notebook, aggregates, and documentation form a reproducible foundation. The allocation simulation, a local read-only app, and an Airflow analysis workflow run locally. Nothing is deployed, and no field experiment has been run. This is an independent extension; original team materials are untouched.

## Attribution

Sileshi Hirpa independently extended the DAT 490 Quad Analytics capstone by Abdulrahman Kittaneh, Nardos Haile, Spartakus Kaviani, and Sileshi Hirpa. The original team worked with a sample. This repository is not a team-authored full-data submission. The full-data rebuild, pipeline, app, allocation simulation, and field-test design are independent additions.

## Results at a Glance

| Metric | Value |
|--------|-------|
| Total reported trips | 9,793,810 |
| Time span | Jan 2024 – Jun 2025 (18 months) |
| Unknown pickup area | 275,650 trips |
| Top community area (8) | 2,072,058 pickups (~21.2%) |
| Pickup WAPE (val / test) | 32.4% / 27.4% (area-weekday-hour mean) |
| Trip-total MAE improvement | ~$7 vs global mean |

Counts reflect City-reported completed trips only.

## How to Reproduce

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt jupyter numpy matplotlib geopandas
.venv/bin/jupyter notebook notebooks/chicago-taxi-operations-full-data.ipynb
```

Supply the four aggregate Parquet files in `data/snapshots/mixed-aggregate-20261226-0413/` and the clean trip files listed in the provenance manifest. Large data files are gitignored. See the notebook for paths.

## Data and Limitations

Source: City of Chicago Taxi Trips. The source is mutable, timestamps are rounded to 15 minutes, and some locations are suppressed.  
Null trip totals: 24,083, recounted from the clean trip files. An earlier note of 24,883 was likely a transcription error.  
Results are descriptive. They do not establish causality or measured operational benefit.

## Structure and Next Steps

- `notebooks/` — flagship analysis  
- `docs/` — portfolio deck and materials  
- `experiments/allocation/` — simulated policy comparison, frozen protocol, results, and field-test design  
- `taxi/`, `dags/`, `tests/` — pipeline, simulator, app, workflows, and tests  
- `airflow-local/` — synthetic Airflow demo (see `AIRFLOW.md`)  
- `data/snapshots/` — local ignored inputs  

**Next:** idempotent Airflow ingestion with real data-quality gates, and a stronger dispatch policy worth testing in simulation. Neither is live or validated in this repository.

## Local Airflow Demo

See [airflow-local/AIRFLOW.md](airflow-local/AIRFLOW.md) for the synthetic Docker Compose setup (`taxi_local_backfill` and `taxi_local_updates`). Both DAGs are paused and use synthetic data only.

