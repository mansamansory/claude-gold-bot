import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

from data.db import Database
from strategy.s1_observer import S1Observer
from tests.test_core import FakeTG
from tools import dashboard as dash


def make_db():
    p = Path(tempfile.mkdtemp()) / "bot.sqlite"
    db = Database(p)
    S1Observer(db, FakeTG())
    t = datetime(2026, 12, 4, 8, 23, 30, tzinfo=timezone.utc)
    db._x("INSERT INTO signals(ts_utc, action, reason, entry_ref, sl, tp) VALUES(?,?,?,?,?,?)",
          (t.isoformat(), "SELL", "sweep+CHoCH", 3646.29, 3653.92, 3627.21))
    db._x("INSERT INTO signals(ts_utc, action) VALUES(?, 'HOLD')", (t.isoformat(),))
    db._x("INSERT INTO s1_obs(day, entry_utc, ask, exit_utc, exit_bid, result_r) VALUES(?,?,?,?,?,?)",
          ("2026-12-04", "2026-12-03T23:30:00+00:00", 3733.25, "2026-12-04T01:59:00+00:00", 3730.0, -0.12))
    db.event("INFO", "STATUS", "VEROUDERD->OPEN")
    return p


def candles():
    t0 = datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
    return [(t0 + timedelta(minutes=15 * k), 3640 + k, 3642 + k, 3639 + k, 3641 + k) for k in range(60)]


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.src = dash.StaticSource({"M15": candles()},
                                     positions=[{"ticket": 1, "side": "BUY", "volume": 0.1, "open": 3650, "sl": 3640,
                                                 "tp": 3670, "profit": 5.0, "bot": False}],
                                     account={"equity": 3000, "balance": 3000, "currency": "USD", "demo": True})

    def test_candles_in_nl_time(self):
        c = dash.api_candles(self.src, "M15", 10)
        self.assertEqual(len(c), 10)
        first = dash.api_candles(self.src, "M15", 60)[0]["time"]
        self.assertEqual(first, int(datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc).timestamp()))   # 00:00 UTC = 01:00 NL

    def test_markers_on_candle(self):
        m = dash.api_markers(self.db, "M15", datetime(2026, 11, 1, tzinfo=timezone.utc))
        kinds = [x["kind"] for x in m]
        self.assertIn("signaal", kinds)
        self.assertEqual(kinds.count("s1"), 2)
        sell = next(x for x in m if x["kind"] == "signaal")
        self.assertEqual(sell["time"] % 900, 0)                 # op het begin van de M15-candle
        self.assertEqual(sell["shape"], "arrowDown")

    def test_status_and_auto_trade_blocked(self):
        s = dash.api_status(self.db, self.src)
        self.assertEqual(s["marktstatus"], "OPEN")
        self.assertFalse(s["auto_trade"]["beschikbaar"])
        self.assertEqual(s["signalen"][0]["actie"], "SELL")
        self.assertEqual(len(s["posities"]), 1)

    def test_http_read_only(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(self.src, self.db))
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            html = urllib.request.urlopen(base + "/").read().decode()
            self.assertIn("lightweight-charts", html)
            c = json.loads(urllib.request.urlopen(base + "/api/candles?tf=M15&n=5").read())
            self.assertEqual(len(c["candles"]), 5)
            self.assertEqual(len(c["sessies"]), 5)
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(urllib.request.Request(base + "/api/status", data=b"x", method="POST"))
            self.assertEqual(ctx.exception.code, 405)
        finally:
            srv.shutdown()

    def test_levels_and_next_moments(self):
        h1 = [(datetime(2026, 12, 3, tzinfo=timezone.utc) + timedelta(hours=k), 3600, 3600 + k, 3500 - k, 3600)
              for k in range(30)]
        src = dash.StaticSource({"H1": h1})
        lv = dash.api_levels(src)
        self.assertEqual(lv["h1_hoog"], 3600 + 28)              # laatste 24 AFGESLOTEN (zonder de lopende)
        self.assertEqual(lv["h1_laag"], 3500 - 28)
        nm = dash.next_moments(datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc))   # zondagavond
        self.assertIn("07-12-2026 00:30", nm[0])
        self.assertIn("11-12-2026 20:00", nm[1])

    def test_signal_outcome(self):
        t = datetime(2026, 12, 4, 8, 15, tzinfo=timezone.utc)
        down = [(t, 3646, 3647, 3630, 3631)]
        self.assertTrue(dash.signal_outcome("SELL", 3646.29, 3653.92, 3627.21, down).startswith("nog open"))
        hit_sl = down + [(t, 3631, 3655, 3630, 3654)]
        self.assertEqual(dash.signal_outcome("SELL", 3646.29, 3653.92, 3627.21, hit_sl), "SL geraakt (−1 R)")
        hit_tp = [(t, 3646, 3647, 3620, 3625)]
        self.assertIn("TP geraakt (+2.5 R)", dash.signal_outcome("SELL", 3646.29, 3653.92, 3627.21, hit_tp))
        self.assertEqual(dash.signal_outcome("BUY", 0, 0, 0, []), "loopt nog / geen data")

    def test_status_signal_has_outcome(self):
        s = dash.api_status(self.db, self.src)
        self.assertIn("afloop", s["signalen"][0])
        self.assertIn("nl_ts", s["signalen"][0])

    def test_day_and_equity(self):
        d1 = [(datetime(2026, 12, 3, tzinfo=timezone.utc), 1, 2, 0.5, 1.5),
              (datetime(2026, 12, 4, tzinfo=timezone.utc), 3640, 3680, 3620, 3660)]
        src = dash.StaticSource({"D1": d1})
        d = dash.api_day(src)
        self.assertEqual((d["open"], d["hoog"], d["laag"]), (3640, 3680, 3620))
        self.assertAlmostEqual(d["verschil"], 20)
        src.deals = [(datetime(2026, 12, 2, 6, 25, tzinfo=timezone.utc), 340.89),
                     (datetime(2026, 12, 2, 6, 29, tzinfo=timezone.utc), 349.28)]
        eq = dash.api_equity(src)
        self.assertEqual(eq[-1]["value"], 690.17)

    def test_phone_gets_mobile_page(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(self.src, self.db))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            rq = urllib.request.Request(base + "/", headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)"})
            self.assertIn("<nav>", urllib.request.urlopen(rq).read().decode())
            # eigenaar 21-12-2026: pc krijgt dezelfde app; de oude desktop alleen via ?oud=1
            self.assertIn("<nav>", urllib.request.urlopen(base + "/").read().decode())
            rq = urllib.request.Request(base + "/?oud=1", headers={"User-Agent": "iPhone"})
            self.assertNotIn("<nav>", urllib.request.urlopen(rq).read().decode())
            self.assertIn("standalone", urllib.request.urlopen(base + "/manifest.json").read().decode())
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
