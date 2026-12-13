import unittest
from datetime import datetime, timedelta
from medini_engine import directional_windows

class DirectionalWindowTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 4, 9, 0)

    def test_window_ends_at_next_sample_boundary(self):
        points = [
            (self.start, 0.5),
            (self.start + timedelta(minutes=15), 0.7),
            (self.start + timedelta(minutes=30), 0.0),
        ]
        buy, sell = directional_windows(points)
        self.assertEqual(len(buy), 1)
        self.assertEqual(buy[0][1], self.start)
        self.assertEqual(buy[0][2], self.start + timedelta(minutes=30))
        self.assertEqual(sell, [])

    def test_final_window_includes_last_sample_interval(self):
        points = [
            (self.start, -0.5),
            (self.start + timedelta(minutes=15), -0.7),
        ]
        buy, sell = directional_windows(points)
        self.assertEqual(buy, [])
        self.assertEqual(len(sell), 1)
        self.assertEqual(sell[0][2], self.start + timedelta(minutes=30))

    def test_direction_changes_do_not_overlap(self):
        points = [
            (self.start, 0.5),
            (self.start + timedelta(minutes=15), -0.5),
        ]
        buy, sell = directional_windows(points)
        self.assertEqual(buy[0][2], sell[0][1])

if __name__ == "__main__":
    unittest.main()
