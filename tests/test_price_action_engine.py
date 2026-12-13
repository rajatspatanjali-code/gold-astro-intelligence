import unittest
import pandas as pd
from price_action_engine import normalize_ohlcv, build_signals, backtest

class PriceActionTests(unittest.TestCase):
    def test_normalize_requires_ohlc(self):
        with self.assertRaises(ValueError):
            normalize_ohlcv(pd.DataFrame({"datetime":["2026-01-01"],"close":[1]}))
    def test_normalize_sorts_and_deduplicates(self):
        d = pd.DataFrame({"datetime":["2026-01-01 00:15","2026-01-01 00:00","2026-01-01 00:15"],
                          "open":[2,1,3],"high":[3,2,4],"low":[1,0,2],"close":[2,1,3]})
        out = normalize_ohlcv(d)
        self.assertEqual(len(out),2)
        self.assertTrue(out.index.is_monotonic_increasing)
    def test_empty_signals_safe(self):
        idx = pd.date_range("2026-01-01", periods=80, freq="15min")
        d = pd.DataFrame({"open":range(100,180),"high":range(101,181),"low":range(99,179),"close":range(100,180)}, index=idx)
        h = d.resample("1h").agg({"open":"first","high":"max","low":"min","close":"last"})
        self.assertIsInstance(build_signals(d,h), pd.DataFrame)

if __name__ == "__main__":
    unittest.main()
