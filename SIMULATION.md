# Simulated allocation comparison (independent extension)

This is a deliberately simplified, retrospective simulation, not a deployment or estimate of realized impact. It compares proportional allocation using the frozen 2024 hour-of-week profile with the last-56-day hour-of-week profile from `taxi.forecast`.

For each hour, both policies allocate the same user-selected fleet across 77 areas using largest remainders, with ties by area number. If all weights are zero, weights are equal. One assigned taxi can serve at most one reported pickup during that hour. Simulated served is min(reported pickups, assigned taxis); simulated unserved and unused are the respective remainders. Actual counts are used only to score allocations, not to choose them. These are proxies, not observed service outcomes or causal effects.

The model assumes instant placement and ignores travel time, shifts, carryover, within-hour reallocation, congestion, costs, and demand response. Reported trips are not necessarily all demand; missing-area trips are excluded. The forecast's source-availability and DST caveats in FORECAST.md also apply. A policy with a higher simulated score is not proof it would perform better in practice.

After a completed forecast output exists, run from the repository root with an illustrative fleet size and unique output directory:
```sh
.venv/bin/python -m taxi.simulate outputs/YOUR_FORECAST_RUN --fleet 100 --output outputs/UNIQUE_SIMULATION_RUN
```
The value 100 is an example, not a measured fleet. Outputs are allocation.parquet, summary.parquet and provenance.json, all explicitly simulated. The command validates the grid, conserves the fleet, hashes the forecast input and refuses an existing output directory. Incomplete output after a failure is retained and must not be silently replaced.

Synthetic tests checked allocation arithmetic, zero-weight ties, accounting and output refusal on a full synthetic grid. No real-data allocation comparison has been executed.

## Newer simulation
`experiments/allocation/` holds a later comparison that was run on real trip records. It adds travel time, vehicle carryover and paired inference. The module described above remains unrun on real data.
