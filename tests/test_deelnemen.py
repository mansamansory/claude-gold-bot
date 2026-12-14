import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from core.telemetry import Telemetry, scrub
from data.db import Database
from tools import hub as H


def fill(db):
    db.event("INFO", "START", "mode=AUTO_DEMO login=62160924 server=X")
    db.event("WARNING", "SPREAD", "account 62160924 spread hoog")
    db.order_intent("CGB-W3-abcd1234", "SELL", 0.08, 3758.88, 3691.62)
    db.order_update("CGB-W3-abcd1234", "FILLED", 107079164, 3736.5)
    db.conn.execute("INSERT INTO trades(ticket, side, volume, price_open, price_close, profit, commission, swap, close_utc,"
                    " close_reason) VALUES(107079164,'SELL',0.08,3736.5,3691.62,359.0,-0.6,0,'2026-12-14T08:17:45','TP')")
    db.conn.commit()


class DeelnemenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "data").mkdir()
        self.db = Database(self.tmp / "data" / "bot.sqlite")
        fill(self.db)
        self.hub = H.Hub(self.tmp / "data" / "hub.sqlite")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H.make_handler(self.hub))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.db.conn.close()

    def cfg(self, enabled=True):
        return {"deelnemen": {"enabled": enabled, "hub_url": self.url}, "strategy": {"name": "G1W3_PLUS_R_V1"},
                "broker": {"name": "Pepperstone demo"}, "mode": "AUTO_DEMO", "risk": {"risk_per_trade_pct": 2.0}}

    def test_opt_in_default_off(self):
        t = Telemetry(self.cfg(enabled=False), self.db, self.tmp)
        self.assertFalse(t.enabled)
        self.assertEqual(t.step(), "")
        self.assertIn("AAN", t.command("/deelnemen aan"))
        self.assertTrue(t.enabled)
        t.command("/deelnemen uit")
        self.assertFalse(t.enabled)

    def test_privacy_and_upload_roundtrip(self):
        t = Telemetry(self.cfg(), self.db, self.tmp)
        head, _ = t.collect()
        blob = json.dumps(head)
        self.assertNotIn("62160924", blob)                  # geen accountnummer
        self.assertNotIn("359", blob)                       # geen bedragen
        self.assertNotIn("login=", blob)                    # START-regels niet
        tr = [r for r in head["records"] if r["soort"] == "bottrade"][0]["data"]
        self.assertEqual(tr["poot"], "W3")
        self.assertAlmostEqual(tr["resultaat_R"], 2.0, places=2)
        self.assertTrue(t.step(now_s=1).startswith("ok:"))
        self.assertTrue(t.step(now_s=2) == "")              # interval
        t.next_send = 0
        self.assertEqual(t.step(now_s=3), "ok:0")           # watermerk: niets dubbel
        rep = self.hub.report()
        self.assertIn(t.code, rep)
        self.assertIn("W3: n 1, gem +2.00R", rep)
        (self.tmp / "data" / "hub_release.json").write_text(json.dumps({"versie": "9.9.9", "notities": "test"}))
        self.db.event("WARNING", "X", "nieuw")
        t.next_send = 0
        self.assertTrue(t.step(now_s=4).startswith("update:9.9.9"))

    def test_hub_rejects_outsiders_and_bad_input(self):
        self.assertEqual(self.hub.upload({"code": "../../etc"})[0], 400)
        with mock.patch.object(H, "allowed_client", lambda ip: False):
            import urllib.error
            import urllib.request
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(self.url + "/api/versie", timeout=5)
            self.assertEqual(cm.exception.code, 403)

    def test_unreachable_hub_keeps_watermark(self):
        t = Telemetry(self.cfg(), self.db, self.tmp, poster=mock.Mock(side_effect=OSError("uit")))
        self.assertEqual(t.step(now_s=1), "niet bereikbaar")
        self.assertIsNone(self.db.get("deelnemen_wm"))

    def test_scrub(self):
        self.assertEqual(scrub("ticket 107079164 ok 12345"), "ticket # ok 12345")


if __name__ == "__main__":
    unittest.main()
