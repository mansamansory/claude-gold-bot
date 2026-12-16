"""Opruimen (eigenaar 16-12-2026): alleen overbodige bestanden, nooit code/instellingen/database/FT-brondata."""
import tempfile
import unittest
from pathlib import Path

from tools import opruimen as o


class OpruimenTest(unittest.TestCase):
    def test_candidates_and_safety(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            files = ["data/dukascopy_XAUUSD_M1_2015.csv", "data/dukascopy_XAUUSD_2015_mislukt.txt",
                     "data/dukascopy_EURUSD_M1_2026.csv", "data/history_US500_M1.csv",
                     "data/releases/Claude-Gold-Bot-1.4.0.zip", "data/releases/Claude-Gold-Bot-1.5.0.zip",
                     "data/releases/release-1.4.0.json", "data/releases/release-1.5.0.json",
                     "data/histdata_EURUSD_M1_2015.csv", "data/bot.sqlite", "data/ft/XAUUSD.zip.part00",
                     "build/pyi/x.toc", "build/pakket/a.txt", "build/python-3.13.16-embed-amd64.zip",
                     "config/settings.json"] + [f"data/backups/bot_2026-12-{i:02d}.sqlite" for i in range(1, 11)]
            for f in files:
                (r / f).parent.mkdir(parents=True, exist_ok=True)
                (r / f).write_text("x")
            got = {p.relative_to(r).as_posix() for p in o.candidates(r) if o.safe(p, r)}
            self.assertIn("data/dukascopy_XAUUSD_M1_2015.csv", got)
            self.assertIn("data/releases/Claude-Gold-Bot-1.4.0.zip", got)
            self.assertIn("build/pyi", got)
            self.assertIn("data/backups/bot_2026-12-03.sqlite", got)
            for keep in ("data/releases/Claude-Gold-Bot-1.5.0.zip", "data/releases/release-1.5.0.json",
                         "data/histdata_EURUSD_M1_2015.csv", "data/bot.sqlite", "data/ft/XAUUSD.zip.part00",
                         "build/python-3.13.16-embed-amd64.zip", "config/settings.json",
                         "data/backups/bot_2026-12-04.sqlite", "data/backups/bot_2026-12-10.sqlite"):
                self.assertNotIn(keep, got, keep)
            self.assertFalse(o.safe(r / "config" / "settings.json", r))
            self.assertFalse(o.safe(r / "data" / "bot.sqlite", r))
            self.assertFalse(o.safe(Path("/etc/passwd"), r))
