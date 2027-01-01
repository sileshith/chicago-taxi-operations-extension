"""Event simulation of one hypothetical fleet under different repositioning weights.

SIMULATED. Requests are a seeded thinning of reported completed trips, so they
are a proxy for demand already served by someone, not unmet demand. Every policy
in a replication sees the identical request list (common random numbers).
"""
from heapq import heappop, heappush
import duckdb
import numpy as np
from taxi.dayahead import AREAS, day_index

METRICS = ('requests', 'served', 'low_requests', 'low_served', 'empty_minutes', 'pickup_minutes')

def travel_minutes(centroids, od_minutes, cfg):
    """Median 2024 trip time by origin-destination pair.

    Pairs with too few trips use a straight-line fit of time on distance, estimated
    from the observed pairs. Paid-trip times stand in for empty repositioning times.
    """
    lat, lon = np.radians(centroids[:, 0]), np.radians(centroids[:, 1])
    dlat, dlon = lat[:, None] - lat, lon[:, None] - lon
    h = np.sin(dlat / 2) ** 2 + np.cos(lat)[:, None] * np.cos(lat) * np.sin(dlon / 2) ** 2
    miles = 2 * 3958.8 * np.arcsin(np.sqrt(h))
    seen = np.isfinite(od_minutes) & ~np.eye(len(miles), dtype=bool)
    slope, intercept = np.polyfit(miles[seen], od_minutes[seen], 1)
    minutes = np.where(seen, od_minutes, intercept + slope * miles)
    minutes = np.maximum(minutes, cfg['within_area_minutes'])
    np.fill_diagonal(minutes, cfg['within_area_minutes'])
    return minutes

def calibrate(train_paths, min_trips=30):
    """Area centroids, origin-destination counts and median times from 2024 trips only."""
    con = duckdb.connect()
    try:
        con.execute("SET threads=6")
        con.read_parquet(train_paths, union_by_name=True).create_view('t')
        if con.execute("SELECT count(*) FROM t WHERE trip_start_timestamp >= TIMESTAMP '2025-01-01'").fetchone()[0]:
            raise ValueError('calibration input contains non-training trips')
        c = con.execute("""SELECT pickup_community_area - 1, avg(pickup_centroid_latitude),
            avg(pickup_centroid_longitude) FROM t WHERE pickup_community_area BETWEEN 1 AND 77
            AND pickup_centroid_latitude IS NOT NULL GROUP BY 1""").fetchall()
        od_rows = con.execute("""SELECT pickup_community_area - 1, dropoff_community_area - 1, count(*),
            count(*) FILTER (WHERE trip_seconds BETWEEN 60 AND 7200),
            median(trip_seconds) FILTER (WHERE trip_seconds BETWEEN 60 AND 7200) / 60 FROM t
            WHERE pickup_community_area BETWEEN 1 AND 77 AND dropoff_community_area BETWEEN 1 AND 77
            GROUP BY 1, 2""").fetchall()
    finally:
        con.close()
    if len(c) != AREAS:
        raise ValueError('missing area centroid')
    centroids = np.zeros((AREAS, 2))
    for a, la, lo in c:
        centroids[a] = la, lo
    od, od_minutes = np.zeros((AREAS, AREAS)), np.full((AREAS, AREAS), np.nan)
    for i, j, n, timed, med in od_rows:
        od[i, j] = n
        if timed >= min_trips:
            od_minutes[i, j] = med
    return centroids, od, od_minutes

def load_trips(paths, start, end):
    con = duckdb.connect()
    try:
        con.execute("SET threads=6")
        r = con.read_parquet(paths, union_by_name=True)
        t = con.execute("""SELECT date_diff('minute', TIMESTAMP '2024-01-01', trip_start_timestamp) AS minute,
                pickup_community_area - 1 AS origin, coalesce(dropoff_community_area, 0) - 1 AS dest,
                coalesce(trip_seconds, 0) AS seconds
            FROM r WHERE pickup_community_area BETWEEN 1 AND 77
              AND trip_start_timestamp >= ?::TIMESTAMP AND trip_start_timestamp < ?::TIMESTAMP
            ORDER BY trip_start_timestamp, trip_id""", [start, end]).fetchnumpy()
    finally:
        con.close()
    return {k: np.asarray(v).astype(np.int64) for k, v in t.items()}

def draw_requests(trips, od, cfg, seed):
    """Seeded sample of trips: jitter inside the 15-minute rounding, impute missing drop-offs."""
    rng = np.random.default_rng(seed)
    keep = rng.random(len(trips['minute'])) < cfg['fleet_share_of_trips']
    minute = trips['minute'][keep] + rng.integers(0, 15, keep.sum())
    origin, dest = trips['origin'][keep], trips['dest'][keep].copy()
    seconds = trips['seconds'][keep].copy()
    seconds[seconds <= 0] = cfg['default_trip_seconds']
    ride = np.maximum(1, np.ceil(np.minimum(seconds, cfg['max_trip_seconds']) / 60)).astype(np.int64)
    unknown = (dest < 0) | (dest >= AREAS)
    cum = np.cumsum(od + 1e-9, axis=1)
    cum /= cum[:, -1:]
    u = rng.random(len(dest))
    for i in np.flatnonzero(unknown):
        dest[i] = min(AREAS - 1, np.searchsorted(cum[origin[i]], u[i]))
    order = np.argsort(minute, kind='stable')
    return minute[order], origin[order], dest[order], ride[order]

def largest_remainder(weights, n):
    """Integer allocation of n vehicles, ties by area number; equal weights if all are zero."""
    w = np.asarray(weights, float)
    if n < 0 or (w < 0).any() or not np.isfinite(w).all():
        raise ValueError('invalid allocation input')
    w = w if w.sum() > 0 else np.ones_like(w)
    q = n * w / w.sum()
    base = np.floor(q + 1e-9).astype(int)
    short = n - base.sum()
    if short > 0:
        base[np.argsort(-(q - base), kind='stable')[:short]] += 1
    return base

def simulate(requests, weights, minutes, fleet, start_day, low_volume, cfg, reposition=True):
    """Return [day, metric]. `weights` is [day, hour, area]; index 0 is start_day."""
    n_days = len(weights)
    idle = largest_remainder(weights[0, 0], fleet).tolist()
    busy = []
    out = np.zeros((n_days, len(METRICS)))
    near = [[(j, minutes[i, j]) for j in np.argsort(minutes[i], kind='stable')
             if minutes[i, j] <= cfg['max_pickup_minutes']] for i in range(AREAS)]
    limit = cfg['max_reposition_minutes']
    minute, origin, dest, ride = (x.tolist() for x in requests)
    t0 = start_day * 1440
    k, total = 0, len(minute)
    low = low_volume.tolist()
    for hour in range(n_days * 24):
        now, day = t0 + hour * 60, hour // 24
        while busy and busy[0][0] <= now:
            idle[heappop(busy)[1]] += 1
        if reposition:
            have = np.array(idle)
            gap = largest_remainder(weights[day, hour % 24], int(have.sum())) - have
            src, dst = np.flatnonzero(gap < 0), np.flatnonzero(gap > 0)
            if len(src):
                cost = minutes[np.ix_(src, dst)]
                for f in np.argsort(cost, axis=None, kind='stable'):
                    i, j = divmod(int(f), len(dst))
                    if cost[i, j] > limit:
                        break
                    move = int(min(-gap[src[i]], gap[dst[j]]))
                    if move > 0:
                        a, b = int(src[i]), int(dst[j])
                        gap[a] += move
                        gap[b] -= move
                        idle[a] -= move
                        for _ in range(move):
                            heappush(busy, (now + cost[i, j], b))
                        out[day, 4] += move * cost[i, j]
        row = out[day]
        stop = now + 60
        while k < total and minute[k] < stop:
            m, o = minute[k], origin[k]
            while busy and busy[0][0] <= m:
                idle[heappop(busy)[1]] += 1
            row[0] += 1
            row[2] += low[o]
            for j, cost_min in near[o]:
                if idle[j]:
                    idle[j] -= 1
                    heappush(busy, (m + cost_min + ride[k], dest[k]))
                    row[1] += 1
                    row[3] += low[o]
                    row[5] += cost_min
                    break
            k += 1
    if sum(idle) + len(busy) != fleet:
        raise ValueError('simulation did not conserve the fleet')
    return out
