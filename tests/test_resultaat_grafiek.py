"""Eigenaar 16-12-2026: grafiek met winst en verlies vanaf het begin (per trade + opgeteld)."""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from tools.dashboard import api_resultaat

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


class ResultaatTest(unittest.TestCase):
    def src(self):
        deals = [(T0, 55.5, "AI"), (T0, -37.0, "AI"), (T0 + timedelta(hours=1), -20.0, "handmatig"),
                 (T0 + timedelta(days=1), 12.0, "DAG")]
        return SimpleNamespace(deal_history_full=lambda: deals)

    def test_all(self):
        d = api_resultaat(self.src())
        self.assertEqual([p["cum"] for p in d["punten"]], [55.5, 18.5, -1.5, 10.5])
        self.assertEqual((d["n_winst"], d["n_verlies"], d["totaal"]), (2, 2, 10.5))
        times = [p["time"] for p in d["punten"]]
        self.assertEqual(times, sorted(set(times)))            # oplopend en uniek (grafiekeis)
        self.assertEqual(d["poten"], ["AI", "DAG", "handmatig"])

    def test_filters(self):
        self.assertEqual(api_resultaat(self.src(), "bot")["totaal"], 30.5)
        self.assertEqual(api_resultaat(self.src(), "DAG")["totaal"], 12.0)
        self.assertEqual(api_resultaat(self.src(), "handmatig")["totaal"], -20.0)

    def test_broken_source(self):
        bad = SimpleNamespace(deal_history_full=lambda: (_ for _ in ()).throw(RuntimeError("mt5")))
        self.assertEqual(api_resultaat(bad)["punten"], [])


if __name__ == "__main__":
    unittest.main()


class SequentialTest(unittest.TestCase):
    def test_strong_edge_proven(self):
        from core.evidence import sequential
        rs = [2.0, -1.0, 2.0, 2.0, -1.0] * 30                 # gem +0,8 R
        self.assertEqual(sequential(rs)["status"], "BEWEZEN POSITIEF")

    def test_no_edge_detected(self):
        from core.evidence import sequential
        rs = [1.0, -1.0] * 600                                # gem 0, 1.200 trades
        d = sequential(rs)
        self.assertEqual(d["status"], "GEEN BRUIKBARE VOORSPRONG")
        self.assertLess(d["interval"][0], 0)

    def test_small_sample_runs(self):
        from core.evidence import sequential
        self.assertEqual(sequential([2.0, 2.0, -1.0])["status"], "LOOPT")
        self.assertEqual(sequential([])["status"], "LOOPT")
