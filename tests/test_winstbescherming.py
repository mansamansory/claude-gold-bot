"""Winstbescherming AI-posities (regel eigenaar 15-12-2026): ≥ €50 netto + aanwijzing + M1-bevestiging."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core.models import BUY, SELL, Candle, Position
from data.db import Database
from strategy.winstbescherming import ProfitGuard, m1_confirms, net_eur

T0 = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)


def db():
    return Database(Path(tempfile.mkdtemp()) / "t.sqlite")


def pos(side=BUY, profit=60.0, comment="CGB-AI-abc", vol=0.12, tp=0.0, ticket=7):
    return Position(ticket, side, vol, 2000.0, 1990.0 if side == BUY else 2010.0, tp, 1, comment, profit)


def m1(last_against: bool, side=BUY):
    """Twee M1-candles; de laatste sluit tegen de positie in en voorbij de vorige (bevestiging) of juist niet."""
    prev = Candle(T0, 2005, 2006, 2004, 2005.5, 0)
    if side == BUY:
        last = Candle(T0 + timedelta(minutes=1), 2005, 2005.2, 2003, 2003.5, 0) if last_against else \
            Candle(T0 + timedelta(minutes=1), 2005, 2006.5, 2004.8, 2006.2, 0)
    else:
        last = Candle(T0 + timedelta(minutes=1), 2005, 2007, 2004.8, 2006.6, 0) if last_against else \
            Candle(T0 + timedelta(minutes=1), 2005, 2005.2, 2003.9, 2004.1, 0)
    return [prev, last]


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.g = ProfitGuard(db(), {"enabled": True, "drempel_eur": 50, "terugval": 0.30})

    def test_net_includes_commission_and_eur_conversion(self):
        p = pos(profit=60.0)
        self.assertAlmostEqual(net_eur(p, None), 60.0 - 0.84, places=2)
        self.assertAlmostEqual(net_eur(p, 1.10), (60.0 - 0.84) / 1.10, places=2)

    def test_closes_after_giveback_with_m1_confirmation(self):
        self.g.check([pos(profit=100.0)], m1(False), [], None)              # piek ≈ €99
        out = self.g.check([pos(profit=65.0)], m1(True), [], None)          # ≈ €64: −35% en nog ≥ €50
        self.assertEqual(len(out), 1)
        self.assertIn("teruggezakt", out[0][1])
        self.assertIn("M1", out[0][1])

    def test_no_close_without_m1_confirmation(self):
        self.g.check([pos(profit=100.0)], m1(False), [], None)
        self.assertEqual(self.g.check([pos(profit=65.0)], m1(False), [], None), [])

    def test_never_below_threshold(self):
        self.g.check([pos(profit=80.0)], m1(False), [], None)
        self.assertEqual(self.g.check([pos(profit=45.0)], m1(True), [], None), [])    # < €50: regel geldt niet

    def test_only_ai_positions(self):
        self.g.check([pos(profit=100.0, comment="CGB-G1-x")], m1(False), [], None)
        self.assertEqual(self.g.check([pos(profit=65.0, comment="CGB-G1-x")], m1(True), [], None), [])
        self.assertEqual(self.g.check([pos(profit=65.0, comment="handmatig")], m1(True), [], None), [])

    def test_no_indicator_no_close(self):
        self.assertEqual(self.g.check([pos(profit=90.0)], m1(True), [], None), [])   # op de piek, niets verzwakt

    def test_sell_side_and_weak_m5_candles(self):
        down = [Candle(T0, 2100 - 2 * i, 2100.1 - 2 * i, 2097.8 - 2 * i, 2098 - 2 * i, 0) for i in range(27)]
        weak = [Candle(T0, 2046 - 0.3 * i, 2046.2 - 0.3 * i, 2045.6 - 0.3 * i, 2045.7 - 0.3 * i, 0) for i in range(3)]
        out = self.g.check([pos(side=SELL, profit=70.0)], m1(True, SELL), down + weak, None)
        self.assertEqual(len(out), 1)
        self.assertIn("verzwakken", out[0][1])

    def test_skip_when_tp_is_being_hit(self):
        self.g.check([pos(profit=100.0, tp=2006.0)], m1(False), [], None)
        self.assertEqual(self.g.check([pos(profit=65.0, tp=2005.0)], m1(True), [], None), [])   # hoog 2005,2 raakt TP

    def test_m1_confirmation_rules(self):
        self.assertTrue(m1_confirms(pos(side=BUY), m1(True, BUY)))
        self.assertFalse(m1_confirms(pos(side=BUY), m1(False, BUY)))
        self.assertTrue(m1_confirms(pos(side=SELL), m1(True, SELL)))
        self.assertFalse(m1_confirms(pos(side=SELL), m1(False, SELL)))

    def test_disabled(self):
        g = ProfitGuard(db(), {"enabled": False})
        g.check([pos(profit=100.0)], m1(False), [], None)
        self.assertEqual(g.check([pos(profit=65.0)], m1(True), [], None), [])


class EngineGuardTest(unittest.TestCase):
    def test_engine_closes_ai_position_and_reports(self):
        from tests.test_multi_leg import EngineMultiLegTest
        from strategy.regime_r import RegimeR
        with mock.patch("tests.test_multi_leg.CFG", json.loads(json.dumps(__import__("tests.test_multi_leg",
                                                                              fromlist=["CFG"]).CFG))) as cfg:
            cfg["ai_trader"] = {"enabled": False}
            cfg["winstbescherming"] = {"enabled": True, "drempel_eur": 50, "terugval": 0.3}
            e, b = EngineMultiLegTest.make(None)
        self.assertIsNotNone(e.guard)
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
            b._pos[5] = Position(5, BUY, 0.12, 1990.0, 1980.0, 2030.0, e.magic, "CGB-AI-abc", 100.0)
            b._pos[6] = Position(6, BUY, 0.12, 1990.0, 1980.0, 2030.0, e.magic, "CGB-G1-abc", 100.0)
            e.known_tickets.update({5, 6})
            e.guard.check(b.positions(e.magic), [], [], None)            # piek vastleggen
            from dataclasses import replace
            b._pos[5] = replace(b._pos[5], profit=65.0)
            b._pos[6] = replace(b._pos[6], profit=65.0)
            now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
            m1s = [Candle(now - timedelta(minutes=k), 2000, 2001, 1999, 2000) for k in range(200, 2, -1)]
            m1s += [Candle(now - timedelta(minutes=2), 2000, 2001, 1999.5, 2000.5),
                    Candle(now - timedelta(minutes=1), 2000.5, 2000.6, 1998.0, 1998.5)]
            b.set_candles("M1", m1s)
            e.last_eval_candle = None
            e.step()
        left = {p.ticket for p in b.positions(e.magic)}
        self.assertNotIn(5, left)                       # AI-positie gesloten
        self.assertIn(6, left)                          # G1 nooit aangeraakt
        self.assertTrue(any("winstbescherming" in m for m in e.tg.sent))


if __name__ == "__main__":
    unittest.main()
