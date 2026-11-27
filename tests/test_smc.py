import unittest
from datetime import datetime, timedelta, timezone

from core.models import BUY, CLOSE, HOLD, Candle
from strategy.smc import SmcStrategy, fvg, in_killzone, order_block, structure_bias, swings

UTC = timezone.utc
T0 = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)  # dinsdag 07:00 New York (killzone)


def C(i, o, h, l, c, step=300):
    return Candle(T0 + timedelta(seconds=step * i), o, h, l, c)


class SmcPrimitives(unittest.TestCase):
    def test_swing_needs_right_side_confirmation(self):
        highs = [1, 2, 3, 9, 3, 2, 1]
        c = [C(i, h - .5, h, h - 1, h - .5) for i, h in enumerate(highs)]
        self.assertIn((3, "H", 9), swings(c, 3))
        self.assertEqual([s for s in swings(c[:6], 3) if s[1] == "H"], [])  # nog niet bevestigd

    def test_fvg_bullish(self):
        c = [C(0, 10, 11, 9, 10.5), C(1, 10.5, 14, 10.4, 13.8), C(2, 13.8, 15, 12, 14.5)]
        self.assertEqual(fvg(c, 0, 2, 1), (11, 12))
        self.assertIsNone(fvg(c, 0, 2, -1))

    def test_order_block_is_last_opposite_candle(self):
        c = [C(0, 10, 10.5, 9, 9.2), C(1, 9.2, 9.6, 8.8, 9.0), C(2, 9.0, 12, 9.0, 11.8)]
        self.assertEqual(order_block(c, 0, 2, 1), (8.8, 9.6))

    def test_structure_bias_up(self):
        seq = [10, 11, 12, 11, 10, 9, 10, 11, 12, 13, 14]  # swing high 12 bevestigd, daarna close 13>12
        c = [C(i, v, v + .2, v - .2, v) for i, v in enumerate(seq)]
        self.assertEqual(structure_bias(c, 2), 1)

    def test_killzone_follows_new_york_dst(self):
        self.assertTrue(in_killzone(datetime(2026, 7, 14, 11, 30, tzinfo=UTC), [["07:00", "10:00"]]))  # 07:30 EDT
        self.assertTrue(in_killzone(datetime(2026, 1, 13, 12, 30, tzinfo=UTC), [["07:00", "10:00"]]))  # 07:30 EST
        self.assertFalse(in_killzone(datetime(2026, 1, 13, 11, 30, tzinfo=UTC), [["07:00", "10:00"]]))


def build_bullish_scenario():
    """M5: swing high 2010, swing low 2000, sweep naar 1998 met close 2001, CHoCH close 2012
    met FVG in de impuls; daarna M1 retrace in de FVG."""
    p = [2005, 2007, 2009, 2010, 2008, 2006, 2004, 2002, 2000.5, 2003, 2005, 2006, 2005, 2004]
    m5 = []
    for i, v in enumerate(p):
        m5.append(C(i, v, v + 0.5, v - 0.5, v))
    m5[8] = C(8, 2001, 2001.5, 2000, 2000.6)          # swing low 2000
    i = len(m5)
    m5.append(C(i, 2003, 2003.5, 1998, 2001))         # sweep: wick onder 2000, close erboven
    m5.append(C(i + 1, 2001, 2004, 2000.8, 2003.8))
    m5.append(C(i + 2, 2003.8, 2011, 2005, 2010.8))   # FVG: low 2005 > high 2004 (twee terug)
    m5.append(C(i + 3, 2010.8, 2013, 2009, 2012.5))   # CHoCH: close > swing high 2010.5
    return m5


class SmcScenario(unittest.TestCase):
    def setUp(self):
        self.s = SmcStrategy({"swing_len_m5": 2, "swing_len_m15": 2, "min_sl_usd": 1.0,
                              "killzones_ny": [["00:00", "23:59"]]})
        self.s._update = self._update_wrap(self.s._update)

    def _update_wrap(self, orig):
        def f(m5, m15):
            orig(m5, m15)
            self.s._bias = 1  # M15-structuur bullish voor dit scenario
        return f

    def test_buy_after_sweep_choch_and_retrace(self):
        m5 = build_bullish_scenario()
        m15 = [C(i, 2000, 2001, 1999, 2000, 900) for i in range(40)]
        pad = [C(-40 + i, 2005, 2005.5, 2004.5, 2005) for i in range(40)]
        m5 = pad + m5
        t = m5[-1].open_utc + timedelta(minutes=5)
        m1_far = [Candle(t, 2012, 2012.5, 2011.5, 2012)]
        m1 = [Candle(t - timedelta(minutes=1), 2012, 2012, 2012, 2012)] + m1_far
        self.assertEqual(self.s.evaluate(m1, m5, m15).action, HOLD)  # nog niet in zone
        m1b = m1 + [Candle(t + timedelta(minutes=1), 2006, 2006.2, 2004.0, 2004.4)]  # raakt FVG 2003,5–2005, sluit in discount (<2004,5)
        sig = self.s.evaluate(m1b, m5, m15)
        self.assertEqual(sig.action, BUY, sig.reason)
        self.assertLess(sig.sl, 1998)                 # stop onder de sweep-low
        self.assertAlmostEqual(sig.tp - sig.entry_ref, 2.5 * (sig.entry_ref - sig.sl), places=6)
        self.assertEqual(self.s.evaluate(m1b, m5, m15).action, HOLD)  # setup maar één keer

    def test_no_buy_in_premium(self):
        m5 = [C(-40 + i, 2005, 2005.5, 2004.5, 2005) for i in range(40)] + build_bullish_scenario()
        m15 = [C(i, 2000, 2001, 1999, 2000, 900) for i in range(40)]
        t = m5[-1].open_utc + timedelta(minutes=5)
        m1 = [Candle(t, 2012, 2012, 2012, 2012), Candle(t + timedelta(minutes=1), 2006, 2006.2, 2004.6, 2005.2)]
        self.assertEqual(self.s.evaluate(m1, m5, m15).action, HOLD)  # 2005,2 > 50% van de impuls

    def test_flat_before_new_york_close(self):
        m5 = [C(i, 1, 1, 1, 1) for i in range(40)]
        late = datetime(2026, 11, 24, 20, 56, tzinfo=UTC)  # 15:56 New York
        m1 = [Candle(late - timedelta(minutes=1), 1, 1, 1, 1), Candle(late, 1, 1, 1, 1)]
        self.assertEqual(self.s.evaluate(m1, m5, m5, BUY).action, CLOSE)


if __name__ == "__main__":
    unittest.main()
