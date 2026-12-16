"""AI-aantekeningen in MT5 (eigenaar 16-12): bestand voor de indicator + plaatsen van de indicator."""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import mt5_notities as mn


def _db():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE ai_decisions(id INTEGER PRIMARY KEY, ts_utc TEXT, actie TEXT, status TEXT, vertrouwen REAL,"
              " notitie TEXT, reden TEXT, prijs REAL, voorstel TEXT, sl_v REAL, tp_v REAL)")
    return c


class BuildTest(unittest.TestCase):
    def test_lines(self):
        c, now = _db(), datetime(2026, 12, 16, 16, 0, tzinfo=timezone.utc)
        ins = "INSERT INTO ai_decisions(ts_utc,actie,status,vertrouwen,notitie,reden,prijs,voorstel,sl_v,tp_v) VALUES(?,?,?,?,?,?,?,?,?,?)"
        c.execute(ins, ((now - timedelta(minutes=50)).isoformat(), "SELL", "instap", 0.8, "breuk\tomlaag", "x", 4000, "SELL", 20, 30))
        c.execute(ins, ((now - timedelta(minutes=20)).isoformat(), "NIETS", "niets", 0.4, "", "geen structuur", 3990, "BUY", 10, 20))
        c.execute(ins, ((now - timedelta(minutes=10)).isoformat(), "NIETS", "niets", 0.4, "wacht", "y", 3995, None, None, None))
        lines = mn.build_lines(c, lambda t: 7200, now)
        self.assertEqual(lines[0], "H\t17:00")
        m = [l.split("\t") for l in lines if l.startswith("M")]
        se = int((now - timedelta(minutes=50)).timestamp()) + 7200
        self.assertEqual(m[0], ["M", str(se), "SELL", "instap", "0.80", "4000.00", "breuk omlaag"])
        self.assertEqual(len([x for x in m if x[2] == "NIETS"]), 1)          # max 1 'niets' per uur
        p = [l for l in lines if l.startswith("P")][0].split("\t")
        self.assertEqual(p[2:6], ["BUY", "3990.00", "3980.00", "4010.00"])
        n = [l for l in lines if l.startswith("N")]
        self.assertEqual(n[0], "N\t16:50\tNIETS: wacht")

    def test_unknown_offset_skips(self):
        c, now = _db(), datetime.now(timezone.utc)
        c.execute("INSERT INTO ai_decisions(ts_utc,actie,status,prijs) VALUES(?,?,?,?)", (now.isoformat(), "BUY", "instap", 1.0))
        self.assertFalse([l for l in mn.build_lines(c, lambda t: None, now) if l.startswith("M")])

    def test_install_and_write(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(mn.install_indicator(d), "geplaatst")
            self.assertEqual(mn.install_indicator(d), "actueel")
            f = Path(d) / "Files" / mn.file_name(123)
            self.assertTrue(mn.write(f, ["H\t17:00"]))
            self.assertEqual(f.read_text(encoding="utf-8"), "H\t17:00\n")
        src = mn.SRC.read_text(encoding="utf-8")
        self.assertIn("ClaudeGoldBot_AI_%I64d.txt", src)
        self.assertNotIn("OrderSend", src)       # alleen tekenen, nooit handelen
        self.assertNotIn("CTrade", src)
