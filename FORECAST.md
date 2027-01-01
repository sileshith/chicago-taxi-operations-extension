# Retrospective pickup forecasting (independent extension)

`taxi.forecast` estimates reported pickups by community area and local clock hour. This is a fixed-origin retrospective experiment, not a deployed or verified point-in-time system. The original capstone revenue comparison is a different task.

## Method
The training interval is [2024-01-01, 2025-01-01); validation is [2025-01-01, 2025-04-01); test is [2025-04-01, 2025-07-01). Three frozen profiles use only event times in 2024: the area-wide hourly mean, the area and hour-of-week mean over 2024, and an area and hour-of-week mean over the final 56 days of 2024. The latter is the candidate forecast; the first two are baselines. MAE and RMSE are calculated separately by split over area-hours. No validation or test observations fit the profiles.

City source records are mutable and no historical publication timestamp is reconstructed. The experiment assumes 2024 records were available at the cutoff; later corrections and reporting lag may make this assumption false. Thus results are conditional retrospective estimates, not evidence that the same values were actually available then. A production forecast requires archived as-of snapshots, explicit publication-lag handling and prospective evaluation. Missing or invalid community areas are excluded and counted in provenance. Synthetic zeros represent no reported trips, not necessarily no demand. Timestamps are naive local clock hours; repeated fall DST hours are merged and the spring gap is included. All predictions are fractional expectations.

## Run after all 18 complete snapshots exist
Select one verified snapshot per month. If they all use the same run ID, this example works in bash or zsh from the repository root (replace the two placeholders with new names):
```sh
RUN_ID=YOUR_COMPLETE_RUN_ID
roots=()
for m in 2024-{01..12} 2025-{01..06}; do roots+=("data/snapshots/$m/$RUN_ID"); done
.venv/bin/python -m taxi.forecast --output outputs/UNIQUE_FORECAST_RUN "${roots[@]}"
```
If run IDs differ, supply the 18 root paths individually. The command verifies completion and checksums, rejects missing or duplicate months, and refuses an existing output directory. It writes predictions.parquet, metrics.parquet and provenance.json there. Incomplete output directories after failures are retained; choose a new name, do not silently replace one.

## Verified so far
Unit tests exercised the split boundaries, frozen cutoff and rejection of missing snapshots. An integration test used 18 one-row mocked monthly snapshots to exercise ingestion, output generation and refusal to replace output. These tests used synthetic data only. No full-data output from the `taxi.forecast` command is included in this repository. The tests do not establish historical data availability or production readiness.

## Full-data baseline results
The notebook `notebooks/chicago-taxi-operations-full-data.ipynb` scores three simple baselines on the full 2026-12-26 snapshot, using the same split dates. It runs its own queries and does not call `taxi.forecast`. Fixed means are fitted on 2024 only. The weekly lag uses the observed count from the same area and hour one week earlier.

| Split | Baseline | MAE | RMSE | WAPE |
|---|---|---|---|---|
| Validation | 2024 area mean | 6.16 | 22.17 | 73.5% |
| Validation | 2024 area-weekday-hour mean | 2.72 | 9.84 | 32.4% |
| Validation | Last week, same area-hour | 2.70 | 9.78 | 32.3% |
| Test | 2024 area mean | 7.14 | 26.45 | 65.7% |
| Test | 2024 area-weekday-hour mean | 2.98 | 11.39 | 27.4% |
| Test | Last week, same area-hour | 3.43 | 12.83 | 31.6% |

The weekly lag has a slight lead on validation, while the area-weekday-hour mean has the lowest error on test. MAE and RMSE are in pickups per area-hour. Area-hours with no reported trips are counted as zero, and unknown pickup areas are excluded.

The rolling day-ahead forecast in `taxi/dayahead.py` is separate from this module and was scored on full data. See `experiments/allocation/README.md`.
