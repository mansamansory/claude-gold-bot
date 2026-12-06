import tempfile
import unittest
from pathlib import Path

from data.db import Database
from strategy.s1_observer import S1Observer
from strategy.weekend_observer import WeekendObserver
from tests.test_core import FakeTG
from tools.obs_report import report


class ObsReportTests(unittest.TestCase):
    def test_report_reads_all_tables(self):
        p = Path(tempfile.mkdtemp()) / "t.sqlite"
        db = Database(p)
        S1Observer(db, FakeTG())
        WeekendObserver(db, FakeTG())
        for i, (f, r) in enumerate([(1, 0.5), (1, 0.3), (0, -0.4), (0, -0.2)]):
            db._x("INSERT INTO s1_obs(day, result_r, ai_meedoen, exit_utc) VALUES(?,?,?,?)", (f"2026-12-0{i + 1}", r, f, "x"))
        db._x("INSERT INTO g1_obs(week, result_pct, exit_utc) VALUES('2026-12-11', 0.1, 'x')")
        out = report(p)
        self.assertIn("S1 (R): 4 metingen", out)
        self.assertIn("AI-evaluatie: verschil +0.700 R", out)
        self.assertIn("G1 weekend (%): 1 metingen", out)


if __name__ == "__main__":
    unittest.main()
