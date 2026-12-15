"""Orderafhandeling meetbaar en robuust: meetkolommen, retcodes, vulwijze, deelsluiting, matching, KPI's.
Alleen nep-MT5 en SimBroker: er worden NOOIT echte orders verstuurd."""
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import evidence
from core.models import BUY, SELL, Position, signed_slippage
from core.timeutil import iso, utc_now
from data.db import Database, ensure_order_cols
from tests.test_core import make_engine


def fake_mt5(responses, exemode=2, filling_mode=1, deals=None, hist_orders=None, active=None):
    m = types.ModuleType("MetaTrader5")
    for k in ("TIMEFRAME_M1", "TIMEFRAME_M5", "TIMEFRAME_M15", "TIMEFRAME_H1", "TIMEFRAME_H4", "TIMEFRAME_D1"):
        setattr(m, k, k)
    m.ORDER_FILLING_FOK, m.ORDER_FILLING_IOC, m.ORDER_FILLING_RETURN = 0, 1, 2
    m.TRADE_ACTION_DEAL, m.ORDER_TYPE_BUY, m.ORDER_TYPE_SELL, m.ORDER_TIME_GTC = 1, 0, 1, 0
    m.TRADE_RETCODE_DONE, m.TRADE_RETCODE_PLACED = 10009, 10008
    m.sent = []
    m.symbol_info = lambda s: NS(filling_mode=filling_mode, trade_exemode=exemode, volume_step=0.01)
    m.symbol_info_tick = lambda s: NS(bid=2000.0, ask=2000.3)
    m.last_error = lambda: (1, "geen antwoord")
    queue = list(responses)

    def order_send(req):
        m.sent.append(dict(req))
        r = queue.pop(0)
        return r(req) if callable(r) else r
    m.order_send = order_send
    m.history_deals_get = lambda **kw: (deals or {}).get(kw.get("ticket") or kw.get("position"), ())
    m.orders_get = lambda **kw: (active or {}).get(kw.get("ticket"), ())

    def history_orders_get(*a, **kw):
        if "ticket" in kw:
            return (hist_orders or {}).get(kw["ticket"], ())
        return tuple(o for v in (hist_orders or {}).values() for o in v)
    m.history_orders_get = history_orders_get
    return m


def res(retcode, price=0.0, volume=0.0, order=0, deal=0, comment=""):
    return NS(retcode=retcode, price=price, volume=volume, order=order, deal=deal, comment=comment)


class AdapterTest(unittest.TestCase):
    def adapter(self, m):
        p = mock.patch.dict(sys.modules, {"MetaTrader5": m})
        p.start()
        self.addCleanup(p.stop)
        from mt5.mt5_adapter import MT5Adapter
        return MT5Adapter({}, {"symbol": "XAUUSD", "max_deviation_points": 20})

    def test_fill_reports_req_filled_and_position(self):
        m = fake_mt5([res(10009, 2000.5, 0.1, order=77, deal=88)], deals={88: (NS(position_id=55, price=2000.5),)})
        r = self.adapter(m).market_order(BUY, 0.1, 1990, 2020, 1, "CGB-x")
        self.assertTrue(r.ok)
        self.assertEqual((r.status, r.category, r.req_price, r.price, r.volume, r.position),
                         ("FILLED", "DONE", 2000.3, 2000.5, 0.1, 55))
        self.assertAlmostEqual(signed_slippage(BUY, r.req_price, r.price), 0.2)

    def test_done_partial_is_filled_with_actual_volume(self):
        m = fake_mt5([res(10010, 2000.0, 0.06, order=7)])
        with self.assertLogs("cgb.mt5", "WARNING"):
            r = self.adapter(m).market_order(SELL, 0.1, 2010, 1990, 1, "CGB-x")
        self.assertTrue(r.ok and r.partial)
        self.assertEqual((r.status, r.category, r.volume), ("FILLED", "PARTIAL", 0.06))
        self.assertAlmostEqual(r.remaining, 0.04)

    def test_requote_and_price_errors_not_filled_no_retry(self):
        for code, cat in ((10004, "REQUOTE"), (10020, "PRICE_CHANGED"), (10021, "PRICE_OFF")):
            m = fake_mt5([res(code, comment="Requote")])
            r = self.adapter(m).market_order(BUY, 0.1, 1990, 2020, 1, "CGB-x")
            self.assertFalse(r.ok)
            self.assertEqual((r.status, r.category), ("REJECTED", cat))
            self.assertEqual(len(m.sent), 1)            # geen automatische herhaling

    def test_timeout_and_placed_are_unknown(self):
        for code in (10012, 10031, 10008):
            m = fake_mt5([res(code, order=5)])
            r = self.adapter(m).market_order(BUY, 0.1, 1990, 2020, 1, "CGB-x")
            self.assertEqual(r.status, "UNKNOWN")
        m = fake_mt5([None])
        r = self.adapter(m).market_order(BUY, 0.1, 1990, 2020, 1, "CGB-x")
        self.assertEqual((r.status, r.category, r.req_price), ("UNKNOWN", "GEEN_ANTWOORD", 2000.3))

    def test_filling_candidates_per_execution_mode(self):
        a = self.adapter(fake_mt5([], exemode=2, filling_mode=0))
        self.assertEqual(a._filling_candidates(), [1, 0])          # Market zonder vlaggen: IOC, FOK — nooit RETURN
        a = self.adapter(fake_mt5([], exemode=2, filling_mode=2))
        self.assertEqual(a._filling_candidates(), [1])
        a = self.adapter(fake_mt5([], exemode=2, filling_mode=3))
        self.assertEqual(a._filling_candidates(), [0, 1])          # FOK heeft voorkeur
        a = self.adapter(fake_mt5([], exemode=3, filling_mode=0))
        self.assertEqual(a._filling_candidates(), [2])             # Exchange: RETURN toegestaan
        a = self.adapter(fake_mt5([], exemode=1, filling_mode=0))
        self.assertEqual(a._filling_candidates(), [0, 1, 2])       # Instant: FOK/IOC altijd beschikbaar

    def test_invalid_fill_falls_back_to_next_mode_and_remembers(self):
        m = fake_mt5([res(10030), res(10009, 2000.3, 0.1, order=9), res(10009, 2000.3, 0.1, order=10)],
                     exemode=2, filling_mode=0)
        a = self.adapter(m)
        r = a.market_order(BUY, 0.1, 1990, 2020, 1, "CGB-x")
        self.assertTrue(r.ok)
        self.assertEqual([s["type_filling"] for s in m.sent], [1, 0])
        a.market_order(BUY, 0.1, 1990, 2020, 1, "CGB-y")
        self.assertEqual(m.sent[-1]["type_filling"], 0)            # werkende vulwijze onthouden

    def test_partial_close_retries_remainder_once(self):
        pos = Position(55, BUY, 0.10, 2000, 1990, 2020, 1, "CGB-x", 0.0, None)
        m = fake_mt5([res(10010, 2001, 0.04), res(10009, 2001, 0.06)])
        r = self.adapter(m).close_position(pos, "close")
        self.assertTrue(r.ok)
        self.assertAlmostEqual(m.sent[1]["volume"], 0.06)
        self.assertEqual(m.sent[1]["position"], 55)
        self.assertEqual(r.remaining, 0.0)
        m = fake_mt5([res(10010, 2001, 0.04), res(10004)])
        r = self.adapter(m).close_position(pos, "close")
        self.assertFalse(r.ok)
        self.assertEqual(r.status, "PARTIAL")
        self.assertAlmostEqual(r.remaining, 0.06)
        self.assertEqual(len(m.sent), 2)                          # precies één herhaling

    def test_close_done_without_volume_no_second_order(self):
        pos = Position(55, BUY, 0.10, 2000, 1990, 2020, 1, "CGB-x", 0.0, None)
        m = fake_mt5([res(10009, 2001, 0.0)])
        r = self.adapter(m).close_position(pos, "close")
        self.assertTrue(r.ok)
        self.assertEqual(len(m.sent), 1)

    def test_order_lookup_via_ticket_and_comment(self):
        o = NS(ticket=7, state=4, position_id=55, volume_initial=0.1, volume_current=0.0, comment="anders")
        m = fake_mt5([], hist_orders={7: (o,)}, deals={55: (NS(entry=0, price=2000.4),)})
        a = self.adapter(m)
        self.assertEqual(a.order_lookup("CGB-x", 7), {"state": "FILLED", "position": 55, "volume": 0.1, "price": 2000.4})
        o2 = NS(ticket=8, state=2, position_id=0, volume_initial=0.1, volume_current=0.1, comment="CGB-y")
        a = self.adapter(fake_mt5([], hist_orders={8: (o2,)}))
        self.assertEqual(a.order_lookup("CGB-y")["state"], "CANCELED")
        a = self.adapter(fake_mt5([], active={9: (NS(ticket=9),)}))
        self.assertEqual(a.order_lookup("CGB-z", 9)["state"], "PENDING")
        self.assertIsNone(self.adapter(fake_mt5([])).order_lookup("CGB-q"))


class DbMigrationTest(unittest.TestCase):
    def test_old_orders_table_gets_columns(self):
        p = Path(tempfile.mkdtemp()) / "old.sqlite"
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE orders (client_id TEXT PRIMARY KEY, ts_utc TEXT, side TEXT, volume REAL, sl REAL, "
                  "tp REAL, status TEXT, ticket INTEGER, price REAL, retcode INTEGER, detail TEXT)")
        c.execute("INSERT INTO orders(client_id,status) VALUES('CGB-oud','FILLED')")
        c.commit()
        c.close()
        db = Database(p)
        cols = {r[1] for r in db.conn.execute("PRAGMA table_info(orders)")}
        self.assertTrue({"req_price", "filled_price", "filled_volume", "slippage_usd"} <= cols)
        ensure_order_cols(db.conn)                                 # idempotent
        self.assertEqual(db.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 1)

    def test_update_keeps_measurements(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        db.order_intent("c1", BUY, 0.1, 1990, 2020)
        db.order_update("c1", "UNKNOWN", req_price=2000.3, order_ticket=7, category="ONBEKEND")
        db.order_update("c1", "FILLED", 7, 2000.5, filled_price=2000.5, category="DONE")
        row = db.conn.execute("SELECT status, req_price, filled_price, order_ticket, category FROM orders").fetchone()
        self.assertEqual(row, ("FILLED", 2000.3, 2000.5, 7, "DONE"))


class EngineOrderTest(unittest.TestCase):
    def row(self, e):
        return e.db.conn.execute("SELECT status, req_price, filled_price, filled_volume, slippage_usd, category, "
                                 "ticket FROM orders").fetchone()

    def test_fill_records_slippage_against_trader(self):
        e, b = make_engine()
        e.startup()
        b.sim_slippage = 0.15
        e.step()
        st, req, fp, fv, slip, cat, _ = self.row(e)
        self.assertEqual((st, cat), ("FILLED", "DONE"))
        self.assertAlmostEqual(req, 2000.2)                         # BUY: ask bij versturen
        self.assertAlmostEqual(fp, 2000.35)
        self.assertAlmostEqual(slip, 0.15)                          # positief = slechter
        self.assertGreater(fv, 0)

    def test_partial_fill_logged(self):
        e, b = make_engine()
        e.startup()
        b.sim_fill_ratio = 0.5
        e.step()
        st, *_, cat, _ = self.row(e)
        if b.sent_orders[0]["volume"] >= 0.02:                      # 0.01 lot halveren kan niet
            self.assertEqual((st, cat), ("FILLED", "PARTIAL"))
            self.assertTrue(e.db.conn.execute("SELECT 1 FROM events WHERE kind='ORDER_PARTIAL'").fetchone())

    def test_requote_recorded_by_category(self):
        e, b = make_engine()
        e.startup()
        b.fail_next_order, b.fail_category = "REJECTED", "REQUOTE"
        e.step()
        st, req, *_ , cat, _ = self.row(e)
        self.assertEqual((st, cat), ("REJECTED", "REQUOTE"))
        self.assertAlmostEqual(req, 2000.2)
        self.assertEqual(len(b.sent_orders), 1)                     # geen automatische herhaling
        self.assertTrue(any("REQUOTE" in m for m in e.tg.sent))

    def test_resolve_matches_on_ticket_when_comment_overwritten(self):
        e, b = make_engine()
        e.startup()
        b.sim_comment = "broker-comment"                             # broker overschrijft de comment
        b.sim_hide_fill = True                                       # antwoord kwijt: status UNKNOWN
        e.step()
        self.assertEqual(self.row(e)[0], "UNKNOWN")
        e.last_eval_candle = None
        e.step()                                                     # verificatie via broker-historie (positie-id)
        st, *_, ticket = self.row(e)
        self.assertEqual(st, "FILLED")
        self.assertEqual(ticket, b.positions(e.magic)[0].ticket)
        self.assertEqual(len(b.sent_orders), 1)

    def test_resolve_via_history_when_position_already_closed(self):
        e, b = make_engine()
        e.startup()
        b.sim_comment, b.sim_hide_fill = "x", True
        e.step()
        t = b.positions(e.magic)[0]
        b.sim_close(t.ticket, 1990.0, "SL")
        e._resolve_pending(b.positions(e.magic), utc_now())
        st, *_, ticket = self.row(e)
        self.assertEqual((st, ticket), ("FILLED", t.ticket))
        self.assertIn(t.ticket, e.known_tickets)

    def test_pending_unknown_still_blocks(self):
        e, b = make_engine()
        e.startup()
        b.fail_next_order = "UNKNOWN"
        e.step()
        e.last_eval_candle = None
        e.step()
        self.assertEqual(len(b.sent_orders), 1)
        self.assertEqual(self.row(e)[0], "UNKNOWN")

    def test_resolve_cancelled_in_history_not_filled(self):
        e, b = make_engine()
        e.db.order_intent("CGB-q", BUY, 0.1, 1990, 2020)
        e.db.order_update("CGB-q", "UNKNOWN", order_ticket=42)
        b.order_lookup = lambda cid, t=None: {"state": "CANCELED", "position": None, "volume": 0, "price": None}
        e._resolve_pending([], utc_now())
        self.assertEqual(self.row(e)[0], "NOT_FILLED")
        b.order_lookup = lambda cid, t=None: {"state": "PENDING", "position": None, "volume": 0, "price": None}
        e.db.order_update("CGB-q", "UNKNOWN")
        e._resolve_pending([], utc_now())
        self.assertEqual(self.row(e)[0], "UNKNOWN")                  # blijft blokkeren


class KpiTest(unittest.TestCase):
    def test_kpis_and_bewijs_line(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        for i, (st, cat, slip) in enumerate([("FILLED", "DONE", 0.1), ("FILLED", "PARTIAL", 0.3),
                                             ("FILLED", "DONE", -0.1), ("REJECTED", "REQUOTE", None),
                                             ("NOT_FILLED", "NOT_FILLED", None), ("UNKNOWN", "ONBEKEND", None)]):
            db.order_intent(f"c{i}", BUY, 0.1, 1990, 2020)
            db.order_update(f"c{i}", st, slippage_usd=slip, category=cat)
        k = evidence.order_kpis(db.conn)
        self.assertEqual((k["orders"], k["gevuld"], k["open"], k["deelvullingen"]), (6, 3, 1, 1))
        self.assertAlmostEqual(k["vulgraad"], 60.0)
        self.assertEqual(k["afwijzingen"], {"REQUOTE": 1, "NOT_FILLED": 1})
        self.assertAlmostEqual(k["slip_gem"], 0.1)
        self.assertAlmostEqual(k["slip_max"], 0.3)
        self.assertEqual(evidence.order_kpis(db.conn, iso(utc_now()).replace("20", "30", 1))["orders"], 0)
        line = evidence.order_kpi_line(db.conn)
        self.assertIn("6 orders", line)
        self.assertIn("REQUOTE 1", line)
        self.assertIn("Orderafhandeling", evidence.report(db.conn))

    def test_empty(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        self.assertIn("nog geen orders", evidence.order_kpi_line(db.conn))


if __name__ == "__main__":
    unittest.main()
