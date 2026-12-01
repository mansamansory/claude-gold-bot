import unittest
from datetime import timedelta

from core.models import Candle
from strategy import ai_observer
from tests.test_s1_observer import ENTRY, h1_candles, setup


def d1_series(n=400):
    out = []
    for i in range(n, 0, -1):
        t = ENTRY - timedelta(days=i, hours=1, minutes=30)        # 22:00 UTC = 00:00 server
        px = 3000 + (n - i) * 2 + (i % 7)
        out.append(Candle(t, px, px + 15, px - 15, px + 3))
    return [c for c in out if ai_observer.srv_date(c.open_utc).weekday() < 5]


def h4_series(days=6):
    out = []
    start = ENTRY - timedelta(days=days, hours=1, minutes=30)
    for k in range(days * 6):
        t = start + timedelta(hours=4 * k)
        out.append(Candle(t, 3500 + k, 3505 + k, 3495 + k, 3502 + k))
    return [c for c in out if c.open_utc + timedelta(hours=4) <= ENTRY]


class AiObserverTests(unittest.TestCase):
    def test_pure_python_matches_sklearn_reference(self):
        spec = ai_observer.load()
        self.assertIsNotNone(spec, "models/s1_ai_filter.json ontbreekt")
        for ref in spec["referentie"]:
            self.assertAlmostEqual(ai_observer.predict(spec, ref["x"]), ref["p"], places=9)
        self.assertIn("OBSERVATIE", spec["status"])

    def test_features_need_history(self):
        self.assertIsNone(ai_observer.features(d1_series(50), h4_series(), ENTRY))
        f = ai_observer.features(d1_series(), h4_series(), ENTRY)
        self.assertEqual(set(f), set(ai_observer.load()["kenmerken"]))
        self.assertEqual(f["weekday"], 0)                           # maandag 30-11-2026

    def test_s1_logs_ai_advice_without_orders(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_candles("D1", d1_series())
        b.set_candles("H4", h4_series())
        b.set_tick(3650.0, 3650.2)
        obs.step(ENTRY, b, True)
        p, flag = db.conn.execute("SELECT ai_p, ai_meedoen FROM s1_obs").fetchone()
        self.assertTrue(0 < p < 1)
        self.assertIn(flag, (0, 1))
        self.assertIn("AI-filter (observatie, beslist niets)", tg.sent[0])
        self.assertEqual(b.sent_orders, [])
        b.set_tick(3660.0, 3660.2)
        obs.step(ENTRY + timedelta(minutes=149), b, True)
        self.assertIn("AI-filter (observatie):", obs.report())

    def test_ai_error_never_blocks_s1(self):
        obs, b, db, tg = setup()
        b.set_candles("H1", h1_candles(ENTRY))
        b.set_tick(3650.0, 3650.2)
        orig = b.candles

        def broken(tf, n):
            if tf == "H4":
                raise RuntimeError("kapot")
            return orig(tf, n)
        b.candles = broken
        obs.step(ENTRY, b, True)
        self.assertEqual(sum("Zou nu KOPEN" in m for m in tg.sent), 1)
        self.assertIsNone(db.conn.execute("SELECT ai_p FROM s1_obs").fetchone()[0])
        self.assertTrue(db.conn.execute("SELECT 1 FROM events WHERE kind='AI_OBS_FOUT'").fetchone()
                        if db.conn.execute("PRAGMA table_info(events)").fetchall() else True)


if __name__ == "__main__":
    unittest.main()
