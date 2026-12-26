import hashlib
import json
import unittest
from pathlib import Path
from uuid import uuid4
from taxi.checkpoint import PAGE_FILES, commit_page, scan_pages, verify_page, write_new

def new_root():
    root = Path('data/test-checkpoints') / uuid4().hex
    root.mkdir(parents=True)
    return root

def make_page(root, name, page, before, after):
    folder = root / name
    folder.mkdir()
    for filename in PAGE_FILES:
        write_new(folder / filename, filename.encode())
    commit_page(folder, {'page': page, 'before': before, 'after': after, 'rows': 1})
    return folder

class CheckpointTests(unittest.TestCase):
    def test_resume_and_exclusive_creation(self):
        root = new_root()
        (root / 'page-incomplete').mkdir()
        after0 = ['2024-01-01T00:00:00.000', 'a']
        after1 = ['2024-01-01T00:00:00.000', 'b']
        a = make_page(root, 'page-0-a', 0, None, after0)
        make_page(root, 'page-1-a', 1, after0, after1)
        self.assertEqual([x[1]['after'] for x in scan_pages(root)], [after0, after1])
        with self.assertRaises(FileExistsError):
            write_new(a / 'source.json', b'replace')

    def test_gap_duplicate_and_bad_hash(self):
        after = ['2024-01-01T00:00:00.000', 'a']
        gap = new_root()
        make_page(gap, 'page-1', 1, None, after)
        with self.assertRaises(ValueError):
            scan_pages(gap)
        duplicate = new_root()
        make_page(duplicate, 'page-0-a', 0, None, after)
        make_page(duplicate, 'page-0-b', 0, None, after)
        with self.assertRaises(ValueError):
            scan_pages(duplicate)
        folder = new_root() / 'page-bad'
        folder.mkdir()
        for name in PAGE_FILES:
            write_new(folder / name, name.encode())
        payload = json.dumps({'sha256': {name: '0' * 64 for name in PAGE_FILES}}).encode()
        write_new(folder / 'manifest.json', payload)
        write_new(folder / ('COMMITTED-' + hashlib.sha256(payload).hexdigest()), b'')
        with self.assertRaises(ValueError):
            verify_page(folder)

if __name__ == '__main__':
    unittest.main()
