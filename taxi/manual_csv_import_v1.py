"""Verified manual CSV-to-Parquet import. Outputs are new and never replaced."""
import json
from pathlib import Path
import duckdb
from taxi.bulk_monthly_export import bounds, check_csv, digest
from taxi.parquet_io import FIELDS, literal
from taxi.partition import Partition

def import_one(month, source, output, evidence=None, reference=None, count_files=None):
    source, output = Path(source), Path(output)
    start, end = bounds(month)
    split = Partition.parse(month).split
    if evidence is not None:
        evidence = Path(evidence)
        record = json.loads(evidence.read_text())
        if record['month'] != month:
            raise ValueError('evidence month mismatch')
        before, after = int(record['source_count_start']), int(record['source_count_end'])
        expected_hash = record['sha256']
        evidence_paths = [str(evidence.resolve())]
    else:
        if month != '2024-05' or reference is None or count_files is None or len(count_files) != 2:
            raise ValueError('May requires reference and both source counts')
        reference = Path(reference)
        before, after = (int(json.loads(Path(p).read_text())[0]['n']) for p in count_files)
        expected_hash = digest(reference)
        record = None
        evidence_paths = [str(reference.resolve())] + [str(Path(p).resolve()) for p in count_files]
    sha = digest(source)
    if sha != expected_hash:
        raise ValueError('CSV checksum mismatch')
    values = check_csv(source, start, end)
    n, ids, missing, first, last, bad = values
    if not (n > 0 and n == ids == before == after and missing == 0 and bad == 0):
        raise ValueError(f'count, ID or date mismatch: {values}, {before}, {after}')
    if record is not None:
        if record.get('start', start) != start or record.get('end_exclusive', end) != end:
            raise ValueError('evidence bounds mismatch')
        if 'checks' in record and list(values) != record['checks']:
            raise ValueError('CSV checks differ from evidence')
        keys = ('rows', 'distinct_ids', 'missing_ids', 'first', 'last', 'bad_dates')
        if 'checks' not in record and any(record[k] != v for k, v in zip(keys, values)):
            raise ValueError('CSV checks differ from evidence')
    output.mkdir(parents=True, exist_ok=False)
    raw, clean = output / 'raw.parquet', output / 'clean.parquet'
    con = duckdb.connect(':memory:')
    try:
        con.execute(f"COPY (SELECT * FROM read_csv({literal(source)}, all_varchar=true)) TO {literal(raw)} (FORMAT PARQUET)")
        relation = f"read_parquet({literal(raw)})"
        columns = {r[0] for r in con.execute(f'DESCRIBE SELECT * FROM {relation}').fetchall()}
        if not {'trip_id', 'trip_start_timestamp'} <= columns:
            raise ValueError('required columns missing')
        expressions = []
        for name, dtype in FIELDS.items():
            value = f'TRY_CAST("{name}" AS {dtype})' if name in columns else f'CAST(NULL AS {dtype})'
            if name in ('pickup_community_area', 'dropoff_community_area'):
                value = f'CASE WHEN {value} BETWEEN 1 AND 77 THEN {value} ELSE NULL END'
            expressions.append(f'{value} AS "{name}"')
        projection = ', '.join(expressions)
        con.execute(f"COPY (SELECT {projection} FROM {relation}) TO {literal(clean)} (FORMAT PARQUET)")
        raw_n = con.execute(f'SELECT count(*) FROM {relation}').fetchone()[0]
        clean_n, missing_area, missing_total, missing_time = con.execute(f"""SELECT count(*),
            count(*) FILTER (WHERE pickup_community_area IS NULL),
            count(*) FILTER (WHERE trip_total IS NULL),
            count(*) FILTER (WHERE trip_start_timestamp IS NULL)
            FROM read_parquet({literal(clean)})""").fetchone()
        if raw_n != n or clean_n != n or missing_time != 0:
            raise ValueError('Parquet reconciliation failed')
    finally:
        con.close()
    if digest(source) != sha:
        raise ValueError('CSV changed during import')
    result = {'format': 'manual-csv-import-v1', 'month': month, 'split': split,
              'start': start, 'end_exclusive': end, 'rows': n,
              'source': str(source.resolve()), 'source_sha256': sha,
              'source_count_start': before, 'source_count_end': after,
              'csv_checks': list(values), 'evidence_paths': evidence_paths,
              'raw_sha256': digest(raw), 'clean_sha256': digest(clean),
              'missing_pickup_area': missing_area, 'missing_trip_total': missing_total,
              'note': 'CSV retained; raw Parquet is all strings, clean is typed. Counts do not prove snapshot isolation.'}
    with (output / 'provenance.json').open('x') as f:
        json.dump(result, f, indent=2)
    return result

def verified_import(root):
    root = Path(root)
    r = json.loads((root / 'provenance.json').read_text())
    start, end = bounds(r['month'])
    if r['format'] != 'manual-csv-import-v1' or r['split'] != Partition.parse(r['month']).split:
        raise ValueError('unsupported import')
    if r['start'] != start or r['end_exclusive'] != end:
        raise ValueError('import bounds mismatch')
    raw, clean = root / 'raw.parquet', root / 'clean.parquet'
    if digest(raw) != r['raw_sha256'] or digest(clean) != r['clean_sha256']:
        raise ValueError('Parquet checksum mismatch')
    if digest(Path(r['source'])) != r['source_sha256']:
        raise ValueError('source CSV checksum mismatch')
    con = duckdb.connect(':memory:')
    try:
        raw_n = con.execute(f'SELECT count(*) FROM read_parquet({literal(raw)})').fetchone()[0]
        clean_n, ids, missing, bad = con.execute(f"""SELECT count(*), count(DISTINCT trip_id),
            count(*) FILTER (WHERE trip_id IS NULL OR trip_id = ''),
            count(*) FILTER (WHERE trip_start_timestamp IS NULL OR trip_start_timestamp < ?::TIMESTAMP OR trip_start_timestamp >= ?::TIMESTAMP)
            FROM read_parquet({literal(clean)})""", [start, end]).fetchone()
    finally:
        con.close()
    if not (raw_n == clean_n == ids == r['rows'] == r['source_count_start'] == r['source_count_end'] and missing == 0 and bad == 0):
        raise ValueError('import reconciliation failed')
    return {'month': r['month'], 'split': r['split'], 'rows': r['rows'],
            'root': str(root.resolve()), 'clean_paths': [str(clean.resolve())]}

def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('month')
    p.add_argument('source')
    p.add_argument('output')
    p.add_argument('--evidence')
    p.add_argument('--reference')
    p.add_argument('--count-files', nargs=2)
    a = p.parse_args()
    result = import_one(a.month, a.source, a.output, a.evidence, a.reference, a.count_files)
    print(json.dumps({'month': result['month'], 'rows': result['rows'], 'output': str(Path(a.output).resolve())}))

if __name__ == '__main__':
    main()
