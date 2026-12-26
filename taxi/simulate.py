"""Idealized allocation comparison. Outputs are explicitly simulated."""
import argparse
import hashlib
import json
from pathlib import Path
import duckdb
from taxi.checkpoint import write_new
from taxi.parquet_io import literal

def allocate(con, fleet):
    if not isinstance(fleet, int) or not 1 <= fleet <= 1000000:
        raise ValueError('fleet must be an integer from 1 to 1000000')
    con.execute(f"""
      CREATE TEMP TABLE allocation AS
      WITH weights AS (
        SELECT pickup_hour, area, actual, split, 'historical' AS policy, history_mean AS weight FROM predictions
        UNION ALL
        SELECT pickup_hour, area, actual, split, 'forecast' AS policy, recent_mean AS weight FROM predictions
      ), totals AS (
        SELECT *, sum(weight) OVER (PARTITION BY pickup_hour, policy) AS total,
               count(*) OVER (PARTITION BY pickup_hour, policy) AS n FROM weights
      ), quotas AS (
        SELECT *, CASE WHEN total > 0 THEN {fleet} * weight / total ELSE {fleet}::DOUBLE / n END AS quota
        FROM totals
      ), floors AS (
        SELECT *, floor(quota)::BIGINT AS base FROM quotas
      ), ranked AS (
        SELECT *, {fleet} - sum(base) OVER (PARTITION BY pickup_hour, policy) AS remaining,
               row_number() OVER (PARTITION BY pickup_hour, policy
                   ORDER BY quota - base DESC, area ASC) AS rank FROM floors
      ), assigned AS (
        SELECT *, base + CASE WHEN rank <= remaining THEN 1 ELSE 0 END AS taxis FROM ranked
      )
      SELECT pickup_hour, area, split, policy, actual, taxis,
             least(actual, taxis) AS simulated_served,
             greatest(actual - taxis, 0) AS simulated_unserved,
             greatest(taxis - actual, 0) AS simulated_unused
      FROM assigned
    """)
    bad = con.execute(f"""SELECT count(*) FROM
        (SELECT pickup_hour, policy, sum(taxis) n FROM allocation GROUP BY 1,2 HAVING n != {fleet})""").fetchone()[0]
    if bad:
        raise ValueError('allocation did not conserve fleet')
    con.execute("""CREATE TEMP TABLE summary AS
        SELECT split, policy, count(DISTINCT pickup_hour) AS hours,
               sum(simulated_served) AS simulated_served,
               sum(simulated_unserved) AS simulated_unserved,
               sum(simulated_unused) AS simulated_unused
        FROM allocation GROUP BY 1,2 ORDER BY 1,2""")

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def run(forecast_dir, output, fleet):
    if not isinstance(fleet, int) or not 1 <= fleet <= 1000000:
        raise ValueError('invalid fleet')
    src = Path(forecast_dir)
    predictions_path = src / 'predictions.parquet'
    meta_path = src / 'provenance.json'
    meta = json.loads(meta_path.read_text())
    if meta.get('train') != '[2024-01-01, 2025-01-01)':
        raise ValueError('unrecognized forecast provenance')
    before = digest(predictions_path)
    con = duckdb.connect(':memory:')
    try:
        con.execute(f'CREATE TEMP TABLE predictions AS SELECT * FROM read_parquet({literal(predictions_path)})')
        invalid = con.execute("""SELECT count(*) FROM predictions WHERE pickup_hour IS NULL OR
            pickup_hour != date_trunc('hour', pickup_hour) OR
            pickup_hour < TIMESTAMP '2025-01-01' OR pickup_hour >= TIMESTAMP '2025-07-01' OR
            area IS NULL OR area NOT BETWEEN 1 AND 77 OR actual IS NULL OR actual < 0 OR
            history_mean IS NULL OR recent_mean IS NULL OR history_mean < 0 OR recent_mean < 0 OR
            NOT isfinite(history_mean) OR NOT isfinite(recent_mean) OR
            split IS NULL OR split != CASE WHEN pickup_hour < TIMESTAMP '2025-04-01' THEN 'validation' ELSE 'test' END""").fetchone()[0]
        groups, bad = con.execute("""SELECT count(*), count(*) FILTER (WHERE n != 77 OR areas != 77 OR splits != 1)
            FROM (SELECT pickup_hour, count(*) n, count(DISTINCT area) areas, count(DISTINCT split) splits
                  FROM predictions GROUP BY pickup_hour)""").fetchone()
        if invalid or bad or groups != 181 * 24:
            raise ValueError('invalid or incomplete forecast grid')
        if before != digest(predictions_path):
            raise ValueError('forecast input changed during read')
        out = Path(output)
        out.mkdir(parents=True, exist_ok=False)
        allocate(con, fleet)
        for name in ('allocation', 'summary'):
            con.execute(f"COPY (SELECT * FROM {name}) TO {literal(out / (name + '.parquet'))} (FORMAT PARQUET)")
        provenance = {'simulated': True, 'fleet': fleet, 'forecast_path': str(src.resolve()),
            'predictions_sha256': before, 'forecast_provenance_sha256': digest(meta_path),
            'assumptions': 'One taxi can serve at most one reported pickup per hour in its assigned area. Instant placement, no travel, shifts, carryover, within-hour reallocation, costs or behavioral response. Fixed fleet each hour. Actuals score only; weights come from frozen profiles. Equal weights when all forecasts are zero. Unknown areas excluded. Historical source availability is assumed, not reconstructed.'}
        write_new(out / 'provenance.json', json.dumps(provenance, indent=2, sort_keys=True).encode())
        return con.execute('SELECT * FROM summary').fetchall()
    finally:
        con.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('forecast_dir')
    parser.add_argument('--output', required=True, help='New output directory')
    parser.add_argument('--fleet', type=int, required=True, help='Simulated taxis per hour')
    args = parser.parse_args()
    print(run(args.forecast_dir, args.output, args.fleet))

if __name__ == '__main__':
    main()
