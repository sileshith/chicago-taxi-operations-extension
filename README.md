# Chicago Taxi Operations | Full-data Extension

This independent portfolio extension analyzes 9,793,810 City of Chicago reported taxi trips from January 2024 through June 2025. It combines spatial and temporal exploration, data-quality reconciliation, transparent pickup and trip-total baselines, and a practical path toward a reproducible operations workflow. The notebook uses aggregate Parquet inputs for EDA and provenance-listed clean trip-level Parquet for derived measures; the proposed app, orchestration and simulation are not deployed results.

## Attribution
Sileshi Hirpa independently extended the DAT 490 Quad Analytics capstone by Abdulrahman Kittaneh, Nardos Haile, Spartakus Kaviani and Sileshi Hirpa. The original team studied a sample; this is not a team-authored full-data submission or a cell-for-cell reproduction. Original team materials remain separate and untouched.

## Results at a glance
The snapshot spans 18 months and includes 275,650 trips with unknown pickup area. Community area 8 accounts for 2,072,058 pickups (about 21.2% of all reported trips). Counts describe reported completed trips, not all travel or requests.

On chronological validation, a rolling weekly lag has pickup WAPE 32.3%, versus 32.4% for the 2024 area-weekday-hour mean. On test, the fixed slot mean scores 27.4% versus 31.6% for the lag. These are historical baselines, not production forecasts; lower WAPE is better.

A 2024 pickup-area mean of reported trip totals, with a global fallback, has MAE $11.37 on validation and $11.85 on test, improvements of $6.93 and $7.13 over the global mean. Trip totals are not driver profit or take-home pay. See the [notebook](notebooks/chicago-taxi-operations-full-data.ipynb) for cohort definitions, exclusions, figures and interpretation.

## How to reproduce
From the project root, use Python 3.11 and a Jupyter kernel with DuckDB, NumPy, Matplotlib and Jupyter installed. GeoPandas is needed for the optional map. The core requirements file pins DuckDB only; a fully pinned, clean environment has not yet been validated.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt jupyter numpy matplotlib geopandas
.venv/bin/jupyter notebook notebooks/chicago-taxi-operations-full-data.ipynb
```

Before running all cells, supply the four aggregates in `data/snapshots/mixed-aggregate-20261226-0413/` and the clean files named in its provenance manifest at the expected paths. The optional spatial cell also needs the dated community-area boundary referenced in the notebook. These large local inputs are ignored by Git; a clone alone does not reproduce the run. See [data status](DATA-STATUS-20261226-0414.md) for the checkpoint and provenance.

## Data and limitations
Source: [City of Chicago Taxi Trips 2024–](https://data.cityofchicago.org/Transportation/Taxi-Trips-2024-/ajtu-isnz). The source is mutable, timestamps are rounded and locations may be suppressed. The verified clean-file audit finds 24,083 null trip totals, while an earlier requested count was 24,883; the 800-record difference and its effect on receipt estimates remain unresolved. Zeros are not treated as missing. Unknown areas, excluded durations and possible outliers require care.

The spatial and baseline results are descriptive; they do not establish causality or operational benefit. A two-zone arithmetic example is illustrative, not a completed replay. Independent reconciliation, clean-environment reproduction, validation by area and time, and local transfer remain future work.

## Structure and next steps
`notebooks/` contains the flagship analysis and embedded figures. `data/snapshots/` holds local ignored inputs and provenance. `docs/` holds portfolio material; [earlier engineering notes](docs/engineering-notes-2026-12-26.md) are a dated historical record. `taxi/`, `scripts/`, `dags/` and `tests/` contain independent pipeline work. Standalone figure exports can be added after review.

Next: implement idempotent Airflow ingestion and quality gates, prototype a read-only Streamlit coverage and forecast view, and evaluate a constrained offline allocation replay against a fixed policy. None is represented here as live or validated. For a synthetic local Airflow demo, see [airflow-local/AIRFLOW.md](airflow-local/AIRFLOW.md).