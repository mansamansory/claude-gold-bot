"""Geldkritieke veiligheidsgaten (audit): live-blokkade op vers account, SL-bewaking botposities, herstel gesloten
posities na herstart. Alles in de simulator — nooit echte orders."""
import unittest
from dataclasses import replace

from core.models import BUY, SELL, AccountInfo, OrderResult, Position
from core.timeutil import utc_now
from data.db import Database
from tests.test_core import make_engine


class LiveBlokkadeTests(unittest.TestCase):
    def test_wissel_naar_live_tijdens_draaien_weigert_order(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        self.assertTrue(e.is_demo)
        b.demo = False                       # terminal logt in op een live-account terwijl de bot draait
        from core.models import Signal
        sig = Signal(BUY, "test", None, 2000.2, 1990.0, 2020.0)
        e.is_demo = True                     # gecachte waarde zegt nog 'demo'
        ok = e._execute(sig, 0.01, 1990.0, 2020.0, 0.5, "AUTO_DEMO")
        self.assertFalse(ok)
        self.assertEqual(b.sent_orders, [])
        self.assertTrue(e.safety_stop)
        self.assertFalse(e.is_demo)
        kinds = [r[0] for r in e.db.conn.execute("SELECT kind FROM events").fetchall()]
        self.assertIn("ACCOUNT_NIET_TOEGESTAAN", kinds)
        self.assertTrue(any("LIVE-BLOKKADE" in t for t in e.tg.sent))

    def test_verkeerd_login_weigert_order(self):
        e, b = make_engine()
        e.cfg["secrets"] = {"MT5_LOGIN": "777"}
        b.account = lambda: AccountInfo(1, "SIM", "USD", 10_000, 10_000, 10_000, True)   # demo, maar login 1
        from core.models import Signal
        e.is_demo = True
        ok = e._execute(Signal(BUY, "t", None, 2000.2, 1990.0, 2020.0), 0.01, 1990.0, 2020.0, 0.5, "AUTO_DEMO")
        self.assertFalse(ok)
        self.assertEqual(b.sent_orders, [])
        self.assertTrue(e.safety_stop)

    def test_juist_login_demo_mag_handelen(self):
        e, b = make_engine()
        e.cfg["secrets"] = {"MT5_LOGIN": "1"}
        self.assertTrue(e.startup())
        e.step()
        self.assertEqual(len(b.sent_orders), 1)
        self.assertFalse(e.safety_stop)

    def test_wissel_in_lus_zet_veiligheidsstop_en_geen_order(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        b.demo = False
        e.step()
        self.assertEqual(b.sent_orders, [])
        self.assertTrue(e.safety_stop)
        self.assertEqual(e.mode, "SIGNAL_ONLY")
        n = sum("LIVE-BLOKKADE" in t for t in e.tg.sent)
        e.step()
        self.assertEqual(sum("LIVE-BLOKKADE" in t for t in e.tg.sent), n)   # één alarm, geen spam

    def test_na_herverbinden_live_account_geblokkeerd(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        e.reconnect_failures = 2             # er was een herverbinding
        b.demo = False
        e.step()
        self.assertEqual(b.sent_orders, [])
        self.assertTrue(e.safety_stop)
        self.assertTrue(any("herverbinden" in r[0] for r in e.db.conn.execute(
            "SELECT message FROM events WHERE kind='ACCOUNT_NIET_TOEGESTAAN'").fetchall()))

    def test_start_op_live_blijft_signal_only_zonder_stop(self):
        e, b = make_engine(demo=False)
        self.assertTrue(e.startup())
        e.step()
        self.assertEqual(b.sent_orders, [])
        self.assertEqual(e.mode, "SIGNAL_ONLY")
        self.assertFalse(e.safety_stop)      # bewust live in SIGNAL_ONLY: gedrag ongewijzigd


class SlBewakingTests(unittest.TestCase):
    def _open_without_sl(self, e, b, side=BUY, magic=None, order_sl=None):
        tid = 5000 + len(b._pos)
        price = 2000.2 if side == BUY else 2000.0
        cid = f"CGB-G1-{tid}"
        b._pos[tid] = Position(tid, side, 0.1, price, 0.0, 0.0, e.magic if magic is None else magic, cid, 0.0, utc_now())
        if order_sl is not None:
            e.db.order_intent(cid, side, 0.1, order_sl, 2050.0)
            e.db.order_update(cid, "FILLED", tid, price)
        return tid

    def test_oorspronkelijke_sl_hersteld(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, BUY, order_sl=1985.0)
        e.step()
        self.assertEqual(b._pos[tid].sl, 1985.0)
        self.assertTrue(any("STOP-LOSS ONTBREEKT" in t for t in e.tg.sent))
        kinds = [r[0] for r in e.db.conn.execute("SELECT kind FROM events").fetchall()]
        self.assertIn("SL_ONTBREEKT", kinds)
        self.assertIn("SL_HERSTELD", kinds)

    def test_alarm_een_keer_per_ticket(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, BUY, order_sl=1985.0)
        b.modify_sl = lambda pos, sl: OrderResult(False, "REJECTED", pos.ticket, message="sim")
        for _ in range(3):
            e.step()
        self.assertEqual(sum("STOP-LOSS ONTBREEKT" in t for t in e.tg.sent), 1)
        self.assertEqual(sum("HERSTEL MISLUKT" in t for t in e.tg.sent), 1)
        self.assertEqual(b._pos[tid].sl, 0.0)

    def test_onbekende_sl_beschermende_stop(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, SELL)
        e.step()
        self.assertAlmostEqual(b._pos[tid].sl, 2000.2 + e.SL_AFSTAND_USD, places=2)

    def test_gepasseerde_sl_beschermende_stop(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, BUY, order_sl=2005.0)    # koers (bid 2000) staat al onder de oude stop
        e.step()
        self.assertAlmostEqual(b._pos[tid].sl, 2000.0 - e.SL_AFSTAND_USD, places=2)

    def test_handmatige_positie_nooit_aangeraakt(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, BUY, magic=999)
        e.step()
        self.assertEqual(b._pos[tid].sl, 0.0)
        self.assertFalse(getattr(b, "sl_changes", []))
        self.assertFalse(any("STOP-LOSS ONTBREEKT" in t for t in e.tg.sent))

    def test_bestaande_stop_nooit_verplaatst(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        tid = self._open_without_sl(e, b, BUY, order_sl=1985.0)
        b._pos[tid] = replace(b._pos[tid], sl=1970.0)
        e.step()
        self.assertEqual(b._pos[tid].sl, 1970.0)


class HerstelGeslotenTests(unittest.TestCase):
    def _restart(self, e, b):
        """Nieuwe engine op dezelfde database en broker (bot was uit)."""
        from tests.test_core import FakeTG, FixedStrategy
        from core.engine import Engine
        from risk.risk_manager import RiskManager
        path = e.db.conn.execute("PRAGMA database_list").fetchone()[2]
        e2 = Engine(e.cfg, b, Database(__import__("pathlib").Path(path)), FakeTG(), FixedStrategy(BUY),
                    RiskManager(e.cfg["risk"]))
        if getattr(e2, "macro", None) is not None:
            e2.macro.fetch = lambda url: {}
        if getattr(e2, "kanalen", None) is not None:
            e2.kanalen.fetch = lambda url: ""
        return e2

    def test_gesloten_terwijl_uit_wordt_vastgelegd(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        e.step()
        self.assertEqual(len(b._pos), 1)
        tid = next(iter(b._pos))
        e.shutdown("test")
        b.sim_close(tid, 1990.0, "SL")       # sluit terwijl de bot uit staat
        e2 = self._restart(e, b)
        self.assertTrue(e2.startup())
        rows = e2.db.conn.execute("SELECT ticket, close_reason FROM trades").fetchall()
        self.assertEqual(rows, [(tid, "SL")])
        self.assertEqual(sum("terwijl de bot uit stond" in t for t in e2.tg.sent), 1)
        # tweede herstart: geen dubbele regel en geen nieuw bericht
        e3 = self._restart(e2, b)
        self.assertTrue(e3.startup())
        self.assertEqual(e3.db.conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 1)
        self.assertFalse(any("terwijl de bot uit stond" in t for t in e3.tg.sent))

    def test_meerdere_een_samenvatting_en_handmatig_genegeerd(self):
        e, b = make_engine(mode="READ_ONLY")
        self.assertTrue(e.startup())
        for k in range(3):
            tid = 7000 + k
            b._pos[tid] = Position(tid, BUY, 0.1, 2000.0, 1990.0, 2020.0, e.magic, f"CGB-G1-x{k}", 0.0, utc_now())
        b._pos[7100] = Position(7100, BUY, 0.1, 2000.0, 1990.0, 2020.0, 999, "manual", 0.0, utc_now())
        e.shutdown("test")
        for tid in (7000, 7001, 7002, 7100):
            b.sim_close(tid, 2010.0, "TP")
        e2 = self._restart(e, b)
        self.assertTrue(e2.startup())
        tickets = sorted(r[0] for r in e2.db.conn.execute("SELECT ticket FROM trades").fetchall())
        self.assertEqual(tickets, [7000, 7001, 7002])            # handmatige trade niet als bottrade geboekt
        self.assertEqual(sum("terwijl de bot uit stond" in t for t in e2.tg.sent), 1)

    def test_normale_sluiting_tijdens_draaien_niet_dubbel(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        e.step()
        tid = next(iter(b._pos))
        b.sim_close(tid, 2010.0, "TP")
        e.step()
        e2 = self._restart(e, b)
        self.assertTrue(e2.startup())
        self.assertEqual(e2.db.conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 1)
        self.assertFalse(any("terwijl de bot uit stond" in t for t in e2.tg.sent))

    def test_terugval_op_orders_tabel_zonder_dealhistorie(self):
        e, b = make_engine()
        self.assertTrue(e.startup())
        e.step()
        tid = next(iter(b._pos))
        e.shutdown("test")
        b.sim_close(tid, 1990.0, "SL")
        b.closed_position_tickets = lambda magic, since: None     # broker zonder dealhistorie
        e2 = self._restart(e, b)
        self.assertTrue(e2.startup())
        self.assertEqual([r[0] for r in e2.db.conn.execute("SELECT ticket FROM trades").fetchall()], [tid])


if __name__ == "__main__":
    unittest.main()


class VeiligheidResetTest(unittest.TestCase):
    """Eigenaar 15-12 21:18 'ik wil dat de AI op de demo-account oefent': eenmalige reset via data/VEILIGHEID_RESET."""

    def _engine(self):
        import tempfile
        from pathlib import Path
        from tests.test_core import make_engine
        e, b = make_engine()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        e.stop_file = Path(tmp.name) / "STOP"
        return e, b, Path(tmp.name)

    def test_reset_clears_stop_and_rebases_drawdown(self):
        e, b, d = self._engine()
        e.db.set("initial_equity", 10000.0)
        e._trip_safety("test")
        (d / "VEILIGHEID_RESET").write_text('{"door": "eigenaar via chat"}', encoding="utf-8")
        self.assertTrue(e._veiligheid_reset(d))
        self.assertFalse(e.safety_stop)
        self.assertFalse(e.db.get("safety_stop"))
        self.assertEqual(e.db.get("initial_equity"), b.account().equity)
        self.assertFalse((d / "VEILIGHEID_RESET").exists())
        self.assertTrue((d / "VEILIGHEID_RESET_KLAAR").exists())
        self.assertIn("opgeheven", e.tg.sent[-1])

    def test_refused_on_live_account(self):
        e, b, d = self._engine()
        e._trip_safety("test")
        b.demo = False
        (d / "VEILIGHEID_RESET").write_text("{}", encoding="utf-8")
        self.assertFalse(e._veiligheid_reset(d))
        self.assertTrue(e.safety_stop)
        self.assertFalse((d / "VEILIGHEID_RESET").exists())
