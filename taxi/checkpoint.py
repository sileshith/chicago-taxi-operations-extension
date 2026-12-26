"""Immutable page attempts and checksum-verified resume state."""
import hashlib
import json
import os
from pathlib import Path

PAGE_FILES = ('source.json', 'raw.parquet', 'clean.parquet')

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def write_new(path, content):
    """Exclusive creation; flush before publishing its marker."""
    with Path(path).open('xb') as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())

def commit_page(folder, metadata):
    folder = Path(folder)
    if 'sha256' in metadata:
        raise ValueError('sha256 is reserved')
    hashes = {}
    for name in PAGE_FILES:
        path = folder / name
        with path.open('rb') as f:
            os.fsync(f.fileno())
        hashes[name] = digest(path)
    record = {**metadata, 'sha256': hashes}
    payload = json.dumps(record, sort_keys=True, separators=(',', ':')).encode()
    write_new(folder / 'manifest.json', payload)
    marker = 'COMMITTED-' + hashlib.sha256(payload).hexdigest()
    write_new(folder / marker, b'')
    return record

def verify_page(folder):
    folder = Path(folder)
    markers = list(folder.glob('COMMITTED-*'))
    if not markers:
        return None
    if len(markers) != 1:
        raise ValueError(f'multiple commit markers: {folder}')
    payload = (folder / 'manifest.json').read_bytes()
    if markers[0].name != 'COMMITTED-' + hashlib.sha256(payload).hexdigest():
        raise ValueError(f'manifest checksum mismatch: {folder}')
    record = json.loads(payload)
    hashes = record.get('sha256', {})
    if set(hashes) != set(PAGE_FILES):
        raise ValueError(f'invalid file list: {folder}')
    for name in PAGE_FILES:
        if digest(folder / name) != hashes[name]:
            raise ValueError(f'file checksum mismatch: {folder / name}')
    return record

def scan_pages(root):
    """Return contiguous committed attempts. Incomplete attempts are left intact."""
    pages = {}
    for folder in Path(root).glob('page-*'):
        record = verify_page(folder)
        if record is None:
            continue
        number = record['page']
        if not isinstance(number, int) or number < 0 or number in pages:
            raise ValueError('invalid or duplicate page number')
        pages[number] = (folder, record)
    if sorted(pages) != list(range(len(pages))):
        raise ValueError('committed pages have a gap')
    cursor = None
    for number in range(len(pages)):
        record = pages[number][1]
        if record['before'] != cursor or record['rows'] < 1 or not record['after']:
            raise ValueError('broken cursor chain')
        cursor = record['after']
    return [pages[n] for n in range(len(pages))]
