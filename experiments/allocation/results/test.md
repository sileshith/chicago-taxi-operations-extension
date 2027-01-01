# Allocation simulation report: test period

**SIMULATED.** 2025-04-01 to 2025-07-01 (end exclusive). Version `allocation-v1`, 20 paired replications, created 2026-12-26T14:21:12+00:00. No taxi was dispatched and no causal effect was measured.

**Decision: HOLD: simulated gain is smaller than the minimum meaningful effect.**

## Results

### Forecasting benchmark (historical data, not simulated)

| Forecast | MAE | RMSE | WAPE | Share error |
|---|---:|---:|---:|---:|
| Control: 2024 area x weekday x hour mean | 2.98 | 11.39 | 27.4% | 10.7% |
| Same hour last week | 3.43 | 12.83 | 31.6% | 13.3% |
| Treatment: `blend_4w_0.5` | 2.63 | 9.65 | 24.2% | 10.1% |
| Treatment with a 35-day data lag | 2.80 | 10.62 | 25.8% | 10.4% |

Weekly WAPE difference, treatment minus control: -3.06 [-4.98, -1.14] percentage points (negative is better). Share error is the percent of pickups placed in the wrong area after matching each hour's total. Allocation uses only shares.

### Simulated policy comparison

Differences are treatment minus control: mean of weekly paired differences with a 95% t interval.

| Outcome | Control | Treatment | Difference [95% CI] | Weeks |
|---|---:|---:|---:|---:|
| **Primary: requests served, fleet 100 (%)** | 71.55 | 71.47 | -0.07 [-0.13, -0.01] pp | 13 |
| Requests served, fleet 70 (%), Holm p = 0.000866 | 57.90 | 57.95 | +0.05 [+0.03, +0.08] pp | 13 |
| Requests served, fleet 140 (%), Holm p = 0.000416 | 81.73 | 81.49 | -0.24 [-0.34, -0.14] pp | 13 |
| Guardrail: served outside the 10 busiest areas (%) | 54.85 | 55.05 | +0.20 [-0.13, +0.54] pp (pass, margin -1.0) | 13 |
| Guardrail: empty repositioning minutes per served trip | 4.42 | 4.38 | -0.03 [-0.09, +0.03] (pass, margin +0.22) | 13 |
| Sensitivity: forecast with 35-day data lag (%) | 71.55 | 71.54 | -0.01 [-0.05, +0.03] pp | 13 |
| Reference: no repositioning (%) | 71.55 | 46.62 | -24.78 [-27.05, -22.51] pp | 13 |
| Reference: hourly demand known in advance (%) | 71.55 | 71.76 | +0.22 [+0.13, +0.31] pp | 13 |

Primary bootstrap interval over weeks: [-0.13, -0.02] pp. Monte Carlo standard error across seeds: 0.008 pp. The minimum meaningful effect was set at 1.0 pp.

## Assumptions (not results)

- One hypothetical fleet receives a random 20% of reported trips with a known pickup area. 100 vehicles is an assumed size, not a real roster.
- Requests are reported completed trips. Unmet demand, cancellations and waiting riders are not in the data.
- Both policies see the same requests in each replication. Idle vehicles are reassigned hourly, up to 60 minutes away.
- A request is lost if no idle vehicle is within 12 minutes. Real riders may wait or rebook.
- Empty travel time equals the median 2024 paid-trip time between two areas. No shifts, breaks, driver choice, fuel, traffic shocks, competitors or demand response.
- The hourly demand reference uses this same repositioning rule. It is not the best possible dispatch policy.
- The treatment forecast assumes a fleet sees its own trips after 1 full day. City records are mutable and may arrive later.

## How uncertainty was handled

- Replications are averaged first. The week is the unit for the interval, because hours and days are correlated.
- The interval describes week-to-week variation inside the simulator. It does not cover error in the assumptions above.

## Test-period disclosure

- A sampled version of April-June 2025 was examined during the DAT 490 capstone.
- The full-data notebook had already scored the 2024 profile and the last-week lag on this period before this experiment.
- The new forecast and simulation settings were chosen on validation data and frozen before this run. This is a careful benchmark, not a pristine holdout.
