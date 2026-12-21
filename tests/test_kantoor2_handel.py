import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from tools import dashboard as dash
from tools import kantoor2_handel as k2h


class FakeMT5:
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
    TRADE_RETCODE_DONE, TRADE_ACTION_DEAL, ORDER_TYPE_BUY, ORDER_TYPE_SELL, ORDER_TIME_GTC = 10009, 1, 0, 1, 0

    def __init__(self, demo=True, pos=None):
        self.demo, self.pos, self.sent = demo, pos or [], []

    def account_info(self): return NS(trade_mode=0 if self.demo else 2)
    def symbol_select(self, s, on): return True
    def symbol_info(self, s): return NS(name=s)
    def symbol_info_tick(self, s): return NS(bid=3650.0, ask=3650.2)
    def positions_get(self, ticket=None): return [p for p in self.pos if p.ticket == ticket]
    def last_error(self): return (0, "")

    def order_send(self, req):
        self.sent.append(req)
        return NS(retcode=10009, comment="done", price=req["price"], order=777)


def now_req(**kw):
    return {"ts_utc": datetime.now(timezone.utc).isoformat(), **kw}


class K2HandelTest(unittest.TestCase):
    def test_open_buy_on_demo(self):
        m = FakeMT5()
        r = k2h.verwerk(m, now_req(soort="open", side="BUY", lot=0.01, sl_usd=10, tp_usd=15), datetime.now(timezone.utc), {})
        self.assertTrue(r["ok"], r)
        self.assertEqual(m.sent[0]["magic"], 0)
        self.assertAlmostEqual(m.sent[0]["sl"], 3640.2)
        self.assertAlmostEqual(m.sent[0]["tp"], 3665.2)

    def test_live_blocked(self):
        m = FakeMT5(demo=False)
        r = k2h.verwerk(m, now_req(soort="open", side="BUY", lot=0.01, sl_usd=10), datetime.now(timezone.utc), {})
        self.assertFalse(r["ok"]); self.assertEqual(m.sent, [])

    def test_lot_cap_and_sl_required(self):
        m = FakeMT5()
        self.assertFalse(k2h.verwerk(m, now_req(soort="open", side="SELL", lot=0.5, sl_usd=10), datetime.now(timezone.utc), {})["ok"])
        self.assertFalse(k2h.verwerk(m, now_req(soort="open", side="SELL", lot=0.01, sl_usd=0), datetime.now(timezone.utc), {})["ok"])
        self.assertEqual(m.sent, [])

    def test_never_closes_robot_position(self):
        m = FakeMT5(pos=[NS(ticket=5, magic=2028661, type=0, symbol="XAUUSD", volume=0.1)])
        r = k2h.verwerk(m, now_req(soort="sluit", ticket=5), datetime.now(timezone.utc), {})
        self.assertFalse(r["ok"]); self.assertEqual(m.sent, [])

    def test_closes_manual_position(self):
        m = FakeMT5(pos=[NS(ticket=6, magic=0, type=1, symbol="XAUUSD", volume=0.01)])
        r = k2h.verwerk(m, now_req(soort="sluit", ticket=6), datetime.now(timezone.utc), {})
        self.assertTrue(r["ok"], r); self.assertEqual(m.sent[0]["position"], 6)

    def test_old_request_refused(self):
        m = FakeMT5()
        r = k2h.verwerk(m, {"ts_utc": "2020-01-01T00:00:00+00:00", "soort": "open", "side": "BUY", "lot": 0.01, "sl_usd": 10},
                        datetime.now(timezone.utc), {})
        self.assertFalse(r["ok"])

    def test_dashboard_routes_k2_to_own_folder(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(dash, "start_k2_handel") as st:
            rid = dash.handel_verzoek(Path(d), {"soort": "open", "side": "BUY", "lot": 0.01, "sl_usd": 10, "kantoor": "k2"})
            self.assertTrue(rid.startswith("k2"))
            self.assertTrue((Path(d) / "handel_k2" / f"verzoek_{rid}.json").exists())
            st.assert_called_once()
            rid1 = dash.handel_verzoek(Path(d), {"soort": "open", "side": "BUY", "lot": 0.01, "sl_usd": 10, "kantoor": "k1"})
            self.assertTrue((Path(d) / "handel" / f"verzoek_{rid1}.json").exists())
            (Path(d) / "handel_k2" / f"resultaat_{rid}.json").write_text(json.dumps({"ok": True, "detail": "x"}))
            self.assertEqual(dash.handel_resultaat(Path(d), rid)["status"], "ok")


if __name__ == "__main__":
    unittest.main()
