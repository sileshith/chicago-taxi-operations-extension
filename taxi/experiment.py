"""Allocation experiment runner: validate, freeze, then score the test period once.

    python -m taxi.experiment validate --output outputs/NEW_DIR
    python -m taxi.experiment freeze   --validation outputs/NEW_DIR
    python -m taxi.experiment test     --output outputs/OTHER_DIR

`test` refuses to run unless the config, code and selected forecast match the lock.
"""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from taxi import dayahead as fc, dispatch_sim as sim, paired, switchback
from taxi.checkpoint import digest, write_new

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'experiments/allocation'
CONFIG = HOME / 'config.json'
LOCK = HOME / 'frozen_protocol.json'
CODE = ('dayahead.py', 'dispatch_sim.py', 'paired.py', 'switchback.py', 'experiment.py')
POLICIES = ('control', 'treatment', 'no_reposition', 'perfect_foresight')

def fingerprint(config_path=CONFIG):
    return {'config': digest(config_path), **{n: digest(ROOT / 'taxi' / n) for n in CODE}}

def inputs(cfg):
    base = ROOT / cfg['aggregate_dir']
    manifest = json.loads((base / 'provenance.json').read_text())
    hourly = base / 'hourly.parquet'
    if digest(hourly) != manifest['output_sha256']['hourly.parquet']:
        raise ValueError('hourly aggregate does not match its provenance checksum')
    paths = {}
    for item in manifest['inputs']:
        paths[item['month']] = [str(ROOT / 'data/snapshots' / p.split('/data/snapshots/', 1)[1]) for p in item['clean_paths']]
    return hourly, paths

def months(paths, start, end):
    return [p for m in sorted(paths) if start[:7] <= m < end[:7] for p in paths[m]]

def low_volume_areas(profile):
    """Areas outside the top 10 by 2024 volume: the coverage guardrail group."""
    volume = profile.sum(axis=(0, 1))
    low = np.ones(fc.AREAS, dtype=int)
    low[np.argsort(-volume, kind='stable')[:10]] = 0
    return low

_shared = {}

def _init(shared):
    _shared.update(shared)

def _one(job):
    """One replication: identical requests for every policy at every fleet size."""
    rep, fleets, extra_schedules = job
    s, cfg = _shared, _shared['cfg']
    req = sim.draw_requests(s['trips'], s['od'], cfg, cfg['base_seed'] + rep)
    out = {}
    for fleet in fleets:
        names = POLICIES if fleet == cfg['primary_fleet'] else ('control', 'treatment')
        for name in names:
            out[name, fleet] = sim.simulate(req, s['weights'][name], s['minutes'], fleet, s['day0'],
                                            s['low'], cfg, reposition=name != 'no_reposition')
        if fleet == cfg['primary_fleet'] and 'treatment_long_lag' in s['weights']:
            out['treatment_long_lag', fleet] = sim.simulate(req, s['weights']['treatment_long_lag'], s['minutes'],
                                                            fleet, s['day0'], s['low'], cfg)
    for seed in extra_schedules:
        arm = switchback.assign(len(s['weights']['control']) // 14, seed)
        w = s['weights']['control'][:len(arm)].copy()
        w[arm == 1] = s['weights']['treatment'][:len(arm)][arm == 1]
        end = (s['day0'] + len(arm)) * 1440
        cut = req[0] < end
        out['switchback', seed] = sim.simulate(tuple(x[cut] for x in req), w, s['minutes'], cfg['primary_fleet'],
                                               s['day0'], s['low'], cfg)
    return out

def analyze(results, cfg, reps):
    a, primary_fleet = cfg['analysis'], cfg['simulation']['primary_fleet']
    M = {m: i for i, m in enumerate(sim.METRICS)}
    kw = {'alpha': a['alpha'], 'draws': a['bootstrap_draws'], 'seed': cfg['simulation']['base_seed']}
    def stack(name, fleet):
        return np.stack([r[name, fleet] for r in results])
    def fulfil(t, c, fleet):
        return paired.compare(stack(c, fleet), stack(t, fleet), M['served'], M['requests'], **kw)
    primary = fulfil('treatment', 'control', primary_fleet)
    low = paired.compare(stack('control', primary_fleet), stack('treatment', primary_fleet), M['low_served'], M['low_requests'], **kw)
    empty = paired.compare(stack('control', primary_fleet), stack('treatment', primary_fleet), M['empty_minutes'], M['served'], scale=1.0, **kw)
    limit = a['guardrail_empty_minutes_margin_pct'] / 100 * empty['control']
    guardrails = {
        'low_volume_fulfilment_pp': {**low, 'margin': -a['guardrail_low_volume_margin_pp'], 'pass': low['ci'][0] > -a['guardrail_low_volume_margin_pp']},
        'empty_minutes_per_served_trip': {**empty, 'margin': limit, 'pass': empty['ci'][1] < limit}}
    secondary = {str(f): fulfil('treatment', 'control', f) for f in cfg['simulation']['secondary_fleets']}
    for item, p in zip(secondary.values(), paired.holm([s['p'] for s in secondary.values()])):
        item['holm_p'] = p
    out = {'primary': primary, 'guardrails': guardrails, 'secondary_fleets': secondary,
           'reference': {'no_reposition_vs_control': fulfil('no_reposition', 'control', primary_fleet),
                         'perfect_foresight_vs_control': fulfil('perfect_foresight', 'control', primary_fleet)},
           'decision': paired.decide(primary, guardrails, a['minimum_meaningful_effect_pp'])}
    if ('treatment_long_lag', primary_fleet) in results[0]:
        out['long_lag_sensitivity'] = fulfil('treatment_long_lag', 'control', primary_fleet)
    return out

def field_design(results, cfg, schedules, predicted_totals):
    """Pilot sizing from simulated daily noise. One replication = one fleet's realized days."""
    fleet, a = cfg['simulation']['primary_fleet'], cfg['analysis']
    def rate(x):
        return 100 * x[:, 1] / x[:, 0]
    daily = np.stack([rate(r['control', fleet]) for r in results])
    n = daily.shape[1] // 14 * 14
    pairs = daily[:, :n].reshape(len(results), -1, 2, 7)
    diffs = (pairs[:, :, 0] - pairs[:, :, 1]).reshape(len(results), -1)
    x = np.log(predicted_totals[:n]).reshape(-1, 2, 7)
    xdiff = (x[:, 0] - x[:, 1]).ravel()
    sds = {'unadjusted': float(np.mean(diffs.std(axis=1, ddof=1))),
           'adjusted_for_predicted_volume': float(np.mean([switchback.adjusted_sd(d, xdiff) for d in diffs]))}
    table = []
    for effect in (0.5, 1.0, 1.5, 2.0, 3.0):
        row = {'effect_pp': effect}
        for name, sd in sds.items():
            k = switchback.pairs_needed(sd, effect, a['alpha'], cfg['field_design']['power'])
            row[name] = {'pairs': k, 'days': 14 * int(np.ceil(k / 7))}
        table.append(row)
    out = {'sd_same_weekday_pair_difference_pp': sds, 'sample_size': table,
           'aa_rejection_rate': switchback.aa_rejection_rate(daily[0], cfg['field_design']['aa_runs'], cfg['simulation']['base_seed']),
           'aa_runs': cfg['field_design']['aa_runs']}
    gap = []
    for r, seeds in zip(results, schedules):
        for s in seeds:
            y = rate(r['switchback', s])
            arm = switchback.assign(len(y) // 14, s)
            separate = np.where(arm == 1, rate(r['treatment', fleet])[:len(y)], rate(r['control', fleet])[:len(y)])
            gap.append(switchback.estimate(y, arm)['estimate'] - switchback.estimate(separate, arm)['estimate'])
    out['carryover_check'] = {'runs': len(gap), 'mean_bias_pp': float(np.mean(gap)),
                              'se_pp': float(np.std(gap, ddof=1) / np.sqrt(len(gap)))}
    return out

def run(split, output, config_path=CONFIG, reps=None, workers=8):
    cfg = json.loads(Path(config_path).read_text())
    if split not in ('validation', 'test'):
        raise ValueError('split must be validation or test')
    lock = None
    if split == 'test':
        if not LOCK.is_file():
            raise PermissionError('freeze the protocol before scoring the test period')
        lock = json.loads(LOCK.read_text())
        if lock['fingerprint'] != fingerprint(config_path):
            raise PermissionError('config or code changed after the protocol was frozen')
        if reps is not None:
            raise PermissionError('test replications come from the frozen config')
    reps = reps or cfg['simulation']['replications']
    out = Path(output)
    if out.exists():
        raise FileExistsError(out)
    hourly, paths = inputs(cfg)
    start, end = cfg['splits'][split]
    counts = fc.load_counts(hourly, end)
    train_days = fc.day_index(cfg['splits']['train'][1])
    days = range(fc.day_index(start), fc.day_index(end))
    profile = fc.slot_profile(counts, train_days)
    actual = counts[list(days)]
    f = cfg['forecast']
    cands = fc.candidates(counts, profile, days, f, f['lag_days'])
    scores = {k: fc.score(actual, v) for k, v in cands.items()}
    chosen = lock['selected_forecast'] if lock else min(scores, key=lambda k: scores[k]['wape'])
    ctrl = fc.control(profile, days)
    long_lag = fc.candidates(counts, profile, days, f, f['sensitivity_lag_days'])[chosen]
    week = fc.same_slot_mean(counts, days, 1, 0)
    benchmark = {'control_2024_profile': fc.score(actual, ctrl), 'last_week_same_hour': fc.score(actual, week),
                 'treatment_forecast': scores[chosen], 'treatment_forecast_long_lag': fc.score(actual, long_lag)}
    if split == 'validation':
        benchmark['candidates'] = scores
    daily_err = np.abs(actual - cands[chosen]).sum(axis=(1, 2)), np.abs(actual - ctrl).sum(axis=(1, 2)), actual.sum(axis=(1, 2))
    blocks = paired.week_blocks(len(actual))
    benchmark['wape_difference_pp'] = paired.paired_t(100 * (paired.block_rates(daily_err[0], daily_err[2], blocks)
                                                             - paired.block_rates(daily_err[1], daily_err[2], blocks)))
    centroids, od, od_minutes = sim.calibrate(months(paths, *cfg['splits']['train']))
    shared = {'cfg': cfg['simulation'], 'trips': sim.load_trips(months(paths, start, end), start, end), 'od': od,
              'minutes': sim.travel_minutes(centroids, od_minutes, cfg['simulation']), 'day0': fc.day_index(start), 'low': low_volume_areas(profile),
              'weights': {'control': ctrl, 'treatment': cands[chosen], 'no_reposition': ctrl, 'perfect_foresight': actual,
                          'treatment_long_lag': long_lag}}
    if len(shared['trips']['minute']) != int(actual.sum()):
        raise ValueError('trip records do not reconcile with the hourly aggregate')
    fleets = [cfg['simulation']['primary_fleet'], *cfg['simulation']['secondary_fleets']]
    schedules = [[2 * r + 1, 2 * r + 2] if split == 'validation' else [] for r in range(reps)]
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(shared,)) as pool:
        results = list(pool.map(_one, [(r, fleets, schedules[r]) for r in range(reps)]))
    report = {'simulated': True, 'split': split, 'period': [start, end], 'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'version': cfg['version'], 'selected_forecast': chosen, 'replications': reps, 'config': cfg,
              'fingerprint': fingerprint(config_path), 'hourly_sha256': digest(hourly),
              'forecast_benchmark': benchmark, **analyze(results, cfg, reps)}
    if split == 'validation':
        report['field_design'] = field_design(results, cfg, schedules, cands[chosen].sum(axis=(1, 2)))
        group = np.where(np.isin(np.arange(77) + 1, [8, 32, 28, 33]), 0, np.where(np.isin(np.arange(77) + 1, [76, 56]), 1, 2))
        same = sum(od[np.ix_(group == g, group == g)].sum() for g in range(3)) / od.sum()
        report['field_design']['cross_zone_trip_share_2024'] = float(1 - same)
    out.mkdir(parents=True)
    np.savez_compressed(out / 'policies.npz', control=ctrl, treatment=cands[chosen])
    np.savez_compressed(out / 'daily.npz', **{f'{k[0]}_{k[1]}': np.stack([r[k] for r in results]) for k in results[0] if k[0] != 'switchback'})
    write_new(out / 'report.json', json.dumps(report, indent=2).encode())
    return report

def freeze(validation_dir, config_path=CONFIG, lock_path=LOCK):
    raw = (Path(validation_dir) / 'report.json').read_bytes()
    report = json.loads(raw)
    if report['split'] != 'validation' or report['fingerprint'] != fingerprint(config_path):
        raise ValueError('freeze needs a validation report from the current config and code')
    lock = {'frozen_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'selected_forecast': report['selected_forecast'],
            'validation_report_sha256': hashlib.sha256(raw).hexdigest(), 'fingerprint': report['fingerprint']}
    write_new(lock_path, json.dumps(lock, indent=2).encode())
    return lock

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='cmd', required=True)
    for name in ('validate', 'test'):
        q = s.add_parser(name)
        q.add_argument('--output', required=True)
        q.add_argument('--workers', type=int, default=8)
        if name == 'validate':
            q.add_argument('--replications', type=int)
    s.add_parser('freeze').add_argument('--validation', required=True)
    a = p.parse_args()
    if a.cmd == 'freeze':
        print(json.dumps(freeze(a.validation), indent=2))
    else:
        r = run('validation' if a.cmd == 'validate' else 'test', a.output, reps=getattr(a, 'replications', None), workers=a.workers)
        print(json.dumps({k: r[k] for k in ('split', 'selected_forecast', 'forecast_benchmark', 'primary', 'guardrails', 'decision')}, indent=2))

if __name__ == '__main__':
    main()
