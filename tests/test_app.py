import json
import unittest
from pathlib import Path
from uuid import uuid4
import duckdb
from taxi.app import esc, render_page

class AppTest(unittest.TestCase):
    def test_empty_and_invalid(self):
        page = render_page()
        self.assertIn("No aggregate output selected", page)
        self.assertIn("SIMULATED", page)
        self.assertEqual(esc("<script>"), "&lt;script&gt;")
        with self.assertRaises(ValueError):
            render_page(area=0)
        with self.assertRaises(ValueError):
            render_page(split="train")

    def test_synthetic_outputs(self):
        root = Path("data/test-app") / uuid4().hex
        a, f, s = (root / name for name in ("aggregate", "forecast", "simulation"))
        for folder in (a, f, s):
            folder.mkdir(parents=True)
        with (a / "provenance.json").open("x") as out:
            json.dump({"snapshots": [{"month": "2024-01", "rows": 3, "completed_at": "2026-01-01T00:00:00Z"}]}, out)
        con = duckdb.connect()
        fixtures = [
            (a, "quality", "SELECT DATE '2024-01-01' month, 3 trips, 1 unknown_pickup_area, 0 missing_trip_total"),
            (a, "community", "SELECT 1 pickup_community_area, 3 pickups, 21.0 receipt_sum"),
            (a, "hour_of_week", "SELECT 13 hour_of_day, 3 pickups"),
            (f, "metrics", "SELECT 'test' split, 'baseline' model, 1 area_hours, 1.0 mae, 1.0 rmse"),
            (f, "predictions", "SELECT TIMESTAMP '2025-04-01 00:00:00' pickup_hour, 1 area, 'test' split, 2 actual, 1.0 area_mean, 1.5 history_mean, 2.5 recent_mean"),
            (s, "summary", "SELECT 'test' split, 'historical' policy, 1 hours, 2 simulated_served, 0 simulated_unserved, 1 simulated_unused"),
        ]
        for folder, name, sql in fixtures:
            con.execute(f"COPY ({sql}) TO ? (FORMAT PARQUET)", [str(folder / (name + ".parquet"))])
        con.close()
        page = render_page(a, f, s, area=1, split="test")
        self.assertNotIn("Cannot read selected output", page)
        for value in ("2024-01", "2026-01-01", "baseline", "2.5", "historical", "SIMULATED"):
            self.assertIn(value, page)

if __name__ == "__main__":
    unittest.main()
