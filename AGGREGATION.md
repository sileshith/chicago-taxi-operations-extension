# Descriptive aggregation (independent extension)
`taxi.aggregate` reads only explicitly selected, completed monthly snapshots after checking the commit markers, checksums, chain, configuration and completion counts. It rejects duplicate months and creates a new output directory rather than replacing one. For example, after a month has actually completed:
```sh
.venv/bin/python -m taxi.aggregate --output outputs/january-example data/snapshots/2024-01/YOUR_RUN_ID
```
Pass additional month/run roots as positional arguments. Use a fresh output directory for every run. Incomplete output directories after failures are retained; inspect them rather than silently replacing them. Input source JSON and Parquet remain unchanged.
Outputs are `quality.parquet`, `community.parquet`, `hourly.parquet`, `hour_of_week.parquet` and `provenance.json`. They contain observed reported pickup counts, null-area and missing-total counts, and descriptive trip-total summaries. The hourly table is sparse and retains unknown pickup area; absent rows are not automatically proof of zero demand. Timestamps are Chicago local wall times rounded by the city, without a UTC offset. DST ambiguity and publication latency require care in any operational use.
Community counts are not area-normalized pickup density. `trip_total` is a reported trip total, not validated net revenue; invalid or negative amounts are not filtered in these tables. They are not a replication of the team's figures or Moran's I. The initial test used two synthetic records only.

## Full-period result
The 2026-12-26 snapshot covers 18 months (January 2024 through June 2025) and 9,793,810 reported trips, with 275,650 unknown pickup areas and 24,083 missing trip totals. The community, hourly and hour-of-week tables each reconcile to that trip count. The checks and saved outputs are in `notebooks/chicago-taxi-operations-full-data.ipynb`.
