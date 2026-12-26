import json
import unittest
from pathlib import Path
from uuid import uuid4
import duckdb
from taxi.forecast import make_predictions
from taxi.parquet_io import literal
from taxi.simulate import allocate, run

class SimulationTests(unittest.TestCase):
    def test_allocation_conservation_and_zero_weights(self):
        con = duckdb.connect(':memory:')
        try:
            con.execute("""CREATE TABLE predictions(pickup_hour TIMESTAMP, area INTEGER, actual INTEGER,
                         split VARCHAR, history_mean DOUBLE, recent_mean DOUBLE)""")
            con.execute("""INSERT INTO predictions VALUES
              ('2025-01-01 00:00:00',1,2,'validation',1,0), ('2025-01-01 00:00:00',2,0,'validation',1,3),
              ('2025-01-01 00:00:00',3,2,'validation',1,1), ('2025-01-01 01:00:00',1,0,'validation',0,0),
              ('2025-01-01 01:00:00',2,0,'validation',0,0), ('2025-01-01 01:00:00',3,0,'validation',0,0)""")
            allocate(con, 5)
            def taxis(hour, policy):
                return con.execute('SELECT taxis FROM allocation WHERE pickup_hour=? AND policy=? ORDER BY area', [hour, policy]).fetchall()
            self.assertEqual(taxis('2025-01-01 00:00:00', 'historical'), [(2,), (2,), (1,)])
            self.assertEqual(taxis('2025-01-01 00:00:00', 'forecast'), [(0,), (4,), (1,)])
            self.assertEqual(taxis('2025-01-01 01:00:00', 'forecast'), [(2,), (2,), (1,)])
            bad = con.execute("""SELECT count(*) FROM allocation WHERE
                simulated_served + simulated_unserved != actual OR simulated_served + simulated_unused != taxis""").fetchone()[0]
            self.assertEqual(bad, 0)
            totals = dict(con.execute("""SELECT policy, sum(simulated_served) FROM allocation
                WHERE pickup_hour='2025-01-01 00:00:00' GROUP BY policy""").fetchall())
            self.assertEqual(totals, {'historical': 3, 'forecast': 1})
        finally:
            con.close()

    def test_full_synthetic_grid_and_exclusive_output(self):
        base = Path('data/test-simulation') / uuid4().hex
        fc = base / 'forecast'
        fc.mkdir(parents=True)
        con = duckdb.connect(':memory:')
        try:
            con.execute('CREATE TABLE observed(pickup_hour TIMESTAMP, area BIGINT, actual BIGINT)')
            con.execute("INSERT INTO observed VALUES ('2024-12-25 09:00:00',1,80), ('2025-01-01 09:00:00',1,2)")
            make_predictions(con)
            con.execute(f"COPY (SELECT * FROM predictions) TO {literal(fc / 'predictions.parquet')} (FORMAT PARQUET)")
        finally:
            con.close()
        (fc / 'provenance.json').write_text(json.dumps({'train': '[2024-01-01, 2025-01-01)'}))
        out = base / 'simulation'
        summary = run(fc, out, 100)
        self.assertEqual(len(summary), 4)
        self.assertTrue(json.loads((out / 'provenance.json').read_text())['simulated'])
        with self.assertRaises(FileExistsError):
            run(fc, out, 100)

if __name__ == '__main__':
    unittest.main()
