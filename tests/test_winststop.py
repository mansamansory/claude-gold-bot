"""Meebewegende winststop (regel eigenaar 15-12-2026): ≥ €60 → stop op +€50 netto, daarna 70% van de piek."""
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core.models import BUY, SELL, Position, SymbolSpec
from data.db import Database
from strategy.winststop import ProfitLock

SPEC = SymbolSpec("XAUUSD", 2, 0.01, 0.01, 1.0, 100.0, 0.01, 100, 0.01, 0, 0)


def lock(**cfg):
    base = {"enabled": True, "activeren_eur": 60, "vastzetten_eur": 50, "meenemen_deel": 0.7, "min_stap_prijs": 0.2}
    base.update(cfg)
    return ProfitLock(Database(Path(tempfile.mkdtemp()) / "t.sqlite"), base)


def pos(side=BUY, profit=0.0, sl=1990.0, vol=0.12, ticket=1, comment="CGB-G1-abc"):
    return Position(ticket, side, vol, 2000.0, sl, 2050.0 if side == BUY else 1950.0, 1, comment, profit)


def net_at(p, price):
    sgn = 1 if p.side == BUY else -1
    return (price - p.price_open) * sgn * p.volume * 100 - 7.0 * p.volume


class LockMathTest(unittest.TestCase):
    def test_not_active_below_60(self):
        self.assertEqual(lock().plan([pos(profit=59.0)], NS(bid=2005, ask=2005.2), None, SPEC), [])

    def test_buy_locks_exactly_50_net(self):
        out = lock().plan([pos(profit=61.0)], NS(bid=2005.1, ask=2005.3), None, SPEC)
        self.assertEqual(len(out), 1)
        sl = out[0][1]
        self.assertGreaterEqual(net_at(pos(), sl), 50.0 - 1e-6)          # nooit minder dan €50 vast
        self.assertLess(net_at(pos(), sl), 50.0 + 1.3)                    # en niet meer dan één tick erboven

    def test_sell_and_eur_conversion(self):
        out = lock().plan([pos(side=SELL, profit=70.0, sl=2010.0)], NS(bid=1994, ask=1994.2), 1.10, SPEC)
        sl = out[0][1]
        self.assertLess(sl, 2000.0)
        self.assertGreaterEqual(net_at(pos(side=SELL), sl) / 1.10, 50.0 - 1e-6)

    def test_trails_to_70_percent_of_peak_and_never_back(self):
        L = lock()
        t = NS(bid=2020, ask=2020.2)
        p = pos(profit=200.0)                                            # piek ≈ €199 → vast 70% ≈ €139
        sl1 = L.plan([p], t, None, SPEC)[0][1]
        self.assertGreaterEqual(net_at(p, sl1), 0.7 * (200 - 0.84) - 1e-6)
        p2 = replace(p, profit=120.0, sl=sl1)                            # winst zakt: stop mag NIET terug
        self.assertEqual(L.plan([p2], NS(bid=2010, ask=2010.2), None, SPEC), [])

    def test_small_improvements_skipped(self):
        L = lock()
        p = pos(profit=61.0)
        sl = L.plan([p], NS(bid=2005.1, ask=2005.3), None, SPEC)[0][1]
        self.assertEqual(L.plan([replace(p, sl=sl, profit=62.0)], NS(bid=2005.2, ask=2005.4), None, SPEC), [])

    def test_respects_broker_min_distance(self):
        spec = replace(SPEC, stops_level_points=500)                     # 5,00 dollar minimale afstand
        self.assertEqual(lock().plan([pos(profit=61.0)], NS(bid=2005.1, ask=2005.3), None, spec), [])

    def test_leg_selection(self):
        L = lock(poten=["AI", "R", "W3"])
        self.assertEqual(L.plan([pos(profit=99.0, comment="CGB-G1-x")], NS(bid=2008, ask=2008.2), None, SPEC), [])
        self.assertEqual(len(L.plan([pos(profit=99.0, comment="CGB-AI-x")], NS(bid=2008, ask=2008.2), None, SPEC)), 1)

    def test_disabled(self):
        self.assertEqual(lock(enabled=False).plan([pos(profit=99.0)], NS(bid=2008, ask=2008.2), None, SPEC), [])


class SettingsTest(unittest.TestCase):
    def test_g1_excluded_by_owner(self):
        d = json.loads((Path(__file__).resolve().parents[1] / "config" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["winststop"]["poten"]), ["AI", "AIB", "R", "W3"])   # AIB: 23-12-2026


class EngineLockTest(unittest.TestCase):
    def test_engine_moves_stops_for_all_bot_legs_only(self):
        import tests.test_multi_leg as T
        from strategy.regime_r import RegimeR
        cfg = json.loads(json.dumps(T.CFG))
        cfg["winststop"] = {"enabled": True, "activeren_eur": 60, "vastzetten_eur": 50, "meenemen_deel": 0.7,
                            "min_stap_prijs": 0.2}
        with mock.patch.object(T, "CFG", cfg):
            e, b = T.EngineMultiLegTest.make(None)
        self.assertIsNotNone(e.lock)
        with mock.patch.object(RegimeR, "entry_allowed", staticmethod(lambda slot: (False, "test"))):
            self.assertTrue(e.startup())
            b.set_tick(2008.0, 2008.2)
            b._pos[5] = Position(5, BUY, 0.12, 2000.0, 1990.0, 2050.0, e.magic, "CGB-G1-abc", 90.0)
            b._pos[6] = Position(6, BUY, 0.12, 2000.0, 1990.0, 2050.0, e.magic, "CGB-AI-abc", 20.0)
            b._pos[7] = Position(7, BUY, 0.12, 2000.0, 1990.0, 2050.0, 999, "handmatig", 90.0)
            e.known_tickets.update({5, 6})
            e.last_eval_candle = None
            e.step()
        self.assertGreater(b._pos[5].sl, 2000.0)          # G1 in de winst: stop boven instap
        self.assertEqual(b._pos[6].sl, 1990.0)            # AI nog onder €60: ongemoeid
        self.assertEqual(b._pos[7].sl, 1990.0)            # handmatig: NOOIT aangeraakt
        self.assertTrue(any("Winst vastgezet" in m for m in e.tg.sent))
        n = len(e.tg.sent)
        b._pos[5] = replace(b._pos[5], profit=95.0)
        e.last_eval_candle = None
        e.step()
        self.assertEqual(sum("Winst vastgezet" in m for m in e.tg.sent[n:]), 0)   # één bericht per positie


class Grens25Tests(unittest.TestCase):
    """Besluit eigenaar 23-12-2026: vanaf €25 loopt de stop mee op 70% van de piek, ook voor AI-B."""
    def test_live_instelling(self):
        import json
        from pathlib import Path
        from types import SimpleNamespace as NS
        cfg = json.loads((Path(__file__).resolve().parents[1] / "config" / "settings.json").read_text(encoding="utf-8"))["winststop"]

        class DB(dict):
            def set(self, k, v):
                self[k] = v
        lock, spec = ProfitLock(DB(), cfg), NS(contract_size=100.0, tick_size=0.01, stops_level_points=0, point=0.01, digits=2)

        def plan(winst, leg="AIB", sl=3618.0):
            p = NS(ticket=1, side="SELL", volume=0.02, price_open=3600.0, sl=sl, tp=3560.0, profit=winst, swap=0.0, comment=f"CGB-{leg}-x")
            koers = 3600.0 - winst / 2
            return lock.plan([p], NS(bid=koers, ask=koers), 1.0, spec)
        self.assertEqual(plan(24.0), [])                      # €23,86 netto: nog niet
        sl = plan(30.14)[0][1]                                # piek €30 → €21 netto vast
        self.assertAlmostEqual(sl, 3600 - 21.14 / 2, 2)
        self.assertEqual(plan(26.0, sl=sl), [])               # terugval: stop blijft staan
        self.assertLess(plan(50.14, sl=sl)[0][1], sl)         # verder in de winst: schuift mee
        self.assertEqual(plan(50.14, leg="G1"), [])


if __name__ == "__main__":
    unittest.main()
