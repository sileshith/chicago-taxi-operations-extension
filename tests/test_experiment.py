"""Allocation experiment: assignment, metrics, leakage and freeze rules. Synthetic data only."""
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import duckdb
import numpy as np
from taxi import dayahead as fc, dispatch_sim as sim, experiment as ex, paired, switchback

CFG = {'fleet_share_of_trips': 0.5, 'default_trip_seconds': 600, 'max_trip_seconds': 7200,
       'within_area_minutes': 4.0, 'max_pickup_minutes': 12.0, 'max_reposition_minutes': 60.0}
FCFG = {'level_window_days': 28, 'same_slot_weeks': [4, 8], 'blend_weights': [0.5]}

def far_apart():
    m = np.full((77, 77), 30.0)
    np.fill_diagonal(m, 4.0)
    return m

def requests(rows):
    return tuple(np.array(c, dtype=np.int64) for c in zip(*rows))

class Leakage(unittest.TestCase):
    def setUp(self):
        self.counts = np.random.default_rng(0).poisson(5, (400, 24, 77)).astype(float)

    def test_forecast_ignores_everything_after_the_cutoff(self):
        for lag in (1, 35):
            changed = self.counts.copy()
            changed[380 - lag:] = 9999  # first unavailable day for day 380
            a = fc.candidates(self.counts, fc.slot_profile(self.counts, 300), [380], FCFG, lag)
            b = fc.candidates(changed, fc.slot_profile(changed, 300), [380], FCFG, lag)
            for name in a:
                np.testing.assert_array_equal(a[name], b[name])

    def test_forecast_does_use_the_last_available_day(self):
        changed = self.counts.copy()
        changed[378] = 9999
        p = fc.slot_profile(self.counts, 300)
        self.assertFalse(np.array_equal(fc.level_adjusted(self.counts, p, [380], 28, 1), fc.level_adjusted(changed, p, [380], 28, 1)))

    def test_control_uses_training_days_only(self):
        changed = self.counts.copy()
        changed[300:] = 9999
        np.testing.assert_array_equal(fc.slot_profile(self.counts, 300), fc.slot_profile(changed, 300))

    def test_loader_never_returns_the_excluded_period(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'h.parquet'
            duckdb.sql("""SELECT * FROM (VALUES (TIMESTAMP '2025-03-31 23:00:00', 8, 3), (TIMESTAMP '2025-04-01 00:00:00', 8, 777),
                (TIMESTAMP '2025-03-31 23:00:00', NULL, 5)) t(pickup_hour, pickup_community_area, pickups)""").write_parquet(str(path))
            c = fc.load_counts(path, '2025-04-01')
        self.assertEqual((c.shape[0], c.sum(), c[-1, 23, 7]), (456, 3, 3))

    def test_calibration_rejects_later_trips(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 't.parquet'
            duckdb.sql("SELECT TIMESTAMP '2025-01-01' AS trip_start_timestamp").write_parquet(str(path))
            with self.assertRaisesRegex(ValueError, 'non-training'):
                sim.calibrate([str(path)])

class ShareError(unittest.TestCase):
    def test_ignores_volume_but_not_misplacement(self):
        y = np.random.default_rng(1).random((2, 24, 77))
        self.assertAlmostEqual(fc.share_error(y, 3 * y), 0)
        a, p = np.zeros((1, 1, 77)), np.zeros((1, 1, 77))
        a[0, 0, 0], p[0, 0, :2] = 10, 1
        self.assertAlmostEqual(fc.share_error(a, p), 0.5)

class Simulator(unittest.TestCase):
    def test_largest_remainder(self):
        self.assertEqual(sim.largest_remainder([1, 1, 1], 5).tolist(), [2, 2, 1])
        self.assertEqual(sim.largest_remainder([0, 0], 3).tolist(), [2, 1])
        for n in range(50):
            self.assertEqual(sim.largest_remainder(np.random.default_rng(n).random(77), n).sum(), n)
        with self.assertRaises(ValueError):
            sim.largest_remainder([-1, 2], 3)

    def run_toy(self, reqs, weights, fleet=1, **kw):
        low = np.zeros(77, dtype=int)
        low[1] = 1
        return sim.simulate(requests(reqs), weights, far_apart(), fleet, 0, low, CFG, **kw)

    def test_hand_computed_day(self):
        w = np.zeros((1, 24, 77))
        w[:, :, 0] = 1
        # one taxi in area 0. 10:00 served (4 min pickup + 10 min ride, back at 10:14); 10:05 lost;
        # 10:20 served; 10:21 in area 1 lost because it is 30 minutes away.
        out = self.run_toy([(600, 0, 0, 10), (605, 0, 0, 10), (620, 0, 0, 10), (621, 1, 0, 5)], w)
        self.assertEqual(out[0].tolist(), [4, 2, 1, 0, 0, 8])

    def test_repositioning_takes_time_and_is_counted(self):
        w = np.zeros((1, 24, 77))
        w[:, :10, 0] = 1
        w[:, 10:, 1] = 1  # move at 10:00, arrive 10:30
        out = self.run_toy([(610, 1, 1, 5), (640, 1, 1, 5)], w)
        self.assertEqual(out[0].tolist(), [2, 1, 2, 1, 30, 4])
        self.assertEqual(self.run_toy([(610, 1, 1, 5), (640, 1, 1, 5)], w, reposition=False)[0, 4], 0)

    def test_same_policy_gives_exactly_zero_difference_and_seeds_reproduce(self):
        rng = np.random.default_rng(3)
        trips = {'minute': np.sort(rng.integers(0, 14 * 96, 4000) * 15), 'origin': rng.integers(0, 77, 4000),
                 'dest': rng.integers(-1, 77, 4000), 'seconds': rng.integers(0, 3000, 4000)}
        od = np.ones((77, 77))
        a, b, c = (sim.draw_requests(trips, od, CFG, s) for s in (1, 1, 2))
        self.assertTrue(all(np.array_equal(x, y) for x, y in zip(a, b)))
        self.assertFalse(np.array_equal(a[0], c[0]))
        self.assertTrue((a[2] >= 0).all() and (a[2] < 77).all() and (a[3] >= 1).all())
        w = rng.random((14, 24, 77))
        x = [sim.simulate(r, w, far_apart(), 60, 0, np.ones(77, int), CFG) for r in (a, b)]
        np.testing.assert_array_equal(*x)
        self.assertEqual(x[0][:, 0].sum(), len(a[0]))
        res = paired.compare(x[0][None], x[1][None], 1, 0, draws=50)
        self.assertEqual((res['estimate'], res['p']), (0, 1))

class Inference(unittest.TestCase):
    def test_t_quantiles_match_published_table(self):
        for p, df, want in ((.975, 11, 2.201), (.975, 12, 2.179), (.95, 5, 2.015), (.975, 1, 12.706)):
            self.assertAlmostEqual(paired.t_quantile(p, df), want, places=3)

    def test_paired_t_by_hand(self):
        r = paired.paired_t([1, 2, 3, 4])  # mean 2.5, sd 1.29099, se 0.645497, t 3.873, df 3
        self.assertAlmostEqual(r['se'], 0.645497, places=6)
        self.assertAlmostEqual(r['ci'][0], 2.5 - 3.182446 * 0.645497, places=4)
        self.assertAlmostEqual(r['p'], 0.0305, places=4)

    def test_weeks_are_the_unit_and_partial_week_is_kept(self):
        self.assertEqual(np.bincount(paired.week_blocks(90)).tolist(), [7] * 11 + [13])
        self.assertEqual(paired.week_blocks(91).max() + 1, 13)

    def test_more_replications_do_not_add_pairs(self):
        c = np.ones((1, 21, 2)) * [10, 5]
        t = c.copy()
        t[0, :, 1] += np.repeat([1, 2, 3], 7)
        one, many = (paired.compare(np.repeat(c, k, 0), np.repeat(t, k, 0), 1, 0, draws=50) for k in (1, 50))
        self.assertEqual((one['n'], many['n']), (3, 3))
        self.assertAlmostEqual(one['se'], many['se'])
        self.assertAlmostEqual(one['estimate'], 20.0)

    def test_holm(self):
        np.testing.assert_allclose(paired.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_decision_rule(self):
        ok, bad = {'g': {'pass': True}}, {'g': {'pass': False}}
        for ci, g, word in (([1.1, 2], ok, 'SUPPORTS'), ([.2, .9], ok, 'HOLD'), ([.5, 1.5], ok, 'INCONCLUSIVE'), ([1.1, 2], bad, 'HOLD')):
            self.assertTrue(paired.decide({'ci': ci}, g, 1.0).startswith(word))

class Switchback(unittest.TestCase):
    def test_every_weekday_is_balanced_and_seeded(self):
        arm = switchback.assign(6, 9)
        self.assertEqual(arm.reshape(-1, 7).sum(axis=0).tolist(), [6] * 7)
        self.assertEqual(arm.tolist(), switchback.assign(6, 9).tolist())
        self.assertNotEqual(arm.tolist(), switchback.assign(6, 10).tolist())

    def test_recovers_known_effect(self):
        arm = switchback.assign(4, 1)
        base = np.tile(np.arange(7.0), 8)
        self.assertAlmostEqual(switchback.pair_differences(base + 2.0 * arm, arm).mean(), 2.0)

    def test_sample_size_and_aa_rate(self):
        self.assertEqual(switchback.pairs_needed(1.0, 0.5), 34)  # standard paired-t answer, d = 0.5
        y = np.random.default_rng(5).normal(80, 2, 84)
        self.assertLess(abs(switchback.aa_rejection_rate(y, 1500, 1) - 0.05), 0.025)

    def test_adjustment_removes_a_linear_covariate(self):
        x = np.arange(20.0)
        self.assertAlmostEqual(switchback.adjusted_sd(3 * x + 1, x), 0)

class Freeze(unittest.TestCase):
    def test_test_period_is_locked(self):
        with tempfile.TemporaryDirectory() as d:
            lock = Path(d) / 'lock.json'
            with mock.patch.object(ex, 'LOCK', lock):
                with self.assertRaisesRegex(PermissionError, 'freeze'):
                    ex.run('test', Path(d) / 'out')
                lock.write_text(json.dumps({'fingerprint': {'config': 'old'}, 'selected_forecast': 'x'}))
                with self.assertRaisesRegex(PermissionError, 'changed'):
                    ex.run('test', Path(d) / 'out')
                lock.write_text(json.dumps({'fingerprint': ex.fingerprint(), 'selected_forecast': 'x'}))
                with self.assertRaisesRegex(PermissionError, 'replications'):
                    ex.run('test', Path(d) / 'out', reps=2)

    def test_freeze_needs_matching_validation_report_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rep = {'split': 'test', 'fingerprint': ex.fingerprint(), 'selected_forecast': 'x'}
            (d / 'report.json').write_text(json.dumps(rep))
            with self.assertRaises(ValueError):
                ex.freeze(d, lock_path=d / 'lock')
            (d / 'report.json').write_text(json.dumps({**rep, 'split': 'validation'}))
            ex.freeze(d, lock_path=d / 'lock')
            with self.assertRaises(FileExistsError):
                ex.freeze(d, lock_path=d / 'lock')

if __name__ == '__main__':
    unittest.main()
