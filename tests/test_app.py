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
            (a, "quality", "SELECT DATE '2024-01-01' AS month, 3 AS trips, 1 AS unknown_pickup_area, 0 AS missing_trip_total"),
            (a, "community", "SELECT 1 AS pickup_community_area, 3 AS pickups, 21.0 AS receipt_sum"),
            (a, "hour_of_week", "SELECT 13 AS hour_of_day, 3 AS pickups"),
            (f, "metrics", "SELECT 'test' AS split, 'baseline' AS model, 1 AS area_hours, 1.0 AS mae, 1.0 AS rmse"),
            (f, "predictions", "SELECT TIMESTAMP '2025-04-01 00:00:00' AS pickup_hour, 1 AS area, 'test' AS split, 2 AS actual, 1.0 AS area_mean, 1.5 AS history_mean, 2.5 AS recent_mean"),
            (s, "summary", "SELECT 'test' AS split, 'historical' AS policy, 1 AS hours, 2 AS simulated_served, 0 AS simulated_unserved, 1 AS simulated_unused"),
        ]
        for folder, name, sql in fixtures:
            con.execute(f"COPY ({sql}) TO '{folder / (name + '.parquet')}' (FORMAT PARQUET)")
        con.close()
        page = render_page(a, f, s, area=1, split="test")
        self.assertNotIn("Cannot read selected output", page)
        for value in ("2024-01", "2026-01-01", "baseline", "2.5", "historical", "SIMULATED"):
            self.assertIn(value, page)

class ExperimentViewTest(unittest.TestCase):
    def report(self):
        x = {"control": 77.0, "treatment": 77.5, "estimate": 0.5, "ci": [0.1, 0.9]}
        f = {"mae": 1.0, "wape": 0.3}
        return {"simulated": True, "split": "validation", "period": ["2025-01-01", "2025-04-01"], "replications": 2,
                "decision": "HOLD: <b>test</b>", "primary": x, "secondary_fleets": {"70": x},
                "config": {"simulation": {"primary_fleet": 100}}, "reference": {"perfect_foresight_vs_control": x},
                "guardrails": {"low_volume_fulfilment_pp": x, "empty_minutes_per_served_trip": x},
                "forecast_benchmark": {k: f for k in ("control_2024_profile", "last_week_same_hour", "treatment_forecast")}}

    def test_view_is_labelled_simulated_and_escaped(self):
        root = Path("data/test-app") / uuid4().hex
        root.mkdir(parents=True)
        (root / "report.json").write_text(json.dumps(self.report()))
        page = render_page(experiment=root)
        self.assertIn("Allocation experiment • SIMULATED", page)
        self.assertIn("+0.50 pp", page)
        self.assertIn("HOLD: &lt;b&gt;test", page)
        (root / "report.json").write_text(json.dumps({**self.report(), "simulated": False}))
        self.assertIn("not labelled as simulated", render_page(experiment=root))
        self.assertNotIn("Allocation experiment", render_page())

if __name__ == "__main__":
    unittest.main()
