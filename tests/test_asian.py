import unittest
from datetime import datetime, timedelta, timezone

from core.models import BUY, HOLD, Candle
from strategy.asian_breakout import AsianBreakoutStrategy

UTC = timezone.utc
# Woensdag 25-11-2026: New York = UTC-5. Aziatische range: di 20:00 NY (01:00 UTC wo) t/m wo 02:00 NY (07:00 UTC)
A0 = datetime(2026, 11, 25, 1, 0, tzinfo=UTC)


def m5_series(breakout_close):
    cs = [Candle(A0 - timedelta(minutes=5 * k), 2600, 2601, 2599, 2600) for k in range(60, 0, -1)]
    cs += [Candle(A0 + timedelta(minutes=5 * k), 2600, 2604, 2596, 2600) for k in range(72)]  # range 2596–2604
    t = A0 + timedelta(minutes=5 * 72)  # 02:00 NY
    cs.append(Candle(t, 2600, breakout_close + 0.5, 2599, breakout_close))
    return cs


class AsianTests(unittest.TestCase):
    def test_breakout_buy_with_sl_mid_and_2r(self):
        s = AsianBreakoutStrategy({})
        m5 = m5_series(2606)
        m1 = [Candle(m5[-1].open_utc + timedelta(minutes=4), 2606, 2606.5, 2605.5, 2606)]
        sig = s.evaluate(m1, m5, [])
        self.assertEqual(sig.action, BUY, sig.reason)
        self.assertEqual(sig.sl, 2600)
        self.assertAlmostEqual(sig.tp, 2606 + 2 * 6)
        m1b = [Candle(m1[0].open_utc + timedelta(minutes=10), 2610, 2610, 2610, 2610)]
        m5b = m5 + [Candle(m5[-1].open_utc + timedelta(minutes=5), 2606, 2611, 2605, 2610)]
        self.assertEqual(s.evaluate(m1b, m5b, []).action, HOLD)  # max 1 trade per dag

    def test_no_trade_inside_range(self):
        s = AsianBreakoutStrategy({})
        m5 = m5_series(2603)
        m1 = [Candle(m5[-1].open_utc + timedelta(minutes=4), 2603, 2603, 2603, 2603)]
        self.assertEqual(s.evaluate(m1, m5, []).action, HOLD)

    def test_range_too_narrow_filtered(self):
        s = AsianBreakoutStrategy({"min_range_pct": 0.5})  # 8/2600 = 0,31% < 0,5%
        m5 = m5_series(2606)
        m1 = [Candle(m5[-1].open_utc + timedelta(minutes=4), 2606, 2606, 2606, 2606)]
        self.assertEqual(s.evaluate(m1, m5, []).action, HOLD)


if __name__ == "__main__":
    unittest.main()
