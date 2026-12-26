"""Frozen pre-2025 area-hour baselines; retrospective availability assumption."""
import argparse
import json
from pathlib import Path
import duckdb
from taxi.checkpoint import write_new
from taxi.parquet_io import literal
from taxi.snapshot import verified_snapshot

REQUIRED = {f'2024-{m:02d}' for m in range(1, 13)} | {f'2025-{m:02d}' for m in range(1, 7)}

def make_predictions(con):
    """Use observed(pickup_hour, area, actual); model sees only 2024."""
    con.execute("""
        CREATE TEMP TABLE grid AS
        SELECT t.pickup_hour, a.area, coalesce(o.actual, 0)::BIGINT AS actual
        FROM generate_series(TIMESTAMP '2024-01-01', TIMESTAMP '2025-06-30 23:00:00',
                             INTERVAL 1 HOUR) AS t(pickup_hour)
        CROSS JOIN range(1, 78) AS a(area)
        LEFT JOIN observed o ON o.pickup_hour=t.pickup_hour AND o.area=a.area
    """)
    con.execute("""
        CREATE TEMP TABLE season AS
        SELECT area, dayofweek(pickup_hour) AS dow, hour(pickup_hour) AS hr,
               avg(actual) AS history_mean,
               avg(actual) FILTER (WHERE pickup_hour >= TIMESTAMP '2024-11-06') AS recent_mean
        FROM grid WHERE pickup_hour < TIMESTAMP '2025-01-01'
        GROUP BY 1,2,3
    """)
    con.execute("""CREATE TEMP TABLE area_means AS
        SELECT area, avg(actual) AS area_mean FROM grid
        WHERE pickup_hour < TIMESTAMP '2025-01-01' GROUP BY area""")
    con.execute("""
        CREATE TEMP TABLE predictions AS
        SELECT g.pickup_hour, g.area, g.actual,
               CASE WHEN g.pickup_hour < TIMESTAMP '2025-04-01'
                    THEN 'validation' ELSE 'test' END AS split,
               a.area_mean, s.history_mean, s.recent_mean
        FROM grid g JOIN season s ON g.area=s.area
             AND dayofweek(g.pickup_hour)=s.dow AND hour(g.pickup_hour)=s.hr
             JOIN area_means a ON g.area=a.area
        WHERE g.pickup_hour >= TIMESTAMP '2025-01-01'
    """)
    con.execute("""
        CREATE TEMP TABLE metrics AS
        SELECT split, model, count(*) AS area_hours,
               avg(abs(actual-estimate)) AS mae,
               sqrt(avg(power(actual-estimate, 2))) AS rmse
        FROM predictions CROSS JOIN LATERAL
          (VALUES ('area_mean', area_mean), ('history_mean', history_mean),
                  ('recent_mean', recent_mean)) AS p(model, estimate)
        GROUP BY 1,2 ORDER BY 1,2
    """)

def run(roots, output):
    snapshots = [verified_snapshot(p) for p in roots]
    months = [s['month'] for s in snapshots]
    if len(months) != len(REQUIRED) or set(months) != REQUIRED:
        raise ValueError('One complete snapshot per month Jan 2024 through Jun 2025 is required')
    paths = [p for s in snapshots for p in s['clean_paths']]
    if not paths:
        raise ValueError('No parquet pages')
    relation = 'read_parquet([' + ','.join(literal(p) for p in paths) + '], union_by_name=true)'
    out = Path(output)
    out.mkdir(parents=True, exist_ok=False)
    con = duckdb.connect(':memory:')
    try:
        rows = con.execute(f'SELECT count(*) FROM {relation}').fetchone()[0]
        if rows != sum(s['rows'] for s in snapshots):
            raise ValueError('Parquet count differs from manifests')
        excluded = con.execute(f"""SELECT count(*) FROM {relation}
            WHERE pickup_community_area IS NULL OR pickup_community_area NOT BETWEEN 1 AND 77""").fetchone()[0]
        con.execute(f"""CREATE TEMP TABLE observed AS
            SELECT date_trunc('hour', trip_start_timestamp) AS pickup_hour,
                   pickup_community_area AS area, count(*) AS actual
            FROM {relation} WHERE pickup_community_area BETWEEN 1 AND 77 GROUP BY 1,2""")
        make_predictions(con)
        for name in ('predictions', 'metrics'):
            con.execute(f"COPY (SELECT * FROM {name}) TO {literal(out / (name + '.parquet'))} (FORMAT PARQUET)")
        provenance = {'snapshots': snapshots, 'rows': rows, 'excluded_area_rows': excluded,
            'train': '[2024-01-01, 2025-01-01)', 'validation': '[2025-01-01, 2025-04-01)',
            'test': '[2025-04-01, 2025-07-01)', 'recent_window': '[2024-11-06, 2025-01-01)',
            'caveat': 'Retrospective fixed-cutoff backtest assumes 2024 records were available at cutoff. Source revisions and reporting lag are not reconstructed. Naive local clock hours merge fall DST and include spring gap; missing areas excluded. Zeros mean no reported trips, not verified no demand.'}
        write_new(out / 'provenance.json', json.dumps(provenance, indent=2, sort_keys=True).encode())
        return con.execute('SELECT * FROM metrics').fetchall()
    finally:
        con.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, help='New output directory')
    parser.add_argument('snapshots', nargs='+', help='One completed snapshot per month')
    args = parser.parse_args()
    print(run(args.snapshots, args.output))

if __name__ == '__main__':
    main()
