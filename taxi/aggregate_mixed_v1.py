"""DuckDB descriptive tables from verified page snapshots and manual imports."""
import json
from pathlib import Path
import duckdb
from taxi.bulk_monthly_export import digest
from taxi.manual_csv_import_v1 import verified_import
from taxi.parquet_io import literal
from taxi.snapshot import verified_snapshot

def aggregate(page_roots, import_roots, output):
    snapshots = [verified_snapshot(p) for p in page_roots] + [verified_import(p) for p in import_roots]
    months = [s['month'] for s in snapshots]
    if not snapshots or len(set(months)) != len(months):
        raise ValueError('select exactly one complete source per month')
    paths = [p for s in snapshots for p in s['clean_paths']]
    if not paths:
        raise ValueError('no clean Parquet inputs')
    relation = 'read_parquet([' + ','.join(literal(p) for p in paths) + '], union_by_name=true)'
    out = Path(output)
    con = duckdb.connect(':memory:')
    try:
        monthly = con.execute(f"""SELECT strftime(trip_start_timestamp, '%Y-%m') AS month, count(*)
            FROM {relation} GROUP BY 1 ORDER BY 1""").fetchall()
        expected = sorted((s['month'], s['rows']) for s in snapshots)
        if monthly != expected:
            raise ValueError(f'monthly counts disagree with source manifests: {monthly} vs {expected}')
        actual = sum(n for _, n in monthly)
        out.mkdir(parents=True, exist_ok=False)
        queries = {
            'quality.parquet': f"""SELECT date_trunc('month', trip_start_timestamp)::DATE AS month,
                count(*) AS trips, count(*) FILTER (WHERE pickup_community_area IS NULL) AS unknown_pickup_area,
                count(*) FILTER (WHERE trip_total IS NULL) AS missing_trip_total FROM {relation} GROUP BY 1 ORDER BY 1""",
            'community.parquet': f"""SELECT date_trunc('month', trip_start_timestamp)::DATE AS month,
                pickup_community_area, count(*) AS pickups, count(trip_total) AS receipt_count,
                sum(trip_total) AS receipt_sum, avg(trip_total) AS mean_trip_total
                FROM {relation} GROUP BY 1,2 ORDER BY 1,2""",
            'hourly.parquet': f"""SELECT date_trunc('hour', trip_start_timestamp) AS pickup_hour,
                pickup_community_area, count(*) AS pickups FROM {relation} GROUP BY 1,2 ORDER BY 1,2""",
            'hour_of_week.parquet': f"""SELECT dayofweek(trip_start_timestamp) AS day_of_week,
                hour(trip_start_timestamp) AS hour_of_day, count(*) AS pickups,
                count(trip_total) AS receipt_count, avg(trip_total) AS mean_trip_total
                FROM {relation} GROUP BY 1,2 ORDER BY 1,2""",
        }
        for name, query in queries.items():
            con.execute(f'COPY ({query}) TO {literal(out / name)} (FORMAT PARQUET)')
        totals = {}
        for name, column in [('quality.parquet', 'trips'), ('community.parquet', 'pickups'), ('hourly.parquet', 'pickups'), ('hour_of_week.parquet', 'pickups')]:
            totals[name] = con.execute(f'SELECT coalesce(sum({column}),0) FROM read_parquet({literal(out / name)})').fetchone()[0]
        if any(n != actual for n in totals.values()):
            raise ValueError(f'aggregate totals do not reconcile: {totals}')
        unknown, missing_total = con.execute(f"""SELECT coalesce(sum(unknown_pickup_area),0),
            coalesce(sum(missing_trip_total),0) FROM read_parquet({literal(out / 'quality.parquet')})""").fetchone()
        result = {'format': 'mixed-descriptive-v1', 'rows': actual, 'monthly_counts': monthly,
                  'inputs': snapshots, 'totals': totals, 'unknown_pickup_area': unknown,
                  'missing_trip_total': missing_total,
                  'output_sha256': {name: digest(out / name) for name in queries},
                  'note': 'Reported trips only; unknown pickup areas retained. No spatial normalization. Source counts do not prove snapshot isolation.'}
        with (out / 'provenance.json').open('x') as f:
            json.dump(result, f, indent=2)
        return result
    finally:
        con.close()

def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', required=True)
    p.add_argument('--pages', nargs='*', default=[])
    p.add_argument('--imports', nargs='*', default=[])
    a = p.parse_args()
    result = aggregate(a.pages, a.imports, a.output)
    print(json.dumps({'rows': result['rows'], 'monthly_counts': result['monthly_counts'], 'output': str(Path(a.output).resolve())}))

if __name__ == '__main__':
    main()
