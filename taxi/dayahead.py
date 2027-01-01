"""Leakage-safe area-hour pickup forecasts for the allocation experiment.

Control weights: the frozen 2024 area x weekday x hour mean.
Treatment weights: a rolling forecast. For day d it may use only hours before
midnight of d minus `lag_days` whole days (lag_days=1: data through d-2).
"""
from datetime import date, timedelta
import duckdb
import numpy as np

ORIGIN = date(2024, 1, 1)
AREAS = 77

def day_index(iso):
    return (date.fromisoformat(iso) - ORIGIN).days

def load_counts(hourly_path, end):
    """Dense [day, hour, area] counts from 2024-01-01 up to, not including, `end`.

    Later rows are filtered in SQL, so a validation run never reads test outcomes.
    A zero means no reported trip, not verified absence of demand.
    """
    days = day_index(end)
    counts = np.zeros((days, 24, AREAS))
    con = duckdb.connect()
    try:
        rows = con.execute("""SELECT date_diff('day', DATE '2024-01-01', pickup_hour::DATE) d,
                hour(pickup_hour) h, pickup_community_area - 1 a, sum(pickups) n
            FROM read_parquet(?) WHERE pickup_community_area BETWEEN 1 AND 77
                AND pickup_hour >= TIMESTAMP '2024-01-01' AND pickup_hour < ?::TIMESTAMP
            GROUP BY 1, 2, 3""", [str(hourly_path), end]).fetchnumpy()
    finally:
        con.close()
    counts[rows['d'].astype(int), rows['h'].astype(int), rows['a'].astype(int)] = rows['n'].astype(float)
    return counts

def weekday(day):
    return (ORIGIN + timedelta(days=int(day))).weekday()

def slot_profile(counts, train_days):
    """Mean by weekday, hour and area over the training days only."""
    dow = np.array([weekday(d) for d in range(train_days)])
    return np.stack([counts[:train_days][dow == k].mean(axis=0) for k in range(7)])

def control(profile, days):
    return np.stack([profile[weekday(d)] for d in days])

def same_slot_mean(counts, days, weeks, lag_days):
    out = []
    for d in days:
        latest = d - 1 - lag_days
        first = d - 7
        while first > latest:
            first -= 7
        out.append(counts[[first - 7 * k for k in range(weeks)]].mean(axis=0))
    return np.stack(out)

def level_adjusted(counts, profile, days, window, lag_days):
    """2024 profile scaled by each area's recent actual / expected ratio (shrunk toward 1)."""
    out = []
    for d in days:
        idx = np.arange(d - lag_days - window, d - lag_days)
        actual = counts[idx].sum(axis=(0, 1))
        expected = control(profile, idx).sum(axis=(0, 1))
        out.append(profile[weekday(d)] * (actual + 20) / (expected + 20))
    return np.stack(out)

def candidates(counts, profile, days, cfg, lag_days):
    level = level_adjusted(counts, profile, days, cfg['level_window_days'], lag_days)
    out = {'level_adjusted': level}
    for w in cfg['same_slot_weeks']:
        recent = same_slot_mean(counts, days, w, lag_days)
        out[f'recent_{w}w'] = recent
        for b in cfg['blend_weights']:
            out[f'blend_{w}w_{b:g}'] = b * recent + (1 - b) * level
    return out

def score(actual, predicted):
    err = actual - predicted
    return {'mae': float(np.abs(err).mean()), 'rmse': float(np.sqrt((err ** 2).mean())),
            'wape': float(np.abs(err).sum() / actual.sum()), 'share_error': share_error(actual, predicted)}

def share_error(actual, predicted):
    """Percent of pickups in the wrong area once each hour's total is matched.

    Allocation depends only on area shares, so this ignores errors in overall volume.
    """
    total = actual.sum(axis=2, keepdims=True)
    scaled = predicted / np.maximum(predicted.sum(axis=2, keepdims=True), 1e-12) * total
    return float(np.abs(actual - scaled).sum() / 2 / actual.sum())
