import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from data.db import Database
from tools import dashboard as d


class DashboardBotInfoTest(unittest.TestCase):
    def test_next_g1w3(self):
        now = datetime(2026, 12, 13, 19, 40, tzinfo=timezone.utc)        # zondag 14:40 NY
        n = d.next_g1w3(now)
        self.assertEqual(n["w3"]["nl"], "14-12-2026 00:31")
        self.assertEqual(n["g1"]["nl"], "18-12-2026 20:00")
        self.assertLess(n["w3"]["ts"], n["g1"]["ts"])

    def test_bot_info(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); (root / "config").mkdir(); (root / "data").mkdir()
            (root / "config" / "settings.json").write_text(json.dumps(
                {"mode": "AUTO_DEMO", "strategy": {"name": "WEEKEND_G1_W3_V1"}}))
            (root / "data" / "watchdog_state.json").write_text("{}")
            db = Database(root / "data" / "bot.db")
            db.event("INFO", "START", "x")
            db.set("leren_rem_W3", True)
            db.conn.execute("CREATE TABLE g1w3_shadow (leg TEXT, variant TEXT, key TEXT, entry_utc TEXT, entry REAL,"
                            " exit_utc TEXT, exit REAL, result_r REAL, note TEXT)")
            db.conn.execute("INSERT INTO g1w3_shadow VALUES('G1','G1_basis','k','',1,'',1,0.5,'')")
            db.conn.commit()
            info = d.bot_info(root / "data" / "bot.db", db.conn)
            self.assertEqual(info["modus"], "AUTO_DEMO")
            self.assertTrue(info["auto"] and info["online"])
            self.assertEqual(info["waakhond"], "actief")
            self.assertEqual(info["leerlus"][0]["n"], 1)
            self.assertEqual(info["rem"], {"G1": False, "W3": True, "R": False, "AI": False, "AIB": False})
            self.assertEqual(info["regime"]["H1"]["stand"], "onbekend")
            db.set("mode_override", "SIGNAL_ONLY")
            info = d.bot_info(root / "data" / "bot.db", db.conn)
            self.assertEqual(info["modus"], "SIGNAL_ONLY")
            self.assertFalse(info["auto"])
            db.conn.close()


if __name__ == "__main__":
    unittest.main()
