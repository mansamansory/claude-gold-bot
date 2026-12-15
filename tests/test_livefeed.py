"""Live koersstroom (eigenaar 15-12-2026 20:37): elke tick in ms, lopende candles, actuele trend, omslag → AI."""
import json
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from core.livefeed import LiveFeed, flip
from core.models import Candle

T0 = datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc)
MS0 = int(T0.timestamp() * 1000)


def m5_series(n=60, start=4000.0, step=0.0, rng=2.0):
    out = []
    for i in range(n):
        t = T0 - timedelta(minutes=5 * (n - i))
        c = start + step * i
        out.append(Candle(t, c, c + rng / 2, c - rng / 2, c, 0))
    return out


class LiveFeedTest(unittest.TestCase):
    def test_every_tick_once_ms_order(self):
        f = LiveFeed()
        ticks = [(MS0 + i * 137, 4000 + i * 0.01, 4000.2 + i * 0.01, 10_000 + i * 137) for i in range(50)]
        self.assertEqual(f.ingest(ticks), 50)
        self.assertEqual(f.ingest(ticks[-10:]), 0)                  # dubbel → niet nog eens
        self.assertEqual(f.last()[0], MS0 + 49 * 137)                # milliseconde-precisie behouden

    def test_forming_candle_from_ticks(self):
        f = LiveFeed()
        px = [4000, 4003, 3998, 4001]
        f.ingest([(MS0 + 10_000 * i, p, p + .2, 1 + i) for i, p in enumerate(px)])
        h1 = f.forming("H1")
        self.assertEqual((h1["open"], h1["high"], h1["low"], h1["close"], h1["ticks"]), (4000, 4003, 3998, 4001, 4))
        self.assertTrue(h1["loopt_nog"])

    def test_trend_up_and_fallback_to_m5(self):
        f = LiveFeed()
        # 20 minuten ticks, koers loopt van 4000 naar 4010
        f.ingest([(MS0 + s * 1000, 4000 + s / 120, 4000.2 + s / 120, 1 + s) for s in range(0, 1200, 2)])
        tr = f.trend(m5_series(start=3990, step=0.0))
        self.assertEqual(tr["horizon"]["15m"]["richting"], "OP")
        self.assertEqual(tr["kort"], "OP")
        self.assertIn("4u", tr["horizon"])                            # ouder dan de ticks → uit M5-candles
        self.assertTrue(tr["laatste_tick_utc"].endswith("+00:00"))

    def test_flip(self):
        self.assertIsNone(flip({"kort": "OP"}, {"kort": "OP"}))
        self.assertIn("NEER → OP", flip({"kort": "NEER"}, {"kort": "OP"}))
        self.assertIsNone(flip({"kort": "ONBEKEND"}, {"kort": "OP"}))

    def test_trim_keeps_recent(self):
        f = LiveFeed()
        f.ingest([(MS0 + s * 1000, 4000, 4000.2, 1 + s) for s in range(0, 6 * 3600, 10)])
        self.assertLessEqual(f.last()[0] - f._t[0], (4 * 3600 + 600 + 1800) * 1000)


class AdapterTicksTest(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("MetaTrader5")
        for k in ("TIMEFRAME_M1", "TIMEFRAME_M5", "TIMEFRAME_M15", "TIMEFRAME_H1", "TIMEFRAME_H4", "TIMEFRAME_D1"):
            setattr(fake, k, k)
        fake.COPY_TICKS_INFO = 2
        self.fake = fake
        sys.modules["MetaTrader5"] = fake
        self.addCleanup(sys.modules.pop, "MetaTrader5", None)
        from mt5.mt5_adapter import MT5Adapter
        self.a = MT5Adapter({}, {"symbol": "XAUUSD", "max_deviation_points": 20})
        self.a.clock._verified = 7200                               # server = UTC + 2 uur
        self.now_src = MS0 + 7_200_000
        dt = np.dtype([("time_msc", "i8"), ("bid", "f8"), ("ask", "f8")])
        self.arr = np.array([(self.now_src - 3000 + i * 500, 4000 + i, 4000.2 + i) for i in range(7)], dtype=dt)
        fake.symbol_info_tick = lambda s: SimpleNamespace(time_msc=self.now_src)
        fake.copy_ticks_from = lambda s, frm, n, fl: self.arr

    def test_ms_to_utc(self):
        got = self.a.ticks_since(self.now_src - 1500)
        self.assertEqual(len(got), 3)                                  # alleen na src_msc
        self.assertEqual(got[0][0], MS0 - 1000)                        # server-ms → UTC-ms
        self.assertEqual(got[-1][3], self.now_src)

    def test_not_connecting_returns_none(self):
        self.arr = self.arr[:2]                                        # eindigt > 10 s vóór de actuele tick?
        self.arr["time_msc"] -= 60_000
        self.assertIsNone(self.a.ticks_since(0))


class EngineDashboardTest(unittest.TestCase):
    def test_engine_stores_live_trend_and_triggers_ai(self):
        from tests.test_core import make_engine
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        e = make_engine()[0]
        calls = []
        e.ai = SimpleNamespace(trend_trigger=lambda now, txt: calls.append(txt))
        e._candles_cached = lambda tf, n, now: m5_series(start=4000)
        e.live.ingest([(MS0 + s * 1000, 4000 - s / 60, 4000.2 - s / 60, 1 + s) for s in range(0, 900, 3)])
        e._live_prev = {"kort": "OP"}
        e.broker.ticks_since = lambda msc: []
        e._live_step(T0, None)
        lt = e.db.get("live_trend")
        self.assertEqual(lt["kort"], "NEER")
        self.assertIn("H1", lt["lopend"])
        self.assertEqual(len(calls), 1)

    def test_dashboard_live_trend_ms(self):
        import sqlite3
        from tools.dashboard import live_trend
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT)")
        c.execute("INSERT INTO state VALUES('live_trend', ?)",
                  (json.dumps({"laatste_tick_utc": "2026-12-15T19:00:01.234+00:00", "horizon": {}}),))
        lt = live_trend(c)
        self.assertEqual(lt["laatste_tick_nl"], "20:00:01.234")

    def test_snapshot_has_live(self):
        from strategy.ai_trader import build_snapshot
        from data.db import Database
        from strategy.ai_trader import AITrader
        from tests.test_core import FakeTG
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Database(Path(tmp.name) / "t.sqlite")
        AITrader({"enabled": False}, db, FakeTG(), None, post=lambda b: {})
        f = LiveFeed()
        f.ingest([(MS0 + s * 1000, 4000, 4000.2, 1 + s) for s in range(0, 600, 5)])
        snap = build_snapshot(T0, SimpleNamespace(bid=4000, ask=4000.2), [], [], [], {}, db, m5=m5_series(), live=f)
        self.assertIn("horizon", snap["actuele_trend"])
        self.assertTrue(snap["lopende_candles"]["M15"]["loopt_nog"])


if __name__ == "__main__":
    unittest.main()
