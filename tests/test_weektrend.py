import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.models import Candle
from data.db import Database
from mt5.sim_adapter import SimBroker
from strategy import weektrend as w
from tests.test_core import FakeTG

OFF = timedelta(hours=2)
DI = datetime(2026, 12, 8, 8, 0)            # dinsdag 08:00 server


def utc(srv):
    return (srv - OFF).replace(tzinfo=timezone.utc)


def dagen(stap, tot=DI):
    out, d, p = [], datetime(2025, 6, 2), 3000.0
    while d.date() <= tot.date():
        if d.weekday() < 5:
            out.append(Candle(utc(d), p, max(p, p + stap) + 5, min(p, p + stap) - 5, p + stap))
            p += stap
        d += timedelta(days=1)
    return out


def opzet(stap=2.0, slot=99999.0):
    db, tg, b = Database(Path(tempfile.mkdtemp()) / "t.sqlite"), FakeTG(), SimBroker()
    b.server_offset = 7200
    b.set_candles("D1", dagen(stap))
    b.set_candles("H4", [Candle(utc(DI - timedelta(hours=4)), slot, slot, slot, slot)])
    b.set_tick(4000.0, 4000.2)
    return w.WeekTrendObserver(db, tg), b, db, tg


class WeekTrendTests(unittest.TestCase):
    def test_koopt_op_papier_en_nooit_echt(self):
        o, b, db, tg = opzet()
        o.step(utc(DI), b, True)
        self.assertEqual(len(o._open()), 1)
        self.assertIn("GEEN order", tg.sent[-1])
        o.step(utc(DI + timedelta(minutes=2)), b, True)
        self.assertEqual(len(o._open()), 1)
        self.assertEqual(b.sent_orders, [])
        self.assertIn("1 open", o.report())

    def test_geen_instap(self):
        for kw in ({"stap": -2.0}, {"slot": 1.0}):                       # dalende trend / geen uitbraak
            o, b, _, _ = opzet(**kw)
            o.step(utc(DI), b, True)
            self.assertEqual(o._open(), [])
        o, b, _, _ = opzet()
        o.step(utc(DI + timedelta(minutes=20)), b, True)                  # buiten het venster
        o.step(utc(DI), b, False)                                         # markt dicht
        o.step(utc(DI + timedelta(days=3)), b, True)                      # vrijdag
        self.assertEqual(o._open(), [])

    def test_stop_en_inhalen_na_uitval(self):
        o, b, db, _ = opzet()
        o.step(utc(DI), b, True)
        b.set_candles("M1", [Candle(utc(DI + timedelta(minutes=k)), 4000, 4001, 3000 if k == 50 else 3999, 4000)
                             for k in range(1, 120)])
        o.step(utc(DI + timedelta(hours=3)), b, True)
        reden, res = db.conn.execute("SELECT reden, result_r FROM wt_obs").fetchone()
        self.assertEqual(reden, "STOP")
        self.assertTrue(-1.02 < res < -1.0)
        self.assertEqual(b.sent_orders, [])

    def test_te_lang_uit_telt_niet(self):
        o, b, db, _ = opzet()
        o.step(utc(DI), b, True)
        b.set_candles("M1", [Candle(utc(DI + timedelta(days=6)), 4000, 4001, 3999, 4000)])
        o.step(utc(DI + timedelta(days=6, minutes=5)), b, True)
        self.assertEqual((o.results(), o._open()), ([], []))

    def test_volg_doel_en_meelopende_stop(self):
        def pos():
            return {"ask": 100.0, "r": 10.0, "top": 100.0, "stop": 90.0, "laatste": DI, "dag": DI.date()}
        d, t = [date(2026, 12, 7)], [1]
        self.assertEqual(w.volg(pos(), [(DI + timedelta(hours=1), 100, 151, 99, 150)], d, t)[1:], (150.0, "DOEL 5R"))
        p = pos()
        self.assertIsNone(w.volg(p, [(DI + timedelta(hours=1), 100, 120, 99, 119)], d, t))
        self.assertEqual(p["stop"], 90)                                    # pas na de H4-candle
        self.assertEqual(w.volg(p, [(DI + timedelta(hours=4), 119, 119, 104, 105)], d, t)[1:], (105.0, "MEELOPENDE STOP"))
        self.assertEqual(w.volg(pos(), [(DI + timedelta(days=1), 100, 101, 99, 100)], [DI.date()], [-1])[2], "dagtrend omgeslagen")

    def test_nachten(self):
        self.assertEqual(w.nachten(date(2026, 12, 7), date(2026, 12, 14)), 7)


if __name__ == "__main__":
    unittest.main()
