import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.models import BUY, Position
from data.db import Database
from mt5.sim_adapter import SimBroker
from strategy.manual_learning import ManualTracker, session
from tests.test_core import FakeTG

UTC = timezone.utc


class ManualTrackerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db, self.tg = Database(self.tmp / "m.db"), FakeTG()
        self.draw = self.tmp / "teken.json"
        self.draw.write_text(json.dumps({"symbool": "XAUUSD", "objecten": [
            {"naam": "steun", "type": "horizontale_lijn", "prijs1": 1995.0, "prijs2": 0, "tekst": "steun"},
            {"naam": "weerstand", "type": "horizontale_lijn", "prijs1": 2030.0, "prijs2": 0, "tekst": ""}]}))
        self.m = ManualTracker(self.db, self.tg, {"drawings_file": str(self.draw)})
        self.b = SimBroker()
        self.b.set_tick(2000.0, 2000.2)
        self.db.set("regime_H1", {"regime": 1, "sinds": "2026-12-14T07:00:00+00:00"})

    def tearDown(self):
        self.db.conn.close()

    def test_full_cycle_read_only(self):
        now = datetime(2026, 12, 15, 14, 0, tzinfo=UTC)          # 09:00 NY
        self.b._pos[5] = Position(5, BUY, 0.05, 2000.0, 1990.0, 2020.0, 0, "dip koop", 0.0, now)
        self.b._pos[6] = Position(6, BUY, 0.08, 2000.0, 1990.0, 2020.0, 777, "CGB-R-x", 0.0, now)  # bot: negeren
        self.m.step(now, self.b, 777, {"spread": 0.2})
        rows = self.db.conn.execute("SELECT ticket, comment, context FROM manual_trades").fetchall()
        self.assertEqual([r[0] for r in rows], [5])
        ctx = json.loads(rows[0][2])
        self.assertEqual(ctx["trend_uur"], "BULLISH")
        self.assertEqual(ctx["sessie"], "Londen+NY")
        self.assertEqual(ctx["dichtstbijzijnde_tekeningen"][0][0], -5.0)
        self.assertIn("Handmatige trade gezien", self.tg.sent[-1])
        self.assertIn("Gekoppeld", self.m.attach_note("koop op steunlijn", now + timedelta(minutes=2)))
        self.m.step(now, self.b, 777, {})                           # geen dubbele registratie
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM manual_trades").fetchone()[0], 1)
        self.b.sim_close(5, 2020.0, "TP")
        self.m.step(now + timedelta(hours=1), self.b, 777, {})
        r = self.db.conn.execute("SELECT profit, reason, note FROM manual_trades WHERE ticket=5").fetchone()
        self.assertAlmostEqual(r[0], 100.0)
        self.assertEqual(r[1], "TP")
        self.assertEqual(r[2], "koop op steunlijn")
        self.assertIn("+2.00R", self.tg.sent[-1])
        rep = self.m.report()
        self.assertIn("mee met uurtrend", rep)
        self.assertIn("te weinig", rep)
        self.assertIn(6, self.b._pos)                               # bottrade onaangeroerd
        self.assertEqual(self.b.sent_orders, [])                    # nooit orders

    def test_missing_drawings_and_sessions(self):
        self.draw.unlink()
        self.assertIn("draait niet", self.m.read_drawings()["status"])
        self.assertEqual(session(5), "Londen")
        self.assertEqual(session(20), "Azië")


if __name__ == "__main__":
    unittest.main()
