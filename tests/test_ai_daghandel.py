"""Poot AIDAG — eigen AI-daghandelpositie (besluit eigenaar 16-12-2026 16:22): de AI kiest één keer per handelsdag zelf
moment en richting; DAG-regels (0,01 lot, €25-stop incl. kosten, meeloop vanaf +€25, uit 16:50 NY, blokkade bij −€50
opgeteld tot /aidag_vrijgeven); los van de gewone AI-grenzen en apart gemeten."""
import json
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core.config import ROOT, validate
from core.engine import Engine
from core.models import BUY, CLOSE, HOLD, SELL, Candle, ClosedTrade, Position, Signal, SymbolSpec
from core.timeutil import NY_TZ
from data.db import Database
from mt5.sim_adapter import SimBroker
from risk.risk_manager import RiskManager
from strategy import daghandel as D
from strategy.ai_daghandel import AIDagLeg
from strategy.ai_trader import DECISION_SCHEMA, SYSTEM, AITrader, day_choice
from strategy.multi_leg import MultiLegStrategy
from strategy.winstbescherming import ProfitGuard
from strategy.winststop import ProfitLock
from tests.test_ai_learning import resp
from tests.test_core import FakeTG, market

UTC = timezone.utc
CFG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
CFG["risk"]["risk_per_trade_pct"] = 2.0          # mechaniek toetsen los van de actuele pc-instellingen (zoals test_multi_leg)
CFG["strategy"]["r_enabled"] = True
SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100.0, 0.01, 100, 0.01, 0, 0)
ACFG = {"enabled": True, "laatste_instap_ny": "12:00", "volume_lot": 0.01, "max_dagverlies_eur": 25.0,
        "blokkade_eur": 50.0, "meeloop_vanaf_eur": 25.0}
AICFG = {"enabled": True, "provider": "anthropic", "max_posities": 10, "max_per_dag": 0, "afkoelen_minuten": 0}


def ny(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=NY_TZ).astimezone(UTC)


def bar(now_utc, px=4000.0):
    """Laatste afgeronde M1-candle zodat 'nu' (open + 1 min) = now_utc."""
    return [Candle(now_utc - timedelta(minutes=1), px, px, px, px)]


def make(ai_cfg=None, **kw):
    db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
    ai = AITrader({**AICFG, **(ai_cfg or {})}, db, FakeTG(), "sk-test", post=lambda b: {})
    return AIDagLeg({**ACFG, **kw}, db, FakeTG(), ai), ai, db


def pending(now, daghandel="BUY", actie="NIETS", kb=0.8, vb=0.2, kansen=None):
    return {"actie": actie, "sl": 20.0, "tp": 40.0, "vertrouwen": max(kb, vb), "reden": "test", "ts": now - timedelta(minutes=1),
            "prijs": 4000.0, "tokens": (0, 0), "spread": 0.2, "daghandel": daghandel,
            "scores": {"BUY": kb, "SELL": vb}, "koop_score": kb, "verkoop_score": vb,
            "kansen_n": kansen or {"BUY": 2, "SELL": 2}}


def filled(db, cid, ticket, at):
    """AIDAG/DAG-order als gevuld vastleggen op tijdstip `at` (UTC)."""
    db.order_intent(cid, BUY, 0.01, 3975.0, 0.0)
    db.order_update(cid, "FILLED", ticket, 4000.0)
    db._x("UPDATE orders SET ts_utc=? WHERE client_id=?", (D.iso(at), cid))


def run(leg, ai, now, ai_positions=None, aidag_pos=None, **kw):
    """Eén engine-minuut: eerst het AI-besluit (gewone poot), dan de AIDAG-poot."""
    ai.pending = pending(now, **kw)
    s_ai = ai.evaluate(bar(now), ai_positions)
    return s_ai, leg.evaluate(bar(now), aidag_pos)


def status(db):
    return db.conn.execute("SELECT status, daghandel, daghandel_status FROM ai_decisions ORDER BY id DESC LIMIT 1").fetchone()


class ChoiceTest(unittest.TestCase):
    def test_schema_and_prompt(self):
        self.assertEqual(DECISION_SCHEMA["properties"]["daghandel"]["enum"], ["BUY", "SELL", "NIETS"])
        self.assertIn("daghandel", DECISION_SCHEMA["required"])                       # Ollama moet hem invullen
        self.assertIn('"daghandel": "BUY|SELL|NIETS"', SYSTEM)
        self.assertIn("ONE day-trade position", SYSTEM)

    def test_missing_or_invalid_field_is_niets(self):
        self.assertEqual(day_choice({"actie": "BUY"}), "NIETS")
        self.assertEqual(day_choice({"daghandel": "misschien"}), "NIETS")
        self.assertEqual(day_choice({"daghandel": "sell"}), "SELL")
        self.assertEqual(day_choice(None), "NIETS")

    def test_parsed_from_model_answer(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        replies = [{"actie": "NIETS", "koop_score": 0.3, "verkoop_score": 0.75, "stop": "middel", "doel_x": 2,
                    "reden": "x", "daghandel": "SELL"},
                   {"actie": "NIETS", "koop_score": 0.3, "verkoop_score": 0.75, "stop": "middel", "doel_x": 2, "reden": "x"}]
        ai = AITrader(AICFG, db, FakeTG(), "sk", post=lambda b: resp(replies.pop(0)))
        now = ny(2026, 12, 15, 9, 0)
        got = []
        for _ in range(2):
            ai.ask_async(now, {"prijs": {"mid": 4000.0}, "kansen": {"koop": [], "verkoop": ["a"]}, "spread": 0.2})
            for _ in range(300):
                if not ai._busy:
                    break
                time.sleep(0.01)
            got.append((ai.pending["daghandel"], ai.pending["scores"]))
            ai.pending = None
        self.assertEqual(got[0], ("SELL", {"BUY": 0.3, "SELL": 0.75}))
        self.assertEqual(got[1][0], "NIETS")                                         # veld ontbreekt → NIETS

    def test_niets_gives_no_entry(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)
        s_ai, s = run(L, ai, now, daghandel="NIETS")
        self.assertEqual(s.action, HOLD)
        self.assertEqual(status(db)[1:], ("NIETS", None))


class EntryRulesTest(unittest.TestCase):
    def test_entry_and_max_one_per_trading_day(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)                                                   # di 09:00 NY
        _, s = run(L, ai, now)
        self.assertEqual((s.action, s.meta["leg"], s.tp), (BUY, "AIDAG", 0.0))
        self.assertEqual(status(db), ("niets", "BUY", "instap"))                      # gewone AI: niets; AIDAG: instap
        filled(db, "CGB-AIDAG-abc", 77, now)
        _, s = run(L, ai, now + timedelta(hours=1), daghandel="SELL", kb=0.2, vb=0.8)
        self.assertEqual(s.action, HOLD)
        self.assertIn("max 1 per handelsdag", status(db)[2])
        _, s = run(L, ai, ny(2026, 12, 15, 18, 30))                                    # 18:30 NY = handelsdag woensdag
        self.assertEqual(s.action, BUY)

    def test_dag_order_does_not_count_for_aidag_and_vice_versa(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)
        day = D.trading_day(now)
        filled(db, "CGB-DAG-abc", 5, now)
        self.assertFalse(L.traded_on(day))
        dag = D.DagLeg({"instap": "newyork"}, db)
        self.assertTrue(dag.traded_on(day))
        db._x("DELETE FROM orders WHERE client_id='CGB-DAG-abc'")
        filled(db, "CGB-AIDAG-x", 6, now)
        self.assertTrue(L.traded_on(day))
        self.assertFalse(dag.traded_on(day))

    def test_window_until_12_ny_winter_and_summer(self):
        L, ai, db = make()
        self.assertEqual(run(L, ai, ny(2026, 12, 15, 11, 59))[1].action, BUY)
        _, s = run(L, ai, ny(2026, 12, 15, 12, 0))
        self.assertEqual(s.action, HOLD)
        self.assertIn("na 12:00 NY", status(db)[2])
        self.assertEqual(run(L, ai, ny(2026, 12, 15, 16, 55))[1].action, HOLD)        # dagpauze-kant
        self.assertEqual(run(L, ai, ny(2026, 12, 19, 10, 0))[1].action, HOLD)         # zaterdag
        self.assertIn("weekend", status(db)[2])
        self.assertEqual(run(L, ai, ny(2026, 12, 18, 18, 30))[1].action, HOLD)        # vrijdagavond → geen handelsdag
        # 16:30 UTC: winter = 11:30 NY (mag), zomer = 12:30 NY (mag niet) — NY-tijd incl. zomertijd
        L2, ai2, _ = make()
        self.assertEqual(run(L2, ai2, datetime(2026, 12, 16, 16, 30, tzinfo=UTC))[1].action, BUY)
        L3, ai3, db3 = make()
        self.assertEqual(run(L3, ai3, datetime(2026, 7, 14, 16, 30, tzinfo=UTC))[1].action, HOLD)
        self.assertEqual(run(L3, ai3, datetime(2026, 7, 14, 15, 59, tzinfo=UTC))[1].action, BUY)

    def test_direction_must_match_stronger_score_and_r1_r2(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)
        _, s = run(L, ai, now, daghandel="SELL", kb=0.8, vb=0.2)
        self.assertEqual(s.action, HOLD)
        self.assertIn("sterkste score", status(db)[2])
        _, s = run(L, ai, now, kb=0.6, vb=0.2)                                       # R1: < 0,65
        self.assertIn("R1", status(db)[2])
        _, s = run(L, ai, now, kb=0.75, vb=0.6)                                      # R1: marge < 0,20
        self.assertIn("R1", status(db)[2])
        _, s = run(L, ai, now, kansen={"BUY": 0, "SELL": 3})                         # R2
        self.assertEqual(s.action, HOLD)
        self.assertIn("R2", status(db)[2])
        _, s = run(L, ai, now, daghandel="SELL", kb=0.1, vb=0.9)
        self.assertEqual(s.action, SELL)

    def test_independent_of_ai_limits_and_r7(self):
        L, ai, db = make({"max_posities": 2})
        now = ny(2026, 12, 15, 9, 0)
        sells = [Position(k, SELL, 0.05, 4000, 4020, 3960, 1, f"CGB-AI-{k}", 0.0) for k in range(2)]
        s_ai, s = run(L, ai, now, ai_positions=sells, actie="BUY")                   # AI vol (max 2) + R7 tegen BUY
        self.assertEqual(s_ai.action, HOLD)
        self.assertEqual(s.action, BUY)
        L, ai, db = make()
        db._x("INSERT INTO ai_decisions(ts_utc, actie, status) VALUES(?,?,?)",
              (D.iso(now - timedelta(minutes=5)), "SELL", "instap"))                  # R4: AI net ingestapt
        s_ai, s = run(L, ai, now, ai_positions=[Position(9, SELL, 0.05, 4000, 4020, 3960, 1, "CGB-AI-9", 0.0)],
                      actie="SELL", kb=0.1, vb=0.9, daghandel="SELL")
        self.assertEqual(s_ai.action, HOLD)
        self.assertIn("R4", status(db)[0])
        self.assertEqual(s.action, SELL)
        # andersom: een AIDAG-positie/order telt niet voor de AI (posities, R4, daglimiet, R6)
        self.assertEqual(Engine._ai_positions([Position(1, BUY, 0.01, 4000, 3975, 0, 1, "CGB-AIDAG-x", 0.0)]), [])
        db.order_intent("CGB-AIDAG-y", BUY, 0.01, 3975.0, 0.0)
        db.order_update("CGB-AIDAG-y", "FILLED", 8, 4000.0)
        db._x("INSERT INTO trades(ticket, side, price_open, price_close, close_utc) VALUES(?,?,?,?,?)",
              (8, "BUY", 4000.0, 3975.0, D.iso(now)))
        self.assertEqual(ai.ai_r_today(now + timedelta(hours=1)), 0.0)
        n = db.conn.execute("SELECT COUNT(*) FROM orders WHERE client_id LIKE 'CGB-AI-%'").fetchone()[0]
        self.assertEqual(n, 0)
        self.assertEqual(db.conn.execute("SELECT COUNT(*) FROM ai_decisions WHERE status='instap'").fetchone()[0], 1)

    def test_blocked_and_daily_loss(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)
        L.record_close(1, -26.0, now - timedelta(days=1))
        L.record_close(2, -25.0, now - timedelta(hours=1))
        self.assertTrue(L.blocked())
        _, s = run(L, ai, now)
        self.assertEqual(s.action, HOLD)
        self.assertIn("GEBLOKKEERD", status(db)[2])
        L.unblock()
        _, s = run(L, ai, now)
        self.assertIn("dagverlies", status(db)[2])                                    # −€25 vandaag
        self.assertEqual(run(L, ai, ny(2026, 12, 16, 9, 0))[1].action, BUY)

    def test_stale_decision_no_entry(self):
        L, ai, db = make()
        now = ny(2026, 12, 15, 9, 0)
        ai.pending = {**pending(now), "ts": now - timedelta(minutes=20)}
        ai.evaluate(bar(now), None)
        self.assertEqual(L.evaluate(bar(now)).action, HOLD)
        self.assertEqual(status(db)[2], "verlopen")


class PositionTest(unittest.TestCase):
    def pos(self, side=BUY, profit=0.0, ticket=11, comment="CGB-AIDAG-t"):
        return Position(ticket, side, 0.01, 4000.0, 3975.0 if side == BUY else 4025.0, 0.0, 1, comment, profit,
                        open_utc=ny(2026, 12, 15, 9, 0))

    def test_exit_1650_ny(self):
        L, ai, db = make()
        p = self.pos()
        self.assertEqual(L.evaluate(bar(ny(2026, 12, 15, 16, 49)), p).action, HOLD)
        s = L.evaluate(bar(ny(2026, 12, 15, 16, 50)), p)
        self.assertEqual((s.action, s.meta["leg"]), (CLOSE, "AIDAG"))

    def test_trailing_reuses_dag_rule(self):
        L, ai, db = make()
        orig = lambda p: 3975.0
        self.assertEqual(L.trail_plan([self.pos(profit=20.0)], NS(bid=4020.0, ask=4020.2), 1.05, SPEC, orig), [])
        out = L.trail_plan([self.pos(profit=26.4)], NS(bid=4026.4, ask=4026.6), 1.05, SPEC, orig)
        self.assertAlmostEqual(out[0][1], 4001.4)                                      # zelfde als DAG
        self.assertIsNotNone(db.get("aidag_orig_11"))
        self.assertIsNone(db.get("dag_orig_11"))
        self.assertEqual(L.trail_plan([self.pos(profit=99.0, comment="CGB-DAG-t")], NS(bid=4050.0, ask=4050.2), 1.05,
                                      SPEC, orig), [])                                 # DAG-positie: niet van AIDAG
        dag = D.DagLeg({"instap": "newyork"}, db)
        self.assertEqual(dag.trail_plan([self.pos(profit=99.0)], NS(bid=4050.0, ask=4050.2), 1.05, SPEC, orig), [])

    def test_winststop_and_winstbescherming_exclude_aidag(self):
        db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        lock = ProfitLock(db, {"enabled": True, "activeren_eur": 60, "vastzetten_eur": 50, "poten": None})
        p = Position(1, BUY, 0.12, 2000.0, 1990.0, 0.0, 1, "CGB-AIDAG-x", 200.0)
        self.assertEqual(lock.plan([p], NS(bid=2020, ask=2020.2), None, SPEC), [])
        guard = ProfitGuard(db, {"enabled": True, "drempel_eur": 50})
        m1 = [Candle(datetime(2026, 12, 16, 14, 0, tzinfo=UTC), 2020, 2021, 2015, 2018),
              Candle(datetime(2026, 12, 16, 14, 1, tzinfo=UTC), 2018, 2019, 2010, 2011)]
        with mock.patch.object(ProfitGuard, "indicators", lambda *a: ["test"]):
            self.assertEqual(guard.check([p], m1, [], None), [])


class EngineTest(unittest.TestCase):
    def make(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["data"]["sessions_server_time"] = {d: [["00:00", "24:00"]] for d in market.DAYS}
        cfg["alerts"] = {"short_glitch_seconds": 0}
        cfg["ai_trader"]["enabled"] = True
        cfg["oefenarena"]["enabled"] = False
        cfg["daghandel"]["enabled"] = False
        cfg["ai_daghandel"] = dict(ACFG)
        b = SimBroker()
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        for tf, sec in (("M1", 60), ("M5", 300), ("M15", 900)):
            b.set_candles(tf, [Candle(now - timedelta(seconds=sec * k), 4000, 4001, 3999, 4000) for k in range(200, 0, -1)])
        b.set_tick(4000.0, 4000.2)
        e = Engine(cfg, b, Database(Path(tempfile.mkdtemp()) / "t.sqlite"), FakeTG(), MultiLegStrategy(cfg["strategy"]),
                   RiskManager(cfg["risk"]))
        e.ai.should_ask = lambda now: False                                            # geen Ollama in de test
        e.strategy.g1w3.evaluate = lambda *a, **k: Signal(HOLD, "test")
        e.strategy.r.evaluate = lambda *a, **k: Signal(HOLD, "test", meta={"leg": "R"})
        self.assertIsNotNone(e.aidag)
        self.assertIs(e.strategy.aidag, e.aidag)
        self.assertIsNone(e.dag)
        return e, b

    def sig(self, side=BUY):
        return Signal(side, "AIDAG test", datetime.now(UTC), 4000.0, 3972.0, 0.0, {"leg": "AIDAG"})

    def handle(self, e, b, sig):
        acc, ps = b.account(), b.positions(e.magic)
        e._handle_signal(sig, b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(UTC)))

    def test_order_fixed_volume_euro_stop_no_tp_next_to_ai_positions(self):
        e, b = self.make()
        self.assertTrue(e.startup())
        for k in (1, 2, 3):                                                            # gewone AI-posities (SELL)
            b._pos[k] = Position(k, SELL, 0.01, 4000.0, 4020.0, 3960.0, e.magic, f"CGB-AI-{k}", 0.0)
        self.handle(e, b, self.sig(BUY))                                               # BUY tegen de AI in: geen R7
        self.assertEqual(len(b.sent_orders), 1)
        o = b.sent_orders[0]
        self.assertEqual((o["volume"], o["tp"]), (0.01, 0.0))
        self.assertTrue(o["comment"].startswith("CGB-AIDAG-"))
        self.assertAlmostEqual(4000.2 - o["sl"], D.stop_distance(4000.2, 0.01, 0.2, b.spec, 1.05, 25.0), places=2)
        legs = e._legs(b.positions(e.magic))
        self.assertIn("AIDAG", legs)
        self.assertEqual(len(e._ai_positions(b.positions(e.magic))), 3)                # AIDAG niet bij de AI

    def test_normal_engine_checks_apply(self):
        e, b = self.make()
        e.startup()
        b.set_tick(4000.0, 4001.0)                                                     # spread te groot
        self.handle(e, b, self.sig())
        e.paused = True
        b.set_tick(4000.0, 4000.2)
        self.handle(e, b, self.sig())
        e.paused = False
        b.demo = False                                                                 # live-blokkade
        self.handle(e, b, self.sig())
        self.assertEqual(b.sent_orders, [])

    def test_trailing_in_step_without_winststop(self):
        e, b = self.make()
        e.startup()
        e.aidag.evaluate = lambda *a, **k: Signal(HOLD, "test", meta={"leg": "AIDAG"})
        b._pos[5] = Position(5, BUY, 0.01, 4000.0, 3975.0, 0.0, e.magic, "CGB-AIDAG-abc", 10.0)
        e.known_tickets.add(5)
        e.db.order_intent("CGB-AIDAG-abc", BUY, 0.01, 3975.0, 0.0)
        e.step()
        self.assertEqual(b.positions(e.magic)[0].sl, 3975.0)
        b._pos[5] = replace(b._pos[5], profit=300.0)
        b.set_tick(4300.0, 4300.2)
        e.last_eval_candle = None
        e.step()
        self.assertAlmostEqual(b.positions(e.magic)[0].sl, 4275.0)
        self.assertFalse(e.db.conn.execute("SELECT COUNT(*) FROM events WHERE kind='WINSTSTOP'").fetchone()[0])
        self.assertTrue(e.db.conn.execute("SELECT COUNT(*) FROM events WHERE kind='AIDAG_MEELOOP'").fetchone()[0])

    def test_own_ledger_block_release_and_measurement(self):
        e, b = self.make()
        e.startup()
        for i in (1, 2):
            e.db.order_intent(f"CGB-AIDAG-{i:03d}", BUY, 0.01, 3974.0, 0.0)
            e.db.order_update(f"CGB-AIDAG-{i:03d}", "FILLED", 100 + i, 4000.0)
            b._closed[100 + i] = ClosedTrade(100 + i, BUY, 0.01, 4000.0, 3974.0, -26.0, 0.0, -0.25, datetime.now(UTC), "SL")
            e._record_close(b._closed[100 + i])
        self.assertAlmostEqual(e.aidag.since_release(), round(2 * -26.25 / 1.05, 2), places=2)
        self.assertTrue(e.aidag.blocked())
        self.assertFalse(e.db.get("dag_blokkade", False))                              # DAG-boekhouding apart
        self.assertTrue(any("AI-DAGHANDEL GEBLOKKEERD" in m for m in e.tg.sent))
        self.assertIn("Geblokkeerd: JA", e.handle_command("/aidag"))
        e.tg.commands.put("/aidag_vrijgeven")
        e._process_commands()
        self.assertFalse(e.aidag.blocked())
        self.assertIn("AI-daghandel (AIDAG) vrijgegeven", e.tg.sent[-1])
        from core import evidence
        from tools.dashboard import leg_of
        self.assertEqual(len(evidence.bot_trades(e.db.conn)["AIDAG"]), 2)
        rep = evidence.report(e.db.conn)
        self.assertIn("Bot AIDAG: n 2", rep)
        self.assertIn("AI-daghandel (AIDAG, ONBEWEZEN): n 2 · gem", rep)
        self.assertEqual(leg_of("CGB-AIDAG-abc", True), "AIDAG")

    def test_ai_and_aidag_signals_in_one_minute(self):
        e, b = self.make()
        now = ny(2026, 12, 15, 9, 0)
        e.ai.pending = pending(now, actie="NIETS", daghandel="BUY")
        sigs = e.strategy.evaluate_all(bar(now), [], [], [], {})
        legs = {s.meta.get("leg"): s.action for s in sigs}
        self.assertEqual((legs["AI"], legs["AIDAG"]), (HOLD, BUY))

    def test_release_marks_blocked(self):
        e, b = self.make()
        e.startup()
        now = ny(2026, 12, 15, 9, 0)
        e.ai.pending = pending(now)
        e.ai.evaluate(bar(now), None)
        sig = e.aidag.evaluate(bar(now))
        e.paused = True
        self.handle(e, b, sig)
        self.assertEqual(b.sent_orders, [])
        self.assertIn("geblokkeerd", status(e.db)[2])

    def test_config(self):
        validate(json.loads(json.dumps(CFG)))
        a = CFG["ai_daghandel"]
        self.assertEqual((a["enabled"], a["laatste_instap_ny"], a["volume_lot"], a["max_dagverlies_eur"], a["blokkade_eur"],
                          a["meeloop_vanaf_eur"]), (False, "12:00", 0.01, 25.0, 50.0, 25.0))   # uit sinds 17-12 (eigenaar)
        self.assertIn("_uitleg", a)
        for k, v in (("laatste_instap_ny", "13:00"), ("laatste_instap_ny", "x"), ("volume_lot", 0.2),
                     ("max_dagverlies_eur", 30), ("blokkade_eur", 60), ("enabled", "ja")):
            bad = json.loads(json.dumps(CFG))
            bad["ai_daghandel"][k] = v
            with self.assertRaises(SystemExit, msg=k):
                validate(bad)


if __name__ == "__main__":
    unittest.main()
