import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

from core.doel import HIST, KEY, Doel
from data.db import Database
from tests.test_core import FakeTG

T0 = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)


def acc(saldo, equity=None):
    return NS(balance=saldo, equity=saldo if equity is None else equity)


class DoelTests(unittest.TestCase):
    def setUp(self):
        self.db, self.tg = Database(Path(tempfile.mkdtemp()) / "t.sqlite"), FakeTG()
        self.d = Doel(self.db, self.tg, {})

    def test_start_pas_als_saldo_en_equity_10000_zijn(self):
        self.d.step(T0, acc(9900))
        self.d.step(T0 + timedelta(minutes=1), acc(10050, 9950))
        self.d.step(T0 + timedelta(minutes=2), acc(9950, 10050))
        self.assertEqual(self.tg.sent, [])
        self.assertIn("nog $100", self.d.report(T0, acc(9900)))
        self.d.step(T0 + timedelta(minutes=3), acc(10010))
        self.assertEqual(len(self.tg.sent), 1)
        self.assertEqual(self.db.get(KEY)["basis"], 10010)

    def test_twee_weken_dan_maand_en_terugblik(self):
        self.d.step(T0, acc(10000))
        self.d.step(T0 + timedelta(days=5), acc(9500))
        self.d.step(T0 + timedelta(days=14), acc(11000))
        self.d.step(T0 + timedelta(days=15), acc(11000))
        self.assertEqual(sum("2 weken voorbij" in m for m in self.tg.sent), 1)
        self.d.step(T0 + timedelta(days=31), acc(11500))
        self.assertIn("NIET GEHAALD", self.tg.sent[-1])
        self.assertIn("-500", self.tg.sent[-1])
        n = len(self.tg.sent)
        self.d.step(T0 + timedelta(days=32), acc(11600))          # volgende periode loopt vanzelf
        self.assertEqual(len(self.tg.sent), n)
        self.assertEqual(self.db.get(KEY)["basis"], 11500)
        self.assertIn("Periode 2", self.d.report(T0 + timedelta(days=32), acc(11600)))

    def _trade(self, t, side, p, wanneer):
        self.db.conn.execute("INSERT INTO trades(ticket,side,profit,commission,swap,close_utc) VALUES(?,?,?,0,0,?)",
                             (t, side, p, wanneer.isoformat()))

    def test_drie_goede_periodes_is_consistent(self):
        d, eq = Doel(self.db, self.tg, {}, "r=0.5"), 10000
        d.step(T0, acc(eq))
        for k in range(3):
            t = T0 + timedelta(days=10 * k + 5)
            self._trade(3 * k, "BUY", 2000, t)
            self._trade(3 * k + 1, "SELL", 2000, t)
            self._trade(3 * k + 2, "SELL", -400, t)
            eq += 3600
            d.step(t + timedelta(days=1), acc(eq))
        self.assertIn("CONSISTENT", self.tg.sent[-1])
        self.assertEqual([h["goed"] for h in self.db.get(HIST)], [True] * 3)

    def test_risicowijziging_en_een_richting_tellen_niet_als_goed(self):
        Doel(self.db, self.tg, {}, "r=0.5").step(T0, acc(10000))
        self._trade(1, "SELL", 3600, T0 + timedelta(days=1))
        Doel(self.db, self.tg, {}, "r=2").step(T0 + timedelta(days=2), acc(13600))
        self.assertEqual(self.db.get(HIST)[0]["punten"], [True, True, True, False, False])

    def test_gehaald_en_blijft_bewaard_na_herstart(self):
        self.d.step(T0, acc(10000))
        d2 = Doel(self.db, self.tg, {})
        d2.step(T0 + timedelta(days=3), acc(13600))
        self.assertIn("GEHAALD", self.tg.sent[-1])
        self.assertNotIn("NIET GEHAALD", self.tg.sent[-1])


if __name__ == "__main__":
    unittest.main()
