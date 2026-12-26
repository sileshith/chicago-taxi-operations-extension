"""Immutable monthly snapshots from the Chicago Taxi Trips API."""
import argparse
import fcntl
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from taxi.checkpoint import commit_page, scan_pages, write_new
from taxi.parquet_io import convert
from taxi.partition import Partition
from taxi.socrata import ENDPOINT, fetch

def count_source(partition):
    params = partition.params(1)
    params.pop('$order')
    params.pop('$limit')
    params['$select'] = 'count(*) as n'
    _, rows = fetch(params)
    return int(rows[0]['n'])

def validate_rows(partition, rows, cursor):
    previous = tuple(cursor) if cursor else None
    for row in rows:
        key = (row.get('trip_start_timestamp'), row.get('trip_id'))
        partition.params(1, key)  # validates keys and month bounds
        if previous is not None and key <= previous:
            raise ValueError('source keys are missing, duplicate or out of order')
        previous = key
    return list(previous) if previous else None

def completed(root):
    results = []
    for folder in root.glob('finish-*'):
        markers = list(folder.glob('COMPLETED-*'))
        if not markers:
            continue
        if len(markers) != 1:
            raise ValueError('multiple finish markers')
        payload = (folder / 'manifest.json').read_bytes()
        if markers[0].name != 'COMPLETED-' + hashlib.sha256(payload).hexdigest():
            raise ValueError('finish manifest checksum mismatch')
        results.append(json.loads(payload))
    if len(results) > 1:
        raise ValueError('multiple completed snapshots in one run')
    return results[0] if results else None

def download(month, run_id, base='data/snapshots', page_size=5000, max_pages=None):
    partition = Partition.parse(month)
    partition.params(page_size)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', run_id):
        raise ValueError('invalid run ID')
    if max_pages is not None and max_pages < 1:
        raise ValueError('max_pages must be positive')
    root = Path(base) / month / run_id
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root / '.lock', os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, 'r+b') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return run_locked(root, partition, month, page_size, max_pages)

def run_locked(root, partition, month, page_size, max_pages):
    expected = {'month': month, 'page_size': page_size, 'endpoint': ENDPOINT, 'converter_version': 1}
    config_path = root / 'config.json'
    if config_path.exists():
        config = json.loads(config_path.read_bytes())
        if any(config.get(k) != v for k, v in expected.items()):
            raise ValueError('run configuration differs; choose a new run ID')
    else:
        if list(root.glob('page-*')) or list(root.glob('finish-*')):
            raise ValueError('run has artifacts but no config')
        config = {**expected, 'source_count_start': count_source(partition), 'started_at': datetime.now(timezone.utc).isoformat()}
        write_new(config_path, json.dumps(config, sort_keys=True).encode())
    pages = scan_pages(root)
    for _, record in pages:
        if record.get('month') != month or record.get('page_size') != page_size or record['rows'] > page_size:
            raise ValueError('page configuration mismatch')
        partition.params(page_size, tuple(record['after']))
    cursor = pages[-1][1]['after'] if pages else None
    total = sum(record['rows'] for _, record in pages)
    start_count = int(config['source_count_start'])
    done = completed(root)
    if done:
        checks = {'status': 'complete', 'month': month, 'page_size': page_size, 'rows': total,
                  'cursor': cursor, 'source_count_start': start_count, 'source_count_end': start_count}
        if any(done.get(k) != v for k, v in checks.items()):
            raise ValueError('finish manifest does not match committed pages')
        logging.info('%s already complete: %s rows', month, total)
        return done
    written = 0
    while max_pages is None or written < max_pages:
        body, rows = fetch(partition.params(page_size, tuple(cursor) if cursor else None))
        if len(rows) > page_size:
            raise ValueError('source returned more than the requested page size')
        if not rows:
            end_count = count_source(partition)
            if total != start_count or end_count != start_count:
                raise ValueError('source count changed or fetched total differs; start a new snapshot')
            finish = {'status': 'complete', 'month': month, 'split': partition.split, 'page_size': page_size,
                      'rows': total, 'cursor': cursor, 'source_count_start': start_count,
                      'source_count_end': end_count, 'completed_at': datetime.now(timezone.utc).isoformat()}
            folder = root / ('finish-' + uuid4().hex)
            folder.mkdir()
            payload = json.dumps(finish, sort_keys=True, separators=(',', ':')).encode()
            write_new(folder / 'manifest.json', payload)
            write_new(folder / ('COMPLETED-' + hashlib.sha256(payload).hexdigest()), b'')
            logging.info('%s complete: %s rows', month, total)
            return finish
        after = validate_rows(partition, rows, cursor)
        number = len(pages) + written
        folder = root / (f'page-{number:06d}-' + uuid4().hex)
        folder.mkdir()
        write_new(folder / 'source.json', body)
        metrics = convert(folder / 'source.json', folder / 'raw.parquet', folder / 'clean.parquet')
        if metrics['rows'] != len(rows):
            raise ValueError('JSON and Parquet row counts differ')
        record = {'page': number, 'month': month, 'split': partition.split, 'page_size': page_size,
                  'before': cursor, 'after': after, 'rows': len(rows), 'metrics': metrics,
                  'retrieved_at': datetime.now(timezone.utc).isoformat()}
        commit_page(folder, record)
        cursor = after
        total += len(rows)
        written += 1
        logging.info('%s page %s: %s rows; total %s', month, number, len(rows), total)
    return {'status': 'partial', 'month': month, 'rows': total, 'cursor': cursor}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('month', help='YYYY-MM, from 2024-01')
    parser.add_argument('run_id', help='Stable ID for retries; use a new ID for a fresh snapshot')
    parser.add_argument('--base', default='data/snapshots')
    parser.add_argument('--page-size', type=int, default=5000)
    parser.add_argument('--max-pages', type=int, help='Stop after this many new pages, leaving a resumable run')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    logging.warning('Source is mutable; matching counts do not prove snapshot isolation')
    result = download(args.month, args.run_id, args.base, args.page_size, args.max_pages)
    print(json.dumps(result, sort_keys=True))

if __name__ == '__main__':
    main()
