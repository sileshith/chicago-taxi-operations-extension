import hashlib
import json
import unittest
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import duckdb
from taxi.parquet_io import convert

class ParquetTests(unittest.TestCase):
    def test_projection_and_no_overwrite(self):
        # Retain unique artifacts: no cleanup or replacement of user files.
        folder = Path('data/test-fixtures') / uuid4().hex
        folder.mkdir(parents=True)
        source, raw, clean = (folder / n for n in ('source.json', 'raw.parquet', 'clean.parquet'))
        rows = [
            {'trip_id': 'a', 'trip_start_timestamp': '2024-01-01T00:00:00.000', 'pickup_community_area': '3', 'fare': '12.50', 'source_extra': 'kept'},
            {'trip_id': 'b', 'trip_start_timestamp': '2024-01-01T00:15:00.000', 'pickup_community_area': '999', 'fare': 'bad'},
        ]
        with source.open('x') as f:
            json.dump(rows, f)
        self.assertEqual(convert(source, raw, clean), {'rows': 2, 'missing_pickup_area': 1})
        con = duckdb.connect(':memory:')
        try:
            got = con.execute('SELECT trip_id, pickup_community_area, fare FROM read_parquet(?) ORDER BY trip_id', [str(clean)]).fetchall()
            columns = {r[0] for r in con.execute('DESCRIBE SELECT * FROM read_parquet(?)', [str(raw)]).fetchall()}
        finally:
            con.close()
        self.assertEqual(got, [('a', 3, Decimal('12.50')), ('b', None, None)])
        self.assertIn('source_extra', columns)
        before = hashlib.sha256(raw.read_bytes()).hexdigest()
        with self.assertRaises(FileExistsError):
            convert(source, raw, clean)
        self.assertEqual(before, hashlib.sha256(raw.read_bytes()).hexdigest())

if __name__ == '__main__':
    unittest.main()
