"""Kiest de strategie op basis van config['strategy']['name']."""
from __future__ import annotations


def make_strategy(cfg: dict):
    name = cfg["name"]
    if name == "EMA_TREND_PULLBACK_V1":
        from strategy.ema_trend import EmaTrendStrategy
        return EmaTrendStrategy(cfg)
    if name == "SMC_SWEEP_CHOCH_V1":
        from strategy.smc import SmcStrategy
        return SmcStrategy(cfg)
    if name == "ASIAN_RANGE_BREAKOUT_V1":
        from strategy.asian_breakout import AsianBreakoutStrategy
        return AsianBreakoutStrategy(cfg)
    if name == "WEEKEND_G1_W3_V1":
        from strategy.weekend_g1_w3 import WeekendG1W3Strategy
        return WeekendG1W3Strategy(cfg)
    if name == "G1W3_PLUS_R_V1":
        from strategy.multi_leg import MultiLegStrategy
        return MultiLegStrategy(cfg)
    raise SystemExit(f"Onbekende strategie {name!r}")
