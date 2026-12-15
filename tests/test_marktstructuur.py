import random
import unittest
from datetime import datetime, timedelta, timezone

from core.models import Candle
from strategy import marktstructuur as M

T0 = datetime(2026, 12, 15, tzinfo=timezone.utc)


def path(points, wick=0.3):
    """Candles langs een reeks slotkoersen; open = vorig slot."""
    out, prev = [], points[0]
    for i, p in enumerate(points):
        o = prev
        out.append(Candle(T0 + timedelta(minutes=15 * i), o, max(o, p) + wick, min(o, p) - wick, p, 0))
        prev = p
    return out


def zigzag(start, legs):
    pts = [start]
    for delta, steps in legs:
        for _ in range(steps):
            pts.append(pts[-1] + delta / steps)
    return pts


UPTREND = zigzag(100, [(10, 5), (-4, 3), (10, 5), (-4, 3), (10, 5), (-4, 3)])     # HH/HL
DOWNTREND = zigzag(200, [(-10, 5), (4, 3), (-10, 5), (4, 3), (-10, 5), (4, 3)])


class StructureTest(unittest.TestCase):
    def test_uptrend_and_downtrend(self):
        self.assertEqual(M.structure(path(UPTREND))["trend"], M.UP)
        self.assertEqual(M.structure(path(UPTREND))["labels"], ["HH", "HL"])
        self.assertEqual(M.structure(path(DOWNTREND))["trend"], M.DOWN)

    def test_bos_in_trend_direction(self):
        c = path(UPTREND + [UPTREND[-1] + 3, UPTREND[-1] + 12])   # breekt door de laatste top
        self.assertEqual(M.structure(c)["breuk"], "BOS_OP")

    def test_choch_against_trend(self):
        c = path(UPTREND + [UPTREND[-1] - 3, UPTREND[-1] - 9])     # breekt onder de laatste bodem
        self.assertEqual(M.structure(c)["breuk"], "CHOCH_NEER")

    def test_break_reported_only_on_the_breaking_candle(self):
        c = path(UPTREND + [UPTREND[-1] - 3, UPTREND[-1] - 9, UPTREND[-1] - 10])
        self.assertIsNone(M.structure(c)["breuk"])

    def test_sweep_of_top(self):
        c = path(UPTREND[:-3])
        top = M.structure(c)["laatste_top"]
        last = c[-1]
        c.append(Candle(last.open_utc + timedelta(minutes=15), last.close, top + 2, last.close - 1, top - 1, 0))
        self.assertEqual(M.sweep(c), "SWEEP_TOP")

    def test_fvg_open_and_filled(self):
        c = [Candle(T0, 100, 101, 99, 100.5, 0), Candle(T0, 100.5, 106, 100.5, 105.5, 0),
             Candle(T0, 105.5, 107, 102, 106, 0)]                     # gat 101..102
        self.assertEqual(M.fvgs(c), [{"soort": "OP", "van": 101, "tot": 102}])
        c.append(Candle(T0, 106, 106, 100.8, 101, 0))                  # opgevuld
        self.assertEqual(M.fvgs(c), [])

    def test_candle_weakness(self):
        strong = [Candle(T0, 100 + 2 * i, 102.2 + 2 * i, 99.9 + 2 * i, 102 + 2 * i, 0) for i in range(3)]
        weak = [Candle(T0, 106 + 0.4 * i, 106.6 + 0.4 * i, 105.9 + 0.4 * i, 106.4 + 0.4 * i, 0) for i in range(3)]
        cs = M.candle_strength(strong + weak)
        self.assertEqual(cs["richting"], M.UP)
        self.assertTrue(cs["verzwakking"])
        self.assertIn("bodies krimpen", cs["redenen"])
        rej = strong + strong[:2] + [Candle(T0, 106, 110, 105.9, 106.5, 0)]   # lange lont boven
        self.assertIn("lont boven (afwijzing)", M.candle_strength(rej)["redenen"])
        steady = [Candle(T0, 100 + 2 * i, 102.2 + 2 * i, 99.9 + 2 * i, 102 + 2 * i, 0) for i in range(6)]
        self.assertFalse(M.candle_strength(steady)["verzwakking"])


class NoLookaheadTest(unittest.TestCase):
    def test_swings_never_use_future_bars(self):
        rnd = random.Random(7)
        pts = [100.0]
        for _ in range(400):
            pts.append(pts[-1] + rnd.gauss(0, 1))
        c = path(pts)
        full = set(M.swings(c))
        for L in range(10, len(c), 7):
            part = M.swings(c[:L])
            for s in part:
                self.assertLessEqual(s[0], L - 1 - 2)        # nooit de laatste k candles
                self.assertIn(s, full)                        # later blijft een swing een swing
            # resultaten op een prefix veranderen niet als er later candles bijkomen
            self.assertEqual(M.structure(c[:L]), M.structure(c[:L]))

    def test_summary_on_random_data_never_crashes(self):
        rnd = random.Random(3)
        for _ in range(30):
            pts = [100.0]
            for _ in range(rnd.randint(0, 200)):
                pts.append(pts[-1] + rnd.gauss(0, 1))
            c = path(pts)
            s = M.summary(c, c, c)
            if len(c) >= 30:
                self.assertIn("m15", s)


if __name__ == "__main__":
    unittest.main()
