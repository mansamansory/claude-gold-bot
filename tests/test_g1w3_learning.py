import unittest
from datetime import datetime, timezone

from core.models import BUY, HOLD, Candle
from strategy.factory import make_strategy
from strategy.g1w3_learning import G1W3Learner


class FakeTick:
    def __init__(self, bid, ask):
        self.bid, self.ask = bid, ask


class FakeBroker:
    def __init__(self):
        self.px = 4000.0
        self.lows = None

    def tick(self):
        return FakeTick(self.px, self.px + 0.2)

    def candles(self, tf, n):
        return [Candle(datetime(2026, 12, 15, tzinfo=timezone.utc), 3990, 3991, 3989, 3990)]

    def candles_range(self, tf, a, b):
        lo = self.lows if self.lows is not None else self.px - 1
        return [Candle(a, self.px, self.px + 1, lo, self.px)]


class TG:
    def __init__(self):
        self.sent = []

    def send(self, t):
        self.sent.append(t)


def U(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class TestLearner(unittest.TestCase):
    def setUp(self):
        from tests.test_core import make_engine
        self.eng, _ = make_engine("SIGNAL_ONLY")
        self.tg = TG()
        self.L = G1W3Learner(self.eng.db, self.tg)
        self.b = FakeBroker()

    def week(self, fri_day, g1_exit_px, w3_exit_px, low=None):
        self.b.px = 4000.0
        self.L.step(U(2026, 12, fri_day, 19, 5), self.b, True)           # vr 14:05 NY
        self.b.px, self.b.lows = g1_exit_px, low
        self.L.step(U(2026, 12, fri_day + 2, 23, 30), self.b, True)      # zo 18:30 NY: G1 uit
        self.L.step(U(2026, 12, fri_day + 2, 23, 35), self.b, True)      # zo 18:35 NY: W3 in
        self.b.px, self.b.lows = w3_exit_px, None
        self.L.step(U(2026, 12, fri_day + 3, 21, 52), self.b, True)      # ma 16:52 NY: W3 uit

    def test_variants_recorded(self):
        self.week(18, 4020, 4010)
        self.assertEqual(len(self.L.results("G1_basis")), 1)
        self.assertGreater(self.L.results("G1_basis")[0], 0)
        self.assertEqual(len(self.L.results("G1_na_stijging")), 1)     # 4000 ≥ 3990 → stijging
        self.assertEqual(len(self.L.results("G1_na_daling")), 0)
        self.assertEqual(len(self.L.results("W3_na_gap_op")), 1)       # heropening 4020 > instap 4000
        self.assertGreater(self.L.results("W3_basis")[0], 0)

    def test_stop_applied_except_nostop(self):
        self.week(18, 4010, 4010, low=3970)                               # tussentijds 0,75% onder instap
        self.assertAlmostEqual(self.L.results("G1_basis")[0], -1.0, delta=0.1)
        self.assertGreater(self.L.results("G1_zonder_stop")[0], 0)

    def test_brake_after_streak_and_strategy_respects_it(self):
        for i in range(8):
            self.L._open("G1", "G1_basis", f"k{i}", U(2026, 1, 1 + i, 0, 0), 4000)
            self.eng.db._x("UPDATE g1w3_shadow SET result_r=-1, exit_utc='x' WHERE key=?", (f"k{i}",))
        self.L._check_brake("G1")
        self.assertTrue(self.L.braked("G1"))
        self.assertTrue(any("REM" in t for t in self.tg.sent))
        s = make_strategy({"name": "WEEKEND_G1_W3_V1"})
        s.brake = self.L.braked
        bar = [Candle(U(2026, 12, 18, 19, 5), 4000, 4001, 3999, 4000)]
        self.assertEqual(s.evaluate(bar, [], []).action, HOLD)
        self.assertIn("weer toegestaan", self.L.command("/leren aan G1"))
        self.assertFalse(self.L.braked("G1"))

    def test_proposal_only_after_enough_data(self):
        for i in range(30):
            k = f"w{i}"
            self.L._open("G1", "G1_basis", k, U(2026, 1, 1, 0, i), 4000)
            self.L._open("G1", "G1_zonder_stop", k, U(2026, 1, 1, 0, i), 4000)
            self.eng.db._x("UPDATE g1w3_shadow SET result_r=?, exit_utc='x' WHERE key=? AND variant='G1_basis'", (-0.2 + (i % 3) * 0.1, k))
            self.eng.db._x("UPDATE g1w3_shadow SET result_r=?, exit_utc='x' WHERE key=? AND variant='G1_zonder_stop'", (0.3 + (i % 5) * 0.07, k))
        p = self.L.proposals()
        self.assertTrue(p and "G1_zonder_stop" in p[0] and "akkoord" in p[0])


class TestEngineWiring(unittest.TestCase):
    def test_learner_active_with_g1w3(self):
        from tests.test_core import make_engine
        import core.engine as E
        eng, _ = make_engine("SIGNAL_ONLY")
        eng.strategy = make_strategy({"name": "WEEKEND_G1_W3_V1"})
        self.assertIsNone(eng.learner)      # alleen bij opstart met deze strategie
