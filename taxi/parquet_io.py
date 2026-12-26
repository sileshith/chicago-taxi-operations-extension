"""Page-level DuckDB conversion. The caller supplies a new, private attempt directory."""
from pathlib import Path
import duckdb

FIELDS = {
    'trip_id': 'VARCHAR', 'trip_start_timestamp': 'TIMESTAMP',
    'trip_end_timestamp': 'TIMESTAMP', 'pickup_community_area': 'INTEGER',
    'dropoff_community_area': 'INTEGER', 'trip_seconds': 'INTEGER',
    'trip_miles': 'DOUBLE', 'fare': 'DECIMAL(18,2)', 'tips': 'DECIMAL(18,2)',
    'tolls': 'DECIMAL(18,2)', 'extras': 'DECIMAL(18,2)', 'trip_total': 'DECIMAL(18,2)',
    'payment_type': 'VARCHAR', 'company': 'VARCHAR',
    'pickup_centroid_latitude': 'DOUBLE', 'pickup_centroid_longitude': 'DOUBLE',
    'dropoff_centroid_latitude': 'DOUBLE', 'dropoff_centroid_longitude': 'DOUBLE',
}

def literal(path):
    return "'" + str(path).replace("'", "''") + "'"

def convert(source, raw, clean):
    """Keep all source fields in raw; project typed analysis fields in clean.
    Non-castable values and community codes outside 1..77 become NULL.
    No rows are discarded. The caller hashes and commits all outputs.
    """
    source, raw, clean = map(Path, (source, raw, clean))
    if raw.exists() or clean.exists():
        raise FileExistsError('refusing to replace Parquet output')
    con = duckdb.connect(':memory:')
    try:
        con.execute(f"COPY (SELECT * FROM read_json_auto({literal(source)}, format='array')) TO {literal(raw)} (FORMAT PARQUET)")
        relation = f"read_parquet({literal(raw)})"
        columns = {row[0] for row in con.execute(f'DESCRIBE SELECT * FROM {relation}').fetchall()}
        if not {'trip_id', 'trip_start_timestamp'} <= columns:
            raise ValueError('page is missing required keys')
        expressions = []
        for name, dtype in FIELDS.items():
            value = f'TRY_CAST("{name}" AS {dtype})' if name in columns else f'CAST(NULL AS {dtype})'
            if name in ('pickup_community_area', 'dropoff_community_area'):
                value = f'CASE WHEN {value} BETWEEN 1 AND 77 THEN {value} ELSE NULL END'
            expressions.append(f'{value} AS "{name}"')
        projection = ', '.join(expressions)
        con.execute(f"COPY (SELECT {projection} FROM {relation}) TO {literal(clean)} (FORMAT PARQUET)")
        n_raw = con.execute(f'SELECT count(*) FROM {relation}').fetchone()[0]
        n_clean, missing_area = con.execute(f'SELECT count(*), count(*) FILTER (WHERE pickup_community_area IS NULL) FROM read_parquet({literal(clean)})').fetchone()
        if n_raw != n_clean:
            raise ValueError('raw and cleaned row counts differ')
        return {'rows': n_raw, 'missing_pickup_area': missing_area}
    finally:
        con.close()
