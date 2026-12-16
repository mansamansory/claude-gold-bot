"""Handmatig handelen vanuit het dashboard (eigenaar 16-12-2026 18:31): verzoek → engine met vaste controles."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from core import market
from core.engine import Engine
from core.models import OrderResult, Position
from tools import dashboard as dash
from tools.dashboard_auth import Auth, make_hash


class FakeBroker:
    def __init__(self):
        self.orders, self.closed = [], []
        self.pos = [Position(77, "BUY", 0.02, 3600.0, 3590.0, 3620.0, 0, "", 1.0)]

    def check_margin(self, side, lot):
        return True, "ok"

    def market_order(self, side, lot, sl, tp, magic, comment):
        self.orders.append((side, lot, sl, tp, magic, comment))
        return OrderResult(True, "FILLED", 900, 3600.5, lot, 10009, "done", position=901)

    def positions(self, magic):
        return []

    def manual_positions(self, magic):
        return self.pos

    def close_position(self, pos, comment):
        self.closed.append((pos.ticket, comment))
        return OrderResult(True, "FILLED", pos.ticket, 3601.0, pos.volume)


def eng(demo=True, status=market.OPEN):
    return SimpleNamespace(is_demo=demo, status=status, broker=FakeBroker(), magic=424242)


NOW = datetime(2026, 12, 16, 17, 40, tzinfo=timezone.utc)
TICK = SimpleNamespace(bid=3600.0, ask=3600.3)


def req(**kw):
    return {"soort": "open", "side": "BUY", "lot": 0.02, "sl_usd": 10, "tp_usd": 15, "ts_utc": NOW.isoformat(), **kw}


class EngineChecks(unittest.TestCase):
    def run1(self, e, r):
        return Engine._dash_order_one(e, r, NOW, TICK, {})

    def test_open_buy(self):
        e = eng()
        r = self.run1(e, req())
        self.assertTrue(r["ok"], r)
        self.assertEqual(e.broker.orders, [("BUY", 0.02, 3590.3, 3615.3, 0, "CGB-HAND-dash")])   # magic 0 = handmatig

    def test_sell_levels_and_no_tp(self):
        e = eng()
        self.assertTrue(self.run1(e, req(side="SELL", tp_usd=0))["ok"])
        self.assertEqual(e.broker.orders[0][:4], ("SELL", 0.02, 3610.0, 0.0))

    def test_refusals(self):
        cases = [(eng(demo=False), req(), "demo"), (eng(status=market.CLOSED), req(), "markt"),
                 (eng(), req(lot=0.5), "lot"), (eng(), req(sl_usd=0), "stop-loss"),
                 (eng(), req(ts_utc=(NOW - timedelta(seconds=60)).isoformat()), "te oud"),
                 (eng(), req(side="HOLD"), "richting")]
        for e, r, word in cases:
            out = self.run1(e, r)
            self.assertFalse(out["ok"], word)
            self.assertIn(word, out["detail"])
            self.assertEqual(e.broker.orders, [])

    def test_close(self):
        e = eng()
        out = self.run1(e, {"soort": "sluit", "ticket": 77, "ts_utc": NOW.isoformat()})
        self.assertTrue(out["ok"])
        self.assertEqual(e.broker.closed, [(77, "CGB-HAND-sluit")])
        self.assertFalse(self.run1(e, {"soort": "sluit", "ticket": 5, "ts_utc": NOW.isoformat()})["ok"])


class DashboardEndpoint(unittest.TestCase):
    def test_post_needs_header_and_login(self):
        from tests.test_dashboard import candles, make_db
        db = make_db()
        src = dash.StaticSource({"M15": candles()})
        auth = Auth(make_hash("juist-wachtwoord"))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), dash.make_handler(src, db, auth, owner_check=lambda ip: True))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def post(body, hdr):
            return urllib.request.urlopen(urllib.request.Request(base + "/api/handel", data=json.dumps(body).encode(),
                                                                 headers=hdr))
        try:
            with self.assertRaises(urllib.error.HTTPError) as e:
                post(req(), {})
            self.assertEqual(e.exception.code, 403)                                  # zonder X-CGB
            with self.assertRaises(urllib.error.HTTPError) as e:
                post(req(), {"X-CGB": "1", "X-Forwarded-For": "100.70.0.9"})
            self.assertEqual(e.exception.code, 401)                                  # telefoon zonder sessie
            rid = json.loads(post({"soort": "open", "side": "SELL", "lot": 0.01, "sl_usd": 8}, {"X-CGB": "1"}).read())["id"]
            f = Path(db).parent / "handel" / f"verzoek_{rid}.json"
            self.assertEqual(json.loads(f.read_text())["side"], "SELL")
            self.assertEqual(json.loads(urllib.request.urlopen(base + f"/api/handel/resultaat?id={rid}").read())["status"], "wacht")
        finally:
            srv.shutdown()

    def test_verzoek_validation(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(dash.handel_verzoek(Path(d), {"soort": "open", "side": "X"}))
            self.assertIsNone(dash.handel_verzoek(Path(d), {"soort": "kapot"}))
            self.assertTrue(dash.handel_verzoek(Path(d), {"soort": "sluit", "ticket": "12"}))
