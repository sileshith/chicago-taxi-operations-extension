# Allocation experiment

Does forecast-based vehicle positioning beat 2024 historical patterns? Three separate deliverables:

| Deliverable | Type of evidence | Result |
|---|---|---|
| Forecasting benchmark | Historical, observed pickups | Test WAPE 24.2% vs 27.4% for control |
| [Policy simulation](results/test.md) | **Simulated**, assumed fleet of 100 | -0.07 pp requests served, 95% CI [-0.13, -0.01]. Hold. |
| [Field experiment design](DESIGN.md) | Proposal | Not run |

**The forecast was more accurate, but the simulated fleet did not serve more requests.** Allocation depends on each area's share of demand, not total volume, and the 2024 profile already had shares nearly right: 10.7% of pickups misplaced versus 10.1% for the forecast. Most of the accuracy gain came from predicting volume.

With a fleet of 140 the forecast policy was slightly worse (-0.24 pp), and with 70 slightly better (+0.05 pp). All are far below the 1.0 pp minimum meaningful effect. On validation, service outside the 10 busiest areas rose 2.3 pp. On test it rose only 0.2 pp and the interval includes zero, so that is not a finding.

## Run it

```bash
.venv/bin/python -m pip install -r requirements-experiment.txt
.venv/bin/python -m taxi.experiment validate --output outputs/NEW_VALIDATION
.venv/bin/python -m taxi.experiment test --output outputs/NEW_TEST
.venv/bin/python -m taxi.experiment_report outputs/NEW_TEST
.venv/bin/python -m taxi.app --experiment outputs/NEW_TEST
```

A full run takes under a minute with 8 workers and needs the local data snapshots, which Git ignores. Rerunning validation gave an identical primary result.

`test` runs only if the config and code match [frozen_protocol.json](frozen_protocol.json). To change the method, start a new version with its own config and lock. Do not edit this one.

The Airflow DAG `taxi_allocation_experiment` checks inputs, runs the validation simulation and writes the report. It is manual and paused, and has no step that scores the test period, launches a pilot or promotes a policy.

## Development record

- All choices used training (2024) and validation (January-March 2025) data. The forecast was picked by validation WAPE from nine candidates.
- The first simulator draft used one constant speed for all travel. It was replaced by median 2024 trip times between areas after validation showed an unrealistic airport-to-downtown time. The primary conclusion was the same in both versions.
- The 1.0 pp threshold and guardrail margins were set before any result.
- The test period was scored once, after the freeze. It is not a pristine holdout: a sample was examined in the DAT 490 capstone, and the notebook had already scored two baselines on the full period.

## Methods carried over from coursework

| Method | Where it was first practised | Use here |
|---|---|---|
| Hypothesis tests, p-values, confidence intervals | DAT 401 homework | Paired weekly differences with t intervals |
| Type I and II error, critical values | DAT 401 homework | Sample size, A/A false-positive check |
| Resampling and multiple-comparison control | DAT 490 research question 2 | Week-level bootstrap; Holm adjustment for fleet sizes |
| Train, validation and test discipline | DAT 490 capstone | Selection on validation, frozen test |

New in this extension, not from coursework: the event simulator, common random numbers, switchback assignment, power for paired days, and the protocol freeze.
