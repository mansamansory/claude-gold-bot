"""Poot TL — trendlijn-koop v2 (methode eigenaar, ronde 32; aparte tactiek, eigenaar 19-12-2026)."""
import random
import unittest
from datetime import datetime, timedelta, timezone

from core.models import BUY, CLOSE, HOLD, Candle, Position, Signal
from strategy.trendlijn import LEG, TrendlijnLeg, scan

UTC = timezone.utc
T0 = datetime(2026, 1, 5, tzinfo=UTC)


def walk(seed, n=600):
    rnd = random.Random(seed)
    p, out = 2000.0, []
    for i in range(n):
        o = p
        c = o + rnd.gauss(0.05, 3)
        h = max(o, c) + abs(rnd.gauss(0, 1.5))
        l = min(o, c) - abs(rnd.gauss(0, 1.5))
        out.append(Candle(T0 + timedelta(hours=i), o, h, l, c))
        p = c
    return out


def arrays(b):
    return [x.open for x in b], [x.high for x in b], [x.low for x in b], [x.close for x in b]


def find_signal():
    """Eerste (seed, j) waarbij het signaal op de laatste candle nog een wachtende koopstop geeft."""
    for seed in range(200):
        bars = walk(seed)
        for j in range(60, len(bars)):
            _, w = scan(*arrays(bars[:j + 1]))
            if w and w[-1]["j"] == j:
                return bars, j, w[-1]
    raise AssertionError("geen signaal in synthetische data")


class TestScan(unittest.TestCase):
    def test_regels_signaal(self):
        bars, j, x = find_signal()
        b = bars[j]
        rng = b.high - b.low
        self.assertGreaterEqual((b.close - b.low) / rng, 2 / 3)                 # slot in bovenste derde
        self.assertGreaterEqual((min(b.open, b.close) - b.low) / rng, 0.4)       # onderlont ≥ 40%
        self.assertGreater(x["trig"], b.high)                                    # koopstop boven de high
        self.assertLess(x["stop"], b.low + 1e-9)                                 # stop onder de candle
        self.assertGreater(x["trig"], x["stop"])

    def test_trades_alleen_kopen_3r(self):
        bars = walk(7, 3000)
        tr, _ = scan(*arrays(bars))
        self.assertTrue(tr)
        for t in tr:
            self.assertAlmostEqual(t["tgt"] - t["px"], 3 * (t["px"] - t["stop"]), places=6)
            if t["uit"] is not None:
                self.assertLessEqual(t["uit"] - t["e"], 47)                      # max 48 uur
        for a, b in zip(tr, tr[1:]):
            self.assertGreater(b["e"], a["uit"])                                 # één positie tegelijk


class TestLeg(unittest.TestCase):
    def setUp(self):
        self.bars, self.j, self.x = find_signal()
        self.h1 = self.bars[:self.j + 1]
        self.t = self.bars[self.j].open_utc + timedelta(hours=1)                 # signaalcandle net gesloten

    def m1(self, t, high):
        return [Candle(t, high - 1, high, high - 2, high - 0.5)]

    def test_koopstop_geraakt_buy_met_vaste_stop(self):
        leg = TrendlijnLeg({})
        s = leg.evaluate(self.m1(self.t, self.x["trig"] - 1), self.h1)
        self.assertEqual(s.action, HOLD)
        self.assertIn("koopstop", s.reason)
        s = leg.evaluate(self.m1(self.t + timedelta(minutes=1), self.x["trig"] + 0.5), self.h1)
        self.assertEqual((s.action, s.meta["leg"], s.meta["sl_vast"]), (BUY, LEG, True))
        self.assertAlmostEqual(s.sl, round(self.x["stop"], 2))
        self.assertAlmostEqual(s.tp - s.entry_ref, 3 * (s.entry_ref - self.x["stop"]), places=1)
        s2 = leg.evaluate(self.m1(self.t + timedelta(minutes=2), self.x["trig"] + 0.5), self.h1)
        self.assertEqual(s2.action, HOLD)                                        # één trade per setup
        leg.release(s)                                                           # geweigerd vóór verzending → herkansing
        s3 = leg.evaluate(self.m1(self.t + timedelta(minutes=3), self.x["trig"] + 0.5), self.h1)
        self.assertEqual(s3.action, BUY)

    def test_venster_3_uur(self):
        leg = TrendlijnLeg({})
        s = leg.evaluate(self.m1(self.t + timedelta(hours=3, minutes=1), self.x["trig"] + 1), self.h1)
        self.assertEqual(s.action, HOLD)

    def test_sluit_na_48_uur(self):
        leg = TrendlijnLeg({})
        pos = Position(1, BUY, 0.05, 2000.0, 1990.0, 2030.0, 1, "CGB-TL-x", 0.0, open_utc=self.t)
        self.assertEqual(leg.evaluate(self.m1(self.t + timedelta(hours=47), 2001), self.h1, pos).action, HOLD)
        self.assertEqual(leg.evaluate(self.m1(self.t + timedelta(hours=48), 2001), self.h1, pos).action, CLOSE)


class TestEngineKoppeling(unittest.TestCase):
    def test_levels_vaste_stop(self):
        from core.engine import LEGS, Engine
        self.assertIn("TL", LEGS)

        class S:
            digits = 2
        e = Engine.__new__(Engine)
        e.spec = S()
        sig = Signal(BUY, "t", None, 2000.0, 1990.0, 2030.0, {"leg": "TL", "sl_vast": True, "rr": 3.0})
        self.assertEqual(e._levels(sig, 2002.0), (1990.0, 2038.0))

    def test_multileg_tl(self):
        from strategy.multi_leg import MultiLegStrategy
        self.assertIn("TL", MultiLegStrategy.legs)


if __name__ == "__main__":
    unittest.main()
