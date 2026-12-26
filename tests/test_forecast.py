import unittest
import uuid
from pathlib import Path
import duckdb
from taxi.forecast import make_predictions, run

class ForecastTests(unittest.TestCase):
    def probe(self, future):
        con = duckdb.connect(':memory:')
        try:
            con.execute('CREATE TABLE observed(pickup_hour TIMESTAMP, area BIGINT, actual BIGINT)')
            con.execute("INSERT INTO observed VALUES (TIMESTAMP '2024-12-25 09:00:00', 1, 80), (TIMESTAMP '2025-01-01 09:00:00', 1, ?)", [future])
            make_predictions(con)
            row = con.execute("""SELECT actual, area_mean, history_mean, recent_mean, split
                FROM predictions WHERE area=1 AND pickup_hour=TIMESTAMP '2025-01-01 09:00:00'""").fetchone()
            split = con.execute("""SELECT split FROM predictions WHERE area=1
                AND pickup_hour=TIMESTAMP '2025-04-01 00:00:00'""").fetchone()[0]
            sizes = dict(con.execute('SELECT split, count(*) FROM predictions GROUP BY split').fetchall())
            return row, split, sizes
        finally:
            con.close()

    def test_frozen_cutoff_and_boundaries(self):
        one, split, sizes = self.probe(2)
        two, _, _ = self.probe(999)
        self.assertEqual((one[0], two[0]), (2, 999))
        self.assertEqual(one[1:4], two[1:4])
        self.assertAlmostEqual(one[3], 10.0)
        self.assertEqual(one[4], 'validation')
        self.assertEqual(split, 'test')
        self.assertEqual(sizes, {'validation': 90 * 24 * 77, 'test': 91 * 24 * 77})

    def test_missing_snapshots_rejected_before_output(self):
        out = Path('data/test-fixtures') / uuid.uuid4().hex / 'forecast'
        with self.assertRaises(ValueError):
            run([], out)
        self.assertFalse(out.exists())

if __name__ == '__main__':
    unittest.main()
