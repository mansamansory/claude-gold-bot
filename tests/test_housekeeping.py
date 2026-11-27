import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests.test_core import make_engine


class HousekeepingTests(unittest.TestCase):
    def test_daily_backup_once_and_pruned(self):
        e, _ = make_engine("SIGNAL_ONLY")
        d = Path(tempfile.mkdtemp())
        e.backup_dir = d
        for day in range(1, 18):  # 17 dagen
            (d / f"bot_2026-10-{day:02d}.sqlite").write_bytes(b"")
        now = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)  # 09:00 NL
        e.db.event("INFO", "TEST", "x")
        e._housekeeping(now)
        e._housekeeping(now)  # tweede keer: geen nieuwe back-up
        files = sorted(d.glob("bot_*.sqlite"))
        self.assertEqual(len(files), e.BACKUPS_KEEP)
        self.assertEqual(files[-1].name, "bot_2026-11-28.sqlite")
        n = sqlite3.connect(files[-1]).execute("SELECT COUNT(*) FROM events WHERE kind='TEST'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_no_backup_before_0600_nl(self):
        e, _ = make_engine("SIGNAL_ONLY")
        e.backup_dir = Path(tempfile.mkdtemp())
        e._housekeeping(datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc))  # 04:00 NL
        self.assertEqual(list(e.backup_dir.glob("*.sqlite")), [])

    def test_week_report_sunday_once_and_command(self):
        e, _ = make_engine("SIGNAL_ONLY")
        sat = datetime(2026, 11, 28, 18, 0, tzinfo=timezone.utc)
        e._housekeeping(sat)
        self.assertFalse(any("WEEKRAPPORT" in m for m in e.tg.sent))
        sun = datetime(2026, 11, 29, 17, 30, tzinfo=timezone.utc)  # 18:30 NL
        e._housekeeping(sun)
        e._housekeeping(sun)
        self.assertEqual(sum("WEEKRAPPORT" in m for m in e.tg.sent), 1)
        self.assertIn("WEEKRAPPORT", e.handle_command("/week"))

    def test_backup_failure_does_not_raise(self):
        e, _ = make_engine("SIGNAL_ONLY")
        f = Path(tempfile.mkdtemp()) / "bestand"
        f.write_text("x")
        e.backup_dir = f  # geen map → back-up mislukt
        e._housekeeping(datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc))
        self.assertTrue(any(r[0] == "BACKUP_FAILED" for r in e.db.conn.execute("SELECT kind FROM events")))


if __name__ == "__main__":
    unittest.main()
