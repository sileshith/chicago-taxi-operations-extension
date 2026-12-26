"""Read only completed, checksum-verified monthly snapshots."""
import json
from pathlib import Path
from taxi.checkpoint import scan_pages
from taxi.download import completed
from taxi.partition import Partition
from taxi.socrata import ENDPOINT

def verified_snapshot(root):
    root = Path(root)
    config = json.loads((root / 'config.json').read_bytes())
    month = config['month']
    partition = Partition.parse(month)
    size = config['page_size']
    if config.get('endpoint') != ENDPOINT or config.get('converter_version') != 1:
        raise ValueError('Unsupported snapshot configuration')
    partition.params(size)
    pages = scan_pages(root)
    for _, record in pages:
        if (record.get('month') != month or record.get('split') != partition.split
                or record.get('page_size') != size or record['rows'] > size):
            raise ValueError('Page configuration mismatch')
        partition.params(size, tuple(record['after']))
    total = sum(record['rows'] for _, record in pages)
    cursor = pages[-1][1]['after'] if pages else None
    start_count = int(config['source_count_start'])
    done = completed(root)
    checks = {'status': 'complete', 'month': month, 'split': partition.split,
              'page_size': size, 'rows': total, 'cursor': cursor,
              'source_count_start': start_count, 'source_count_end': start_count}
    if done is None or any(done.get(k) != v for k, v in checks.items()):
        raise ValueError('Snapshot is incomplete or completion disagrees with pages')
    return {'month': month, 'split': partition.split, 'rows': total,
            'root': str(root.resolve()), 'started_at': config['started_at'],
            'completed_at': done['completed_at'],
            'clean_paths': [str((folder / 'clean.parquet').resolve()) for folder, _ in pages]}
