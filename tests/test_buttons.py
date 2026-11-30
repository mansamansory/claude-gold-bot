import unittest
from datetime import timedelta

from core.models import BUY
from core.timeutil import iso, utc_now
from tests.test_core import make_engine


def signal_with_buttons(demo=True):
    e, b = make_engine("SIGNAL_ONLY", BUY, demo=demo)
    e.startup()
    e.step()
    return e, b


def tap(e, kind):
    p = e.db.get("btn_pending")
    e.tg.commands.put(("CB", f"{kind}:{p['id']}", "cb1", 4242))
    e._process_commands()


class ButtonTests(unittest.TestCase):
    def test_signal_offers_buttons_without_order(self):
        e, b = signal_with_buttons()
        self.assertIn("KOPEN", e.tg.buttons[0][0][0])
        self.assertTrue(e.tg.buttons[0][0][1].startswith("x:"))
        self.assertTrue(e.tg.buttons[1][0][1].startswith("s:"))
        self.assertIn("🟢 KOOP", e.tg.sent[-1])
        self.assertIn("Knop geldig tot", e.tg.sent[-1])
        self.assertEqual(b.positions(e.magic), [])
        self.assertTrue(e.db.get("btn_pending")["id"])

    def test_tap_buy_places_protected_demo_order_once(self):
        e, b = signal_with_buttons()
        tap(e, "x")
        ps = b.positions(e.magic)
        self.assertEqual(len(ps), 1)
        self.assertGreater(ps[0].sl, 0)
        self.assertTrue(any("UITGEVOERD" in m for m in e.tg.sent))
        tap(e, "x")  # dubbel tikken → geen tweede order
        self.assertEqual(len(b.positions(e.magic)), 1)
        self.assertIn("Al afgehandeld.", e.tg.answers)

    def test_skip(self):
        e, b = signal_with_buttons()
        tap(e, "s")
        self.assertEqual(b.positions(e.magic), [])
        self.assertTrue(any("overgeslagen" in m for m in e.tg.sent))

    def test_expired(self):
        e, b = signal_with_buttons()
        p = e.db.get("btn_pending")
        p["created"] = iso(utc_now() - timedelta(minutes=6))
        e.db.set("btn_pending", p)
        tap(e, "x")
        self.assertEqual(b.positions(e.magic), [])
        self.assertTrue(any("verlopen" in m for m in e.tg.sent))

    def test_price_drift_refused(self):
        e, b = signal_with_buttons()
        p = e.db.get("btn_pending")
        drift = abs(p["entry_ref"] - p["sl"]) * 0.5
        b.set_tick(2000.0 + drift, 2000.2 + drift)
        tap(e, "x")
        self.assertEqual(b.positions(e.magic), [])
        self.assertTrue(any("weggelopen" in m for m in e.tg.sent))

    def test_paused_refused(self):
        e, b = signal_with_buttons()
        e.paused = True
        tap(e, "x")
        self.assertEqual(b.positions(e.magic), [])

    def test_no_buttons_on_live_account(self):
        e, b = make_engine("SIGNAL_ONLY", BUY, demo=False)
        e.startup()
        e.step()
        self.assertFalse(hasattr(e.tg, "buttons"))
        self.assertIsNone(e.db.get("btn_pending"))

    def test_stale_or_unknown_id(self):
        e, b = signal_with_buttons()
        e.tg.commands.put(("CB", "x:onbekend", "cb9", 1))
        e._process_commands()
        self.assertEqual(b.positions(e.magic), [])
        self.assertIn("Dit signaal is niet meer actief.", e.tg.answers)

    def test_test_buttons_never_order(self):
        e, b = make_engine("SIGNAL_ONLY", BUY)
        e.startup()
        self.assertIn("verstuurd", e.handle_command("/testknop"))
        self.assertIn("TESTBERICHT", e.tg.sent[-1])
        t = e.db.get("btn_test")
        e.tg.commands.put(("CB", f"tx:{t['id']}", "cb", 4242))
        e._process_commands()
        self.assertEqual(b.positions(e.magic), [])
        self.assertTrue(any("Knoptest geslaagd" in m for m in e.tg.sent))
        e.tg.commands.put(("CB", f"tx:{t['id']}", "cb", 4242))   # nogmaals: oude testknop
        e._process_commands()
        self.assertIn("Oude testknop.", e.tg.answers)

    def test_testknop_file_trigger(self):
        import tempfile
        from pathlib import Path
        e, b = make_engine("SIGNAL_ONLY", BUY)
        e.stop_file = Path(tempfile.mkdtemp()) / "STOP"
        (e.stop_file.parent / "TESTKNOP").write_text("")
        e.startup()
        e.step()
        self.assertFalse((e.stop_file.parent / "TESTKNOP").exists())
        self.assertTrue(any("TESTBERICHT" in m for m in e.tg.sent))

    def test_max_one_position(self):
        e, b = signal_with_buttons()
        tap(e, "x")
        e.last_eval_candle = None
        e.step()  # nieuw signaal terwijl positie open is
        self.assertEqual(len(b.positions(e.magic)), 1)


if __name__ == "__main__":
    unittest.main()
