import unittest
from datetime import datetime, timedelta, timezone

from medini_engine import directional_windows


class DirectionalWindowsTests(unittest.TestCase):
    def setUp(self):
        self.t0 = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
        self.step = timedelta(minutes=15)

    def test_buy_window_ends_at_next_sample_boundary(self):
        points = [(self.t0, 0.8), (self.t0 + self.step, 0.9),
                  (self.t0 + 2 * self.step, 0.0)]
        buy, sell = directional_windows(points, threshold=0.35)
        self.assertEqual(len(buy), 1)
        self.assertEqual(buy[0][1], self.t0)
        self.assertEqual(buy[0][2], self.t0 + 2 * self.step)
        self.assertEqual(sell, [])

    def test_side_change_closes_old_window_at_new_sample(self):
        points = [(self.t0, 0.8), (self.t0 + self.step, 0.9),
                  (self.t0 + 2 * self.step, -0.8),
                  (self.t0 + 3 * self.step, -0.9)]
        buy, sell = directional_windows(points, threshold=0.35)
        self.assertEqual(buy[0][2], self.t0 + 2 * self.step)
        self.assertEqual(sell[0][1], self.t0 + 2 * self.step)
        self.assertEqual(sell[0][2], self.t0 + 4 * self.step)

    def test_single_sample_uses_default_fifteen_minute_cadence(self):
        buy, sell = directional_windows([(self.t0, 0.7)])
        self.assertEqual(buy[0][2], self.t0 + self.step)
        self.assertEqual(sell, [])

    def test_empty_input(self):
        self.assertEqual(directional_windows([]), ([], []))

    def test_non_increasing_timestamps_rejected(self):
        points = [(self.t0, 0.8), (self.t0, 0.9)]
        with self.assertRaises(ValueError):
            directional_windows(points)


if __name__ == "__main__":
    unittest.main()
