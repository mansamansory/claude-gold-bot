"""Besluit eigenaar 14-12-2026 20:21: daglimiet uit op het demo-account; nooit op live; drawdown blijft."""
import json
import unittest
from pathlib import Path

from risk.risk_manager import RiskContext, RiskManager

CFG = {"risk_per_trade_pct": 2.0, "max_open_positions": 3, "max_daily_loss_pct": 6.0, "max_total_drawdown_pct": 15.0,
       "max_spread_points": 100, "max_trades_per_day": 6, "daglimiet_uit_op_demo": True}


def ctx(demo, equity=9642.0, start=10097.18, initial=10000.0):
    return RiskContext(equity, start, initial, 0, 0, 20, "OPEN", 5000, is_demo=demo)


class DemoDailyLimitTest(unittest.TestCase):
    def test_demo_trades_after_loss_day(self):
        self.assertTrue(RiskManager(CFG).check_new_trade(ctx(True)).allowed)

    def test_live_still_blocked(self):
        d = RiskManager(CFG).check_new_trade(ctx(False))
        self.assertFalse(d.allowed)
        self.assertTrue(any("daglimiet" in r.lower() for r in d.reasons))

    def test_drawdown_still_blocks_on_demo(self):
        d = RiskManager(CFG).check_new_trade(ctx(True, equity=8400, start=9000))
        self.assertFalse(d.allowed)
        self.assertTrue(any("drawdown" in r.lower() for r in d.reasons))

    def test_setting_present_and_caps_unchanged(self):
        r = json.loads((Path(__file__).resolve().parents[1] / "config" / "settings.json").read_text(encoding="utf-8"))["risk"]
        self.assertTrue(r["daglimiet_uit_op_demo"])
        self.assertLessEqual(r["max_daily_loss_pct"], 6)
        self.assertLessEqual(r["max_total_drawdown_pct"], 15)
        self.assertLessEqual(r["risk_per_trade_pct"], 2)


if __name__ == "__main__":
    unittest.main()
