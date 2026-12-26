import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import duckdb
from taxi.download import download
from taxi.forecast import REQUIRED, run

def response(rows):
    return json.dumps(rows).encode(), rows

class ForecastIntegrationTests(unittest.TestCase):
    def test_complete_mocked_months_to_outputs(self):
        base = Path('data/test-forecast') / uuid4().hex
        roots = []
        count = response([{'n': '1'}])
        for month in sorted(REQUIRED):
            rows = [{'trip_id': 'a', 'trip_start_timestamp': month + '-01T00:00:00.000',
                     'pickup_community_area': '3', 'trip_total': '10.00'}]
            with patch('taxi.download.fetch', side_effect=[count, response(rows), response([]), count]):
                download(month, 'synthetic', base, 2)
            roots.append(base / month / 'synthetic')
        out = base / 'forecast'
        metrics = run(roots, out)
        self.assertEqual(len(metrics), 6)
        self.assertEqual(json.loads((out / 'provenance.json').read_text())['rows'], 18)
        con = duckdb.connect(':memory:')
        try:
            row = con.execute("""SELECT actual, split FROM read_parquet(?)
                WHERE area=3 AND pickup_hour=TIMESTAMP '2025-01-01 00:00:00'""",
                [str(out / 'predictions.parquet')]).fetchone()
            self.assertEqual(row, (1, 'validation'))
        finally:
            con.close()
        with self.assertRaises(FileExistsError):
            run(roots, out)

if __name__ == '__main__':
    unittest.main()
