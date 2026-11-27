import json
import tempfile
import unittest
from pathlib import Path

from core import market
from core.config import ROOT
from data.db import Database
from mt5.sim_adapter import SimBroker
from tests.test_core import FakeTG
from tools.demo_trade_test import run_test

CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
CFG["data"]["sessions_server_time"] = {d: [["00:00", "24:00"]] for d in market.DAYS}


def setup(demo=True):
    b = SimBroker(demo=demo)
    b.set_tick(2600.0, 2600.14)
    db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
    return b, db, FakeTG()


class DemoTradeTests(unittest.TestCase):
    def test_full_cycle_open_verify_close_register(self):
        b, db, tg = setup()
        ok = run_test(b, db, tg, CFG, lambda: True, log=lambda *_: None, hold_s=5, sleep=lambda *_: None)
        self.assertTrue(ok)
        self.assertEqual(len(b.sent_orders), 1)
        o = b.sent_orders[0]
        self.assertEqual(o["volume"], 0.01)
        self.assertLess(o["sl"], 2600.14)  # beschermd met broker-side stop-loss
        self.assertEqual(b.positions(CFG["broker"]["magic_number"]), [])
        self.assertEqual(len(db.trades()), 1)
        self.assertTrue(any("UITGEVOERD" in m for m in tg.sent))
        self.assertTrue(any("GESLOTEN" in m for m in tg.sent))

    def test_refuses_live_account(self):
        b, db, tg = setup(demo=False)
        self.assertFalse(run_test(b, db, tg, CFG, lambda: True, log=lambda *_: None, sleep=lambda *_: None))
        self.assertEqual(b.sent_orders, [])

    def test_nothing_sent_without_confirmation(self):
        b, db, tg = setup()
        self.assertFalse(run_test(b, db, tg, CFG, lambda: False, log=lambda *_: None, sleep=lambda *_: None))
        self.assertEqual(b.sent_orders, [])

    def test_refuses_high_spread(self):
        b, db, tg = setup()
        b.set_tick(2600.0, 2601.0)  # 100 punten
        self.assertFalse(run_test(b, db, tg, CFG, lambda: True, log=lambda *_: None, sleep=lambda *_: None))
        self.assertEqual(b.sent_orders, [])


if __name__ == "__main__":
    unittest.main()
