"""Render a report.json as Markdown. Results and assumptions stay in separate sections."""
import argparse
import json
from pathlib import Path
from taxi.checkpoint import write_new

def ci(x, d=2):
    return f"{x['estimate']:+.{d}f} [{x['ci'][0]:+.{d}f}, {x['ci'][1]:+.{d}f}]"

def render(r):
    b, s, a = r['forecast_benchmark'], r['config']['simulation'], r['config']['analysis']
    p, g, ref = r['primary'], r['guardrails'], r['reference']
    fleet = s['primary_fleet']
    out = [f"# Allocation simulation report: {r['split']} period", '',
        f"**SIMULATED.** {r['period'][0]} to {r['period'][1]} (end exclusive). Version `{r['version']}`, {r['replications']} paired replications, created {r['created_utc']}. No taxi was dispatched and no causal effect was measured.", '',
        f"**Decision: {r['decision']}.**", '', '## Results', '', '### Forecasting benchmark (historical data, not simulated)', '',
        '| Forecast | MAE | RMSE | WAPE | Share error |', '|---|---:|---:|---:|---:|']
    for k, label in (('control_2024_profile', 'Control: 2024 area x weekday x hour mean'), ('last_week_same_hour', 'Same hour last week'),
                     ('treatment_forecast', f"Treatment: `{r['selected_forecast']}`"), ('treatment_forecast_long_lag', 'Treatment with a 35-day data lag')):
        out.append(f"| {label} | {b[k]['mae']:.2f} | {b[k]['rmse']:.2f} | {b[k]['wape']:.1%} | {b[k]['share_error']:.1%} |")
    out += ['', f"Weekly WAPE difference, treatment minus control: {ci(b['wape_difference_pp'])} percentage points (negative is better). Share error is the percent of pickups placed in the wrong area after matching each hour's total. Allocation uses only shares.", '',
        '### Simulated policy comparison', '', 'Differences are treatment minus control: mean of weekly paired differences with a 95% t interval.', '',
        '| Outcome | Control | Treatment | Difference [95% CI] | Weeks |', '|---|---:|---:|---:|---:|',
        f"| **Primary: requests served, fleet {fleet} (%)** | {p['control']:.2f} | {p['treatment']:.2f} | {ci(p)} pp | {p['n']} |"]
    for f, x in r['secondary_fleets'].items():
        out.append(f"| Requests served, fleet {f} (%), Holm p = {x['holm_p']:.3g} | {x['control']:.2f} | {x['treatment']:.2f} | {ci(x)} pp | {x['n']} |")
    x = g['low_volume_fulfilment_pp']
    out.append(f"| Guardrail: served outside the 10 busiest areas (%) | {x['control']:.2f} | {x['treatment']:.2f} | {ci(x)} pp ({'pass' if x['pass'] else 'FAIL'}, margin {x['margin']:+.1f}) | {x['n']} |")
    x = g['empty_minutes_per_served_trip']
    out.append(f"| Guardrail: empty repositioning minutes per served trip | {x['control']:.2f} | {x['treatment']:.2f} | {ci(x)} ({'pass' if x['pass'] else 'FAIL'}, margin {x['margin']:+.2f}) | {x['n']} |")
    if 'long_lag_sensitivity' in r:
        x = r['long_lag_sensitivity']
        out.append(f"| Sensitivity: forecast with 35-day data lag (%) | {x['control']:.2f} | {x['treatment']:.2f} | {ci(x)} pp | {x['n']} |")
    for k, label in (('no_reposition_vs_control', 'Reference: no repositioning'), ('perfect_foresight_vs_control', 'Reference: hourly demand known in advance')):
        x = ref[k]
        out.append(f"| {label} (%) | {x['control']:.2f} | {x['treatment']:.2f} | {ci(x)} pp | {x['n']} |")
    out += ['', f"Primary bootstrap interval over weeks: [{p['bootstrap_ci'][0]:+.2f}, {p['bootstrap_ci'][1]:+.2f}] pp. Monte Carlo standard error across seeds: {p['monte_carlo_se']:.3f} pp. "
            f"The minimum meaningful effect was set at {a['minimum_meaningful_effect_pp']:.1f} pp.", '',
        '## Assumptions (not results)', '',
        f"- One hypothetical fleet receives a random {s['fleet_share_of_trips']:.0%} of reported trips with a known pickup area. {fleet} vehicles is an assumed size, not a real roster.",
        '- Requests are reported completed trips. Unmet demand, cancellations and waiting riders are not in the data.',
        f"- Both policies see the same requests in each replication. Idle vehicles are reassigned hourly, up to {s['max_reposition_minutes']:.0f} minutes away.",
        f"- A request is lost if no idle vehicle is within {s['max_pickup_minutes']:.0f} minutes. Real riders may wait or rebook.",
        '- Empty travel time equals the median 2024 paid-trip time between two areas. No shifts, breaks, driver choice, fuel, traffic shocks, competitors or demand response.',
        '- The hourly demand reference uses this same repositioning rule. It is not the best possible dispatch policy.',
        f"- The treatment forecast assumes a fleet sees its own trips after {r['config']['forecast']['lag_days']} full day. City records are mutable and may arrive later.", '',
        '## How uncertainty was handled', '',
        '- Replications are averaged first. The week is the unit for the interval, because hours and days are correlated.',
        '- The interval describes week-to-week variation inside the simulator. It does not cover error in the assumptions above.']
    if r['split'] == 'test':
        out += ['', '## Test-period disclosure', '',
            '- A sampled version of April-June 2025 was examined during the DAT 490 capstone.',
            '- The full-data notebook had already scored the 2024 profile and the last-week lag on this period before this experiment.',
            '- The new forecast and simulation settings were chosen on validation data and frozen before this run. This is a careful benchmark, not a pristine holdout.']
    return '\n'.join(out) + '\n'

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_dir', type=Path)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    target = a.output or a.run_dir / 'report.md'
    write_new(target, render(json.loads((a.run_dir / 'report.json').read_text())).encode())
    print(target)

if __name__ == '__main__':
    main()
