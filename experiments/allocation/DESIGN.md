# Proposed field experiment: forecast-based vehicle allocation

**Status: proposal only.** No pilot has been run, scheduled or authorized. Sizing below comes from simulated data and must be redone with real fleet data.

**Current recommendation: do not run this pilot with the current forecast.** The simulated gain is about zero (see [results](results/test.md)), and even knowing each hour's demand in advance gained only 0.2 to 0.7 points under the same hourly repositioning rule. This design is kept for a stronger treatment, such as more frequent or request-level dispatch.

## Question and hypotheses

Does positioning idle vehicles by a day-ahead pickup forecast serve a larger share of ride requests than positioning them by 2024 historical patterns?

- H0: the difference in fulfilment rate is zero. H1: it is not zero (two-sided, alpha 0.05).

## Policies

| | Control | Treatment |
|---|---|---|
| Hourly target | 2024 mean pickups by area, weekday and hour | Frozen forecast `blend_4w_0.5`: half trailing 4-week same-slot mean, half 2024 profile scaled by each area's last 28 days |
| Data used | 2024 only | Data through two days before the operating day |
| Everything else | Same fleet, shifts, repositioning rule, radius and driver instructions | Same |

## Randomization: day-level switchback over the whole service region

The whole participating fleet follows one policy for a full operating day. Within each 14-day block, each weekday appears twice, and a fair coin decides which of the two gets treatment. Code: `taxi/switchback.py`.

**Why not geographic clusters?** One fleet serves every area, so moving a vehicle into a treated area removes it from a control area. In 2024, 44% of trips with known endpoints crossed between three broad zones (downtown, airports, everything else). That spillover would bias a geographic comparison, and there would be only a few usable clusters.

**Why not hours, trips or drivers?** Vehicle positions carry over from hour to hour. Trips and drivers share the same supply, so they are not independent units.

**Cost of this choice.** Days are few, so the test is slow. It also assumes one day's policy does not change the next day's demand or driver behaviour.

## Outcomes

- **Primary:** fulfilment rate = requests served / valid requests, per operating day. This needs a dispatch request log. Public trip data cannot supply it.
- **Guardrails:** fulfilment outside the 10 busiest areas (margin -1.0 pp); empty repositioning minutes per served trip (margin +5%); rider wait, cancellations, driver earnings per hour and safety incidents (margins to be set with the operator).
- **Minimum meaningful effect:** 1.0 pp. This is a planning value set before results were seen. The operator should replace it using its own cost of empty driving.

## Sample size and duration

Unit: the same-weekday pair. Paired t test, two-sided alpha 0.05, 80% power. The simulated SD of a pair difference is 4.2 pp. Adjusting for forecast daily volume did not reduce it.

| True effect | Pairs | Duration in full 14-day blocks |
|---:|---:|---:|
| 0.5 pp | 604 | 1,218 days |
| 1.0 pp | 142 | 294 days |
| 1.5 pp | 64 | 140 days |
| 2.0 pp | 37 | 84 days |
| 3.0 pp | 18 | 42 days |

Detecting the 1.0 pp minimum takes about 10 months. That is a real obstacle, not a detail. Ways to shorten it: run in several cities or independent fleets, or test a treatment expected to gain at least 2 pp.

## Analysis and decision

1. Check assignment, data completeness and policy compliance before opening outcomes.
2. Estimate the mean paired difference with a 95% t interval. Confirm with a randomization test over the coin flips.
3. Analyze by assigned policy, even on days with poor compliance.
4. Decide:
   - **Expand** if the lower bound is at least 1.0 pp and every guardrail passes.
   - **Stop** if the upper bound is below 1.0 pp or a guardrail fails.
   - **Inconclusive** otherwise. Report it as such and do not extend the test after seeing results.

**Stopping rule:** fixed duration, with no early stop for success. A named operator may stop at any time for safety, service failure or driver harm.

## Risks

| Risk | Handling | What the simulation showed |
|---|---|---|
| Carryover between days | Switch in the early-morning low; exclude the first hour in a sensitivity check | Bias +0.014 pp over 40 simulated schedules switching at midnight |
| False positives from day-to-day correlation | Weekday pairing; A/A period before launch | 4.9% false positives in 2,000 simulated A/A schedules, nominal 5% |
| Spillover to other operators | Record market conditions; cannot be removed by design | Not modelled |
| Holidays, events, weather | Balanced in expectation; list affected pairs in advance | Partly present in trip data |
| Drivers ignoring guidance | Log compliance | Not modelled |

## Required before a real pilot

- [ ] An operator partner, a named decision owner and written authorization
- [ ] Request log with served, cancelled and unmet requests, and wait times
- [ ] Vehicle GPS, on-duty and availability status, and shift records
- [ ] Empty miles, fuel cost, fares and driver pay
- [ ] Driver communication, consent and pay protection; labor and city rule review
- [ ] Privacy review for location data
- [ ] A shadow run confirming the forecast is ready before each operating day
- [ ] An A/A period to measure real variance, then a new sample-size calculation
- [ ] A rollback plan and monitoring for the guardrails
- [ ] A treatment that shows a worthwhile gain in simulation first
