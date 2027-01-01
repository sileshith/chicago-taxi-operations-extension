# Allocation simulation report: validation period

**SIMULATED.** 2025-01-01 to 2025-04-01 (end exclusive). Version `allocation-v1`, 20 paired replications, created 2026-12-26T14:20:25+00:00. No taxi was dispatched and no causal effect was measured.

**Decision: HOLD: simulated gain is smaller than the minimum meaningful effect.**

## Results

### Forecasting benchmark (historical data, not simulated)

| Forecast | MAE | RMSE | WAPE | Share error |
|---|---:|---:|---:|---:|
| Control: 2024 area x weekday x hour mean | 2.72 | 9.84 | 32.4% | 11.7% |
| Same hour last week | 2.70 | 9.78 | 32.3% | 14.0% |
| Treatment: `blend_4w_0.5` | 2.30 | 8.70 | 27.4% | 11.1% |
| Treatment with a 35-day data lag | 3.08 | 12.23 | 36.8% | 12.2% |

Weekly WAPE difference, treatment minus control: -6.14 [-9.77, -2.51] percentage points (negative is better). Share error is the percent of pickups placed in the wrong area after matching each hour's total. Allocation uses only shares.

### Simulated policy comparison

Differences are treatment minus control: mean of weekly paired differences with a 95% t interval.

| Outcome | Control | Treatment | Difference [95% CI] | Weeks |
|---|---:|---:|---:|---:|
| **Primary: requests served, fleet 100 (%)** | 77.27 | 77.24 | -0.03 [-0.29, +0.22] pp | 12 |
| Requests served, fleet 70 (%), Holm p = 0.921 | 65.95 | 65.96 | +0.01 [-0.13, +0.14] pp | 12 |
| Requests served, fleet 140 (%), Holm p = 0.902 | 85.13 | 85.03 | -0.11 [-0.42, +0.20] pp | 12 |
| Guardrail: served outside the 10 busiest areas (%) | 60.57 | 62.79 | +2.34 [+1.80, +2.88] pp (pass, margin -1.0) | 12 |
| Guardrail: empty repositioning minutes per served trip | 5.68 | 5.63 | -0.06 [-0.13, +0.01] (pass, margin +0.28) | 12 |
| Sensitivity: forecast with 35-day data lag (%) | 77.27 | 77.12 | -0.18 [-0.35, -0.00] pp | 12 |
| Reference: no repositioning (%) | 77.27 | 51.81 | -25.00 [-26.46, -23.53] pp | 12 |
| Reference: hourly demand known in advance (%) | 77.27 | 77.86 | +0.66 [+0.30, +1.03] pp | 12 |

Primary bootstrap interval over weeks: [-0.28, +0.15] pp. Monte Carlo standard error across seeds: 0.006 pp. The minimum meaningful effect was set at 1.0 pp.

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
