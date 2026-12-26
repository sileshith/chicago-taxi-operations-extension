import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import duckdb
from taxi.aggregate import aggregate
from taxi.download import download

def response(rows):
    return json.dumps(rows).encode(), rows

class AggregateTests(unittest.TestCase):
    def test_verified_tables_and_no_replacement(self):
        base = Path('data/test-aggregate') / uuid4().hex
        rows = [
            {'trip_id': 'a', 'trip_start_timestamp': '2024-01-01T00:00:00.000', 'pickup_community_area': '3', 'trip_total': '10.00'},
            {'trip_id': 'b', 'trip_start_timestamp': '2024-01-01T00:15:00.000', 'trip_total': '20.00'},
        ]
        count = response([{'n': '2'}])
        with patch('taxi.download.fetch', side_effect=[count, response(rows), response([]), count]):
            download('2024-01', 'full', base, 2)
        root = base / '2024-01' / 'full'
        out = base / 'output'
        result = aggregate([root], out)
        self.assertEqual(result['rows'], 2)
        con = duckdb.connect(':memory:')
        try:
            q = con.execute('SELECT trips, unknown_pickup_area, missing_trip_total FROM read_parquet(?)', [str(out / 'quality.parquet')]).fetchone()
            self.assertEqual(q, (2, 1, 0))
            h = con.execute('SELECT sum(pickups), count(*) FROM read_parquet(?)', [str(out / 'hourly.parquet')]).fetchone()
            self.assertEqual(h, (2, 2))
            r = con.execute('SELECT sum(receipt_sum) FROM read_parquet(?)', [str(out / 'community.parquet')]).fetchone()[0]
            self.assertEqual(r, 30)
        finally:
            con.close()
        with self.assertRaises(FileExistsError):
            aggregate([root], out)
        with self.assertRaises(ValueError):
            aggregate([root, root], base / 'duplicate')
        self.assertFalse((base / 'duplicate').exists())

if __name__ == '__main__':
    unittest.main()
