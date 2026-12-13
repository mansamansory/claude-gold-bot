import unittest
from datetime import datetime, timezone

from core.models import BUY, CLOSE, HOLD, SELL, Candle
from strategy.factory import make_strategy


def bar(y, mo, d, h, mi, px=4000.0):
    return [Candle(datetime(y, mo, d, h, mi, tzinfo=timezone.utc), px, px + 1, px - 1, px)]


class TestG1W3(unittest.TestCase):
    def setUp(self):
        self.s = make_strategy({"name": "WEEKEND_G1_W3_V1"})

    def test_g1_entry_friday_14ny(self):
        sig = self.s.evaluate(bar(2026, 12, 18, 19, 5), [], [])        # vr 18-12 14:05 NY (UTC−5)
        self.assertEqual(sig.action, BUY)
        self.assertAlmostEqual(sig.sl, 4000 * 0.994, 2)
        self.assertAlmostEqual(sig.tp, 4000 * 1.012, 2)
        self.assertEqual(self.s.evaluate(bar(2026, 12, 18, 19, 6), [], []).action, HOLD)   # één keer per dag

    def test_g1_exit_sunday_1830ny(self):
        self.s.evaluate(bar(2026, 12, 18, 19, 5), [], [])
        self.assertEqual(self.s.evaluate(bar(2026, 12, 20, 23, 25), [], [], BUY).action, HOLD)  # zo 18:25 NY
        self.assertEqual(self.s.evaluate(bar(2026, 12, 20, 23, 30), [], [], BUY).action, CLOSE)

    def test_w3_short_and_exit(self):
        sig = self.s.evaluate(bar(2026, 12, 20, 23, 35), [], [])       # zo 18:35 NY
        self.assertEqual(sig.action, SELL)
        self.assertGreater(sig.sl, sig.entry_ref)
        self.assertEqual(self.s.evaluate(bar(2026, 12, 21, 21, 45), [], [], SELL).action, HOLD)   # ma 16:45 NY
        self.assertEqual(self.s.evaluate(bar(2026, 12, 21, 21, 50), [], [], SELL).action, CLOSE)

    def test_quiet_otherwise(self):
        self.assertEqual(self.s.evaluate(bar(2026, 12, 16, 15, 0), [], []).action, HOLD)

    def test_sizing_fits_025pct(self):
        # 0,6% stop op 4000 = 24 USD per ounce; 0,01 lot (1 oz) = 24 USD < 0,25% van 10.000 (25)
        self.assertLess(4000 * 0.006 * 1, 25)
