"""Meerdere AI-posities (besluit eigenaar 15-12-2026): max 5, samen max 6% risico, extra posities kleiner, nooit
groter dan 2%; G1/W3/R houden hun eigen max 3; SLUIT sluit alle AI-posities."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core.models import BUY, CLOSE, SELL, Candle, Position, Signal, SymbolSpec
from data.db import Database
from risk.risk_manager import RiskManager
from strategy.ai_trader import AITrader
from tests.test_core import FakeTG

SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100.0, 0.01, 100, 0.01, 0, 0)
T0 = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)


class RiskSizeTest(unittest.TestCase):
    def test_lower_risk_never_higher(self):
        rm = RiskManager({"risk_per_trade_pct": 2.0, "max_volume_lots": 0.12})
        full, _, _ = rm.position_size(10000, 3700, 3720, SPEC)            # 2%: $200 / $2000 per lot = 0,10
        half, _, _ = rm.position_size(10000, 3700, 3720, SPEC, 1.0)
        more, _, _ = rm.position_size(10000, 3700, 3720, SPEC, 5.0)        # gevraagd 5% → toch max 2%
        self.assertAlmostEqual(full, 0.10)
        self.assertAlmostEqual(half, 0.05)
        self.assertAlmostEqual(more, 0.10)


class AIEvaluateTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(Path(tempfile.mkdtemp()) / "t.sqlite")
        self.ai = AITrader({"regels": {"aan": False}, "enabled": True, "provider": "anthropic", "max_posities": 5, "max_per_dag": 0}, self.db,
                           FakeTG(), "x", post=lambda b: {})

    def pend(self, actie="SELL"):
        self.ai.pending = {"actie": actie, "sl": 20.0, "tp": 40.0, "vertrouwen": 0.8, "reden": "x", "ts": T0,
                           "prijs": 4000.0, "tokens": (0, 0)}

    def pos(self, k):
        return Position(k, SELL, 0.05, 4000, 4020, 3960, 1, f"CGB-AI-{k}", 0.0)

    def test_up_to_five(self):
        bar = [Candle(T0 + timedelta(minutes=1), 4000, 4000, 4000, 4000, 0)]
        self.pend()
        self.assertEqual(self.ai.evaluate(bar, [self.pos(k) for k in range(4)]).action, SELL)
        self.pend()
        self.assertEqual(self.ai.evaluate(bar, [self.pos(k) for k in range(5)]).action, "HOLD")
        self.pend("SLUIT")
        self.assertEqual(self.ai.evaluate(bar, [self.pos(1), self.pos(2)]).action, CLOSE)

    def test_default_still_one(self):
        self.ai.cfg["max_posities"] = 1
        self.pend()
        bar = [Candle(T0 + timedelta(minutes=1), 4000, 4000, 4000, 4000, 0)]
        self.assertEqual(self.ai.evaluate(bar, self.pos(1)).action, "HOLD")


class ConfigCapTest(unittest.TestCase):
    def test_caps(self):
        from core.config import load_config, validate
        cfg = load_config()
        self.assertEqual(cfg["ai_trader"]["max_posities"], 10)            # eigenaar 17-12 20:36: weer zoals voorheen
        self.assertEqual(cfg["ai_trader"]["risico_per_positie_pct"], 0.5)   # 17-12: A en B elk max 0,5%
        validate(cfg)
        bad = json.loads(json.dumps(cfg, default=str))
        bad["ai_trader"]["max_posities"] = 11
        with self.assertRaises(SystemExit):
            validate(bad)
        bad["ai_trader"]["max_posities"] = 10
        bad["ai_trader"]["risico_per_positie_pct"] = 2.5
        with self.assertRaises(SystemExit):
            validate(bad)
        bad["ai_trader"]["risico_per_positie_pct"] = 0.6
        bad["ai_trader"]["max_risico_totaal_pct"] = 8
        with self.assertRaises(SystemExit):
            validate(bad)


class EngineAIMultiTest(unittest.TestCase):
    def make(self):
        import tests.test_multi_leg as T
        cfg = json.loads(json.dumps(T.CFG))
        cfg["ai_trader"] = {"enabled": False, "max_posities": 5, "max_risico_totaal_pct": 6.0, "max_per_dag": 0}
        cfg["risk"]["max_volume_lots"] = 0.12
        with mock.patch.object(T, "CFG", cfg):
            e, b = T.EngineMultiLegTest.make(None)
        return e, b

    def test_ai_cap_split_and_g1_cap_separate(self):
        from strategy.regime_r import RegimeR
        e, b = self.make()
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
        acc = b.account()
        eq = acc.equity
        # 4 AI-posities met samen ≈ 5% risico (elk 1,25%): stop 10 dollar weg → lot = 1,25% eq / (10*100)
        lot = round(0.0125 * eq / 1000, 2)
        for k in range(4):   # 24-12: AI+AIB samen max 3 per richting → 2 SELL + 2 BUY (stop 10 $ weg)
            if k < 2:
                b._pos[100 + k] = Position(100 + k, SELL, lot, 2000.0, 2010.0, 1980.0, e.magic, f"CGB-AI-{k}", 0.0)
            else:
                b._pos[100 + k] = Position(100 + k, BUY, lot, 2000.0, 1990.0, 2020.0, e.magic, f"CGB-AI-{k}", 0.0)
        # en 3 andere botposities: die mogen de AI NIET blokkeren (eigen plafond)
        for k, leg in enumerate(("G1", "R", "W3")):
            b._pos[200 + k] = Position(200 + k, BUY, 0.01, 2000.0, 1990.0, 2020.0, e.magic, f"CGB-{leg}-{k}", 0.0)
        ps = b.positions(e.magic)
        ctx = e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(timezone.utc))
        self.assertEqual(ctx.open_bot_positions, 3)                      # AI telt niet mee voor de 3
        n0 = len(b.sent_orders)
        sig = Signal(SELL, "test", datetime.now(timezone.utc), 2000.0, 2010.0, 1980.0, {"leg": "AI"})
        e._handle_signal(sig, b.tick(), acc, ps, ctx)
        last = e.db.conn.execute("SELECT outcome FROM signals ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(len(b.sent_orders), n0 + 1, last)
        vol = b.sent_orders[-1]["volume"]
        self.assertLessEqual(vol, 0.12)                                    # nooit groter dan het lotplafond
        total = RiskManager.open_risk_pct(e._ai_positions(b.positions(e.magic)), eq, e.spec)
        self.assertLessEqual(total, 6.0 + 1e-6)                            # alle AI-posities samen ≤ 6%
        # vijfde positie staat er nu: een zesde wordt geweigerd
        ps = b.positions(e.magic)
        self.assertEqual(len(e._ai_positions(ps)), 5)
        e._handle_signal(sig, b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(timezone.utc)))
        self.assertEqual(len(b.sent_orders), n0 + 1)

    def test_ai_and_aib_together_max_three_same_direction(self):
        """Veiligheid eigenaar 24-12-2026: AI en AIB samen max 3 open posities in dezelfde richting."""
        from strategy.regime_r import RegimeR
        e, b = self.make()
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
        acc = b.account()
        b._pos[300] = Position(300, SELL, 0.01, 2000.0, 2010.0, 1980.0, e.magic, "CGB-AI-a", 0.0)
        b._pos[301] = Position(301, SELL, 0.01, 2000.0, 2010.0, 1980.0, e.magic, "CGB-AIB-b", 0.0)
        b._pos[302] = Position(302, SELL, 0.01, 2000.0, 2010.0, 1980.0, e.magic, "CGB-AIB-c", 0.0)
        ps = b.positions(e.magic)
        n0 = len(b.sent_orders)
        for leg in ("AI", "AIB"):
            sig = Signal(SELL, "test", datetime.now(timezone.utc), 2000.0, 2010.0, 1980.0, {"leg": leg})
            e._handle_signal(sig, b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(timezone.utc)))
        self.assertEqual(len(b.sent_orders), n0)                            # 4e SELL geweigerd, voor AI én AIB
        last = e.db.conn.execute("SELECT outcome FROM signals ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("samen al 3 SELL", last)
        sig = Signal(BUY, "test", datetime.now(timezone.utc), 2000.0, 1990.0, 2020.0, {"leg": "AI"})
        e._handle_signal(sig, b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(timezone.utc)))
        self.assertEqual(len(b.sent_orders), n0 + 1)                        # andere richting mag wel

    def test_sluit_closes_all_ai_positions_only(self):
        from strategy.regime_r import RegimeR
        e, b = self.make()
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
        for k in range(3):
            b._pos[300 + k] = Position(300 + k, SELL, 0.02, 2000.0, 2010.0, 1980.0, e.magic, f"CGB-AI-{k}", 0.0)
        b._pos[400] = Position(400, BUY, 0.01, 2000.0, 1990.0, 2020.0, e.magic, "CGB-G1-x", 0.0)
        ps = b.positions(e.magic)
        e._handle_signal(Signal(CLOSE, "AI sluit", meta={"leg": "AI"}), b.tick(), b.account(), ps, None)
        left = {p.ticket for p in b.positions(e.magic)}
        self.assertEqual(left, {400})


class TenSmallPositionsTest(unittest.TestCase):
    """Eigenaar 15-12 15:58: 'AI mag ook 10 posities openen van kleinere marges'."""

    def make(self, margin_per_lot=None):
        import tests.test_multi_leg as T
        cfg = json.loads(json.dumps(T.CFG))
        cfg["ai_trader"] = {"enabled": False, "max_posities": 10, "max_risico_totaal_pct": 6.0, "max_per_dag": 0,
                            "risico_per_positie_pct": 0.6, "marge_reserve_pct": 20,
                            "max_samen_per_richting": 99}   # alleen hier: test van de oude risicologica (op de pc: 3)
        cfg["risk"]["max_volume_lots"] = 0.12
        with mock.patch.object(T, "CFG", cfg):
            e, b = T.EngineMultiLegTest.make(None)
        b.sim_margin_per_lot = margin_per_lot
        from strategy.regime_r import RegimeR
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
        return e, b

    def fire(self, e, b):
        ps = b.positions(e.magic)
        acc = b.account()
        sig = Signal(SELL, "test", datetime.now(timezone.utc), 2000.0, 2010.0, 1980.0, {"leg": "AI"})
        e._handle_signal(sig, b.tick(), acc, ps, e._risk_ctx(acc, ps, b.tick(), "OPEN", datetime.now(timezone.utc)))

    def test_ten_positions_each_small_total_within_6pct_eleventh_refused(self):
        e, b = self.make()
        eq = b.account().equity
        for k in range(12):
            self.fire(e, b)
        ai = e._ai_positions(b.positions(e.magic))
        self.assertEqual(len(ai), 10)                                       # elfde en twaalfde geweigerd
        for p in ai:
            self.assertLessEqual(RiskManager.open_risk_pct([p], eq, e.spec), 0.6 + 1e-6)   # elk ≤ 0,6%
        self.assertLessEqual(RiskManager.open_risk_pct(ai, eq, e.spec), 6.0 + 1e-6)        # samen ≤ 6%

    def test_lot_shrinks_to_free_margin_and_keeps_buffer(self):
        eq = 10000.0
        # 1 lot kost 80.000 marge (zoals live, hefboom ~1:4): vrij 10.000, buffer 20% = 2.000 → ruimte 8.000 → 0,10 lot
        e, b = self.make(margin_per_lot=80000.0)
        b.equity = eq
        acc = b.account()
        vol, money, why = e._fit_margin(SELL, 0.30, 300.0, acc, 2000.0, 2010.0)
        self.assertAlmostEqual(vol, 0.10)
        self.assertAlmostEqual(money, 100.0)                                 # risico schaalt mee omlaag
        # te weinig ruimte voor zelfs 0,01 lot → geen order, duidelijke reden
        b.equity = 900.0                                                       # ruimte 720 < 800 (0,01 lot)
        vol, _, why = e._fit_margin(SELL, 0.05, 50.0, b.account(), 2000.0, 2010.0)
        self.assertIsNone(vol)
        self.assertIn("te weinig vrije marge", why)

    def test_unknown_margin_changes_nothing(self):
        e, b = self.make(None)
        self.assertEqual(e._fit_margin(SELL, 0.05, 50.0, b.account(), 2000.0, 2010.0), (0.05, 50.0, "OK"))


if __name__ == "__main__":
    unittest.main()
