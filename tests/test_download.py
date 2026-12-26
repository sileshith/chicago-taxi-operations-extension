import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from taxi.checkpoint import scan_pages
from taxi.download import completed, download

def response(rows):
    return json.dumps(rows).encode(), rows

def row(trip_id):
    return {'trip_id': trip_id, 'trip_start_timestamp': '2024-01-01T00:00:00.000', 'pickup_community_area': '3'}

class DownloadTests(unittest.TestCase):
    def test_resume_complete_and_safe_rerun(self):
        base = Path('data/test-download') / uuid4().hex
        responses = [response([{'n': '3'}]), response([row('a'), row('b')]),
                     response([row('c')]), response([]), response([{'n': '3'}])]
        with patch('taxi.download.fetch', side_effect=responses) as fetch:
            partial = download('2024-01', 'test', base, 2, 1)
            self.assertEqual((partial['status'], partial['rows']), ('partial', 2))
            root = base / '2024-01' / 'test'
            before = [(folder / 'manifest.json').read_bytes() for folder, _ in scan_pages(root)]
            final = download('2024-01', 'test', base, 2)
            again = download('2024-01', 'test', base, 2)
        self.assertEqual(final['status'], 'complete')
        self.assertEqual(final['rows'], 3)
        self.assertEqual(final, again)
        self.assertEqual(fetch.call_count, 5)
        self.assertIn("trip_id > 'b'", fetch.call_args_list[2].args[0]['$where'])
        self.assertEqual(before[0], (scan_pages(root)[0][0] / 'manifest.json').read_bytes())

    def test_count_drift_never_marks_complete(self):
        base = Path('data/test-download') / uuid4().hex
        responses = [response([{'n': '1'}]), response([row('a')]), response([]), response([{'n': '2'}])]
        with patch('taxi.download.fetch', side_effect=responses):
            with self.assertRaises(ValueError):
                download('2024-01', 'drift', base, 2)
        root = base / '2024-01' / 'drift'
        self.assertIsNone(completed(root))
        self.assertEqual(len(scan_pages(root)), 1)

if __name__ == '__main__':
    unittest.main()
