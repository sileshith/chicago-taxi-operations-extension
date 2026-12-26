import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from taxi.download import download
from taxi.snapshot import verified_snapshot

def response(rows):
    return json.dumps(rows).encode(), rows

class SnapshotTests(unittest.TestCase):
    def test_only_completed_snapshot_is_selectable(self):
        base = Path('data/test-snapshot') / uuid4().hex
        row = {'trip_id': 'a', 'trip_start_timestamp': '2024-01-01T00:00:00.000', 'pickup_community_area': '3'}
        count = response([{'n': '1'}])
        with patch('taxi.download.fetch', side_effect=[count, response([row])]):
            download('2024-01', 'partial', base, 2, 1)
        with self.assertRaises(ValueError):
            verified_snapshot(base / '2024-01' / 'partial')
        with patch('taxi.download.fetch', side_effect=[count, response([row]), response([]), count]):
            download('2024-01', 'full', base, 2)
        result = verified_snapshot(base / '2024-01' / 'full')
        self.assertEqual((result['month'], result['split'], result['rows']), ('2024-01', 'train', 1))
        self.assertEqual(len(result['clean_paths']), 1)
        self.assertTrue(Path(result['clean_paths'][0]).is_file())

if __name__ == '__main__':
    unittest.main()
