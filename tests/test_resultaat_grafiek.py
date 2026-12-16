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


class OnderhoudTest(unittest.TestCase):
    """Eigenaar 16-12-2026: tijdens onderhoud is de app (en inloggen) geblokkeerd."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def test_flag_states(self):
        import json, os, time
        from tools.dashboard import maintenance
        self.assertIsNone(maintenance(self.d))
        f = self.d / "ONDERHOUD"
        f.write_text(json.dumps({"aan": True, "reden": "update"}), encoding="utf-8")
        self.assertEqual(maintenance(self.d)["reden"], "update")
        f.write_text(json.dumps({"aan": False}), encoding="utf-8")
        self.assertIsNone(maintenance(self.d))
        f.write_text("{}", encoding="utf-8")
        old = time.time() - 4 * 3600
        os.utime(f, (old, old))
        self.assertIsNone(maintenance(self.d))                 # vergeten vlag vervalt

    def test_handler_blocks_pages_api_and_login(self):
        import io, json
        from tools.dashboard import make_handler
        (self.d / "ONDERHOUD").write_text(json.dumps({"aan": True, "reden": "nieuwe versie"}), encoding="utf-8")
        H = make_handler(None, self.d / "bot.sqlite")
        sent = []

        def run(method, path, ip="100.64.1.2"):
            h = H.__new__(H)
            h.path, h.client_address, h.headers = path, (ip, 1), {}
            h.rfile, h.wfile = io.BytesIO(b""), io.BytesIO()
            h._send = lambda code, body, ctype, extra=None: sent.append((code, body))
            getattr(h, "do_" + method)()
            return sent[-1]

        code, body = run("GET", "/")
        self.assertEqual(code, 503)
        self.assertIn("Onderhoud", body)
        self.assertEqual(run("GET", "/api/status")[0], 503)
        self.assertEqual(run("POST", "/login")[0], 503)


class AiNotesTest(unittest.TestCase):
    """Eigenaar 16-12 16:46: de AI zet zijn eigen aantekeningen in de grafiek."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from data.db import Database
        from strategy.ai_learning import ensure_schema
        from strategy.ai_trader import AITrader
        from tests.test_core import FakeTG
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "bot.sqlite"
        self.db = Database(self.path)
        AITrader({"enabled": False}, self.db, FakeTG(), None, post=lambda b: {})
        ensure_schema(self.db.conn)
        now = datetime.now(timezone.utc)
        ins = ("INSERT INTO ai_decisions(ts_utc, actie, status, vertrouwen, notitie, reden, prijs, voorstel, sl_v, tp_v) "
               "VALUES(?,?,?,?,?,?,?,?,?,?)")
        self.db._x(ins, ((now - timedelta(minutes=30)).isoformat(), "SELL", "instap", 0.8, "breuk omlaag; wacht op doel",
                         "x", 4000.0, "SELL", 20.0, 30.0))
        self.db._x(ins, ((now - timedelta(minutes=10)).isoformat(), "NIETS", "niets", 0.4, "geen structuur", "y", 3995.0,
                         "BUY", 20.0, 30.0))

    def test_markers_and_plan(self):
        import sqlite3
        from tools.dashboard import ai_notes, api_markers
        m = [x for x in api_markers(self.path, "M15", None) if x["kind"] == "ai"]
        self.assertTrue(any(x["text"].startswith("AI SELL 0.8 · breuk") and x["shape"] == "arrowDown" for x in m))
        self.assertTrue(any(x["text"] == "geen structuur" for x in m))
        notes, plan = ai_notes(sqlite3.connect(self.path))
        self.assertEqual(notes[0]["notitie"], "geen structuur")
        self.assertEqual((plan["richting"], plan["sl"], plan["tp"]), ("BUY", 3975.0, 4025.0))

    def test_ai_stores_note(self):
        from strategy.ai_trader import DECISION_SCHEMA
        self.assertIn("notitie", DECISION_SCHEMA["required"])
