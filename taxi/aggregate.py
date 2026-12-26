"""DuckDB descriptive tables from explicitly selected complete snapshots."""
import argparse
import json
from pathlib import Path
import duckdb
from taxi.checkpoint import write_new
from taxi.parquet_io import literal
from taxi.snapshot import verified_snapshot

def aggregate(roots, output):
    snapshots = [verified_snapshot(root) for root in roots]
    months = [s['month'] for s in snapshots]
    if not snapshots or len(set(months)) != len(months):
        raise ValueError('Select exactly one complete snapshot per month')
    paths = [p for s in snapshots for p in s['clean_paths']]
    if not paths:
        raise ValueError('No nonempty pages to aggregate')
    relation = 'read_parquet([' + ','.join(literal(p) for p in paths) + '], union_by_name=true)'
    out = Path(output)
    out.mkdir(parents=True, exist_ok=False)
    con = duckdb.connect(':memory:')
    try:
        actual = con.execute(f'SELECT count(*) FROM {relation}').fetchone()[0]
        if actual != sum(s['rows'] for s in snapshots):
            raise ValueError('Parquet row count disagrees with manifests')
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
        provenance = {'snapshots': snapshots, 'rows': actual,
                      'note': 'Reported trips only; null pickup areas retained. No spatial normalization.'}
        write_new(out / 'provenance.json', json.dumps(provenance, indent=2, sort_keys=True).encode())
        return provenance
    finally:
        con.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, help='New output directory; never replaced')
    parser.add_argument('snapshots', nargs='+', help='Completed month/run roots')
    args = parser.parse_args()
    result = aggregate(args.snapshots, args.output)
    print(json.dumps({'rows': result['rows'], 'months': [s['month'] for s in result['snapshots']]}))

if __name__ == '__main__':
    main()
