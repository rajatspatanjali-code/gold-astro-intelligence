import unittest
import pandas as pd
from angelone_feed import resolve_nearest_future

class AngelOneContractTests(unittest.TestCase):
    def test_selects_nearest_upcoming_gold_future(self):
        master = pd.DataFrame([
            {"name":"GOLD","symbol":"GOLD27FEBFUT","token":"100","expiry":"25FEB2027","exch_seg":"MCX","instrumenttype":"FUTCOM","lotsize":"1"},
            {"name":"GOLD","symbol":"GOLD27JANFUT","token":"101","expiry":"05JAN2027","exch_seg":"MCX","instrumenttype":"FUTCOM","lotsize":"1"},
            {"name":"CRUDEOIL","symbol":"CRUDEOIL27JANFUT","token":"200","expiry":"19JAN2027","exch_seg":"MCX","instrumenttype":"FUTCOM","lotsize":"100"},
        ])
        master["expiry_date"] = pd.to_datetime(master["expiry"], format="%d%b%Y")
        result = resolve_nearest_future("MCX Gold", master)
        self.assertEqual(result["token"], "101")
        self.assertEqual(result["symbol"], "GOLD27JANFUT")

    def test_rejects_unknown_instrument(self):
        with self.assertRaises(ValueError):
            resolve_nearest_future("MCX Silver", pd.DataFrame())

if __name__ == "__main__":
    unittest.main()
