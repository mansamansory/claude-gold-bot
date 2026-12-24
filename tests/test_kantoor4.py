import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import kantoor4 as K
from core.models import Candle
from data.db import Database
from mt5.sim_adapter import SimBroker
from tests.test_core import FakeTG

T0 = datetime(2026, 12, 28, 10, 2, tzinfo=timezone.utc)      # maandag 12:02 server


class K4Tests(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.k1, self.db, self.tg, self.b = Database(d / "k1.sqlite"), Database(d / "k4" / "k4.sqlite"), FakeTG(), SimBroker()
        self.b.server_offset = 7200
        self.b.set_tick(4000.0, 4000.2)
        self.signaal(T0 - timedelta(days=1))                  # oud signaal: mag niet meetellen
        self.k = K.Kantoor4(self.db, self.k1, self.tg, {})
        self.k.step(T0, self.b, True)

    def signaal(self, t, leg="AI", act="SELL", ref=4000.0, sl=4020.0, tp=3960.0, uit="UITGEVOERD ticket 1"):
        self.k1._x("INSERT INTO signals(ts_utc,action,entry_ref,sl,tp,meta,outcome) VALUES(?,?,?,?,?,?,?)",
                   (t.isoformat(), act, ref, sl, tp, json.dumps({"leg": leg}), uit))

    def rijen(self, q="SELECT bron,kant,echt,lots,waarom,reden,r,usd FROM k4_trades ORDER BY id"):
        return self.db.conn.execute(q).fetchall()

    def test_start_met_periode_1_en_zonder_oude_signalen(self):
        self.assertEqual(self.rijen(), [])
        self.assertIn("Kantoor 4 begint", self.tg.sent[0])
        self.assertIn("Periode 1", self.k.report(T0))

    def test_neemt_over_met_1_procent_en_sluit_op_doel(self):
        n1 = self.k1.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
        t = T0 + timedelta(minutes=1)
        self.signaal(t)
        self.k.step(t, self.b, True)
        self.assertEqual(self.rijen()[0][:4], ("AI", "SELL", 1, 0.05))            # $100 / ($20 × 100) = 0,05 lot
        self.b.set_candles("M1", [Candle(t + timedelta(minutes=2), 4000, 4001, 3950, 3955)])
        self.k.step(t + timedelta(minutes=5), self.b, True)
        r = self.rijen()[0]
        self.assertEqual(r[5], "DOEL")
        self.assertAlmostEqual(r[7], (40 - 0.07) * 5, 1)
        self.assertEqual(self.b.sent_orders, [])
        self.assertEqual(self.k1.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], n1 + 1)   # kantoor 1 onaangeraakt
        self.assertAlmostEqual(self.k.saldo(), 10000 + r[7], 1)

    def test_stop_gaat_voor_doel_en_sluitmelding(self):
        t = T0 + timedelta(minutes=1)
        self.signaal(t)
        self.signaal(t, leg="DAG", act="BUY", sl=3980.0, tp=None)
        self.k.step(t, self.b, True)
        self.b.set_candles("M1", [Candle(t + timedelta(minutes=2), 4000, 4030, 3990, 4000)])
        self.k1._x("INSERT INTO signals(ts_utc,action,meta,outcome) VALUES(?,?,?,?)", (t.isoformat(), "CLOSE", '{"leg": "DAG"}', "CLOSE FILLED"))
        self.k.step(t + timedelta(minutes=5), self.b, True)
        self.assertEqual([x[5] for x in self.rijen()], ["STOP", "BRON SLUIT"])
        self.assertLess(self.rijen()[0][6], -1.0)

    def test_max_drie_zelfde_kant_en_oude_of_geblokkeerde_signalen(self):
        t = T0 + timedelta(minutes=1)
        for leg in ("AI", "AIB", "DAG", "W3"):
            self.signaal(t, leg=leg)
        self.signaal(t, leg="AI")                                                # al open: niet dubbel
        self.signaal(t, leg="TL", uit="GEBLOKKEERD: spread")
        self.signaal(t - timedelta(minutes=10), leg="R")
        self.k.step(t, self.b, True)
        r = self.rijen()
        self.assertEqual([x[2] for x in r], [1, 1, 1, 0])
        self.assertEqual(r[3][4], "max zelfde kant")

    def _klaar(self, n, r, usd=0.0, echt=0, kant="SELL"):
        for _ in range(n):
            self.db._x("INSERT INTO k4_trades(bron,kant,echt,open_utc,sluit_utc,r,usd) VALUES('AI',?,?,?,?,?,?)",
                       (kant, echt, T0.isoformat(), T0.isoformat(), r, usd))

    def test_leert_pauzeren_en_herstellen(self):
        self._klaar(19, -1.0)
        self.assertEqual(self.k.oordeel("AI", "SELL")[0], "PROEF")
        self._klaar(1, -1.0)
        self.assertEqual(self.k.oordeel("AI", "SELL")[0], "PAUZE")
        self.assertEqual(self.k.oordeel("AI", "BUY")[0], "PROEF")
        t = T0 + timedelta(minutes=1)
        self.signaal(t)
        self.k.step(t, self.b, True)
        self.assertEqual(self.rijen()[-1][2:5], (0, 0.0, "bron op pauze"))        # wel gemeten, niet in de kas
        self._klaar(30, 1.0)
        self.assertEqual(self.k.oordeel("AI", "SELL")[0], "AAN")

    def test_dagrem_en_perioderem(self):
        self._klaar(1, -1.0, usd=-350, echt=1)
        self.assertEqual(self.k.rem(T0), "dagrem 3%")
        self._klaar(1, -1.0, usd=-700, echt=1)
        self.assertEqual(self.k.rem(T0), "perioderem 10%")

    def test_grotebar(self):
        t = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
        h4 = [Candle(t - timedelta(hours=4 * (59 - i)), 4000, 4005, 3995, 4000) for i in range(60)]
        h4[-2] = Candle(h4[-2].open_utc, 4000, 4061, 3999, 4060)
        self.b.set_candles("H4", h4)
        self.db.set("k4_h4", None)
        self.k.step(T0 + timedelta(minutes=1), self.b, True)
        self.assertEqual(self.rijen()[0][:3], ("GB", "BUY", 1))


if __name__ == "__main__":
    unittest.main()
