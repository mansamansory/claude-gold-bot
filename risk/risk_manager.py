"""Risicobeheer — heeft altijd voorrang op strategie en AI."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.models import SymbolSpec


@dataclass
class RiskContext:
    equity: float
    day_start_equity: float
    initial_equity: float
    open_bot_positions: int
    trades_today: int
    spread_points: float
    market_status: str
    margin_free: float
    paused: bool = False
    safety_stop: bool = False


@dataclass
class RiskDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)


def round_volume_down(volume: float, spec: SymbolSpec) -> float:
    steps = math.floor(volume / spec.volume_step + 1e-9)
    return round(steps * spec.volume_step, 8)


def loss_per_lot(entry: float, sl: float, spec: SymbolSpec) -> float:
    """Verlies in accountvaluta voor 1.0 lot als SL geraakt wordt (excl. slippage/kosten)."""
    return abs(entry - sl) / spec.tick_size * spec.tick_value


class RiskManager:
    def __init__(self, cfg: dict):
        self.cfg = cfg

    def position_size(self, equity: float, entry: float, sl: float,
                      spec: SymbolSpec) -> tuple[float | None, float, str]:
        """Geeft (volume, risico_in_valuta, reden). volume None = geen trade."""
        if sl == entry:
            return None, 0.0, "SL gelijk aan entry"
        min_dist = spec.stops_level_points * spec.point
        if abs(entry - sl) < min_dist:
            return None, 0.0, f"SL-afstand kleiner dan brokerminimum ({min_dist})"
        budget = equity * self.cfg["risk_per_trade_pct"] / 100
        lpl = loss_per_lot(entry, sl, spec)
        vol = min(round_volume_down(budget / lpl, spec), spec.volume_max)
        if vol < spec.volume_min:
            risk_min = spec.volume_min * lpl
            return None, risk_min, (f"Minimale lotgrootte ({spec.volume_min}) zou "
                                    f"{risk_min:.2f} riskeren > budget {budget:.2f}")
        return vol, vol * lpl, "OK"

    def check_new_trade(self, ctx: RiskContext) -> RiskDecision:
        c = self.cfg
        r: list[str] = []
        if ctx.safety_stop:
            r.append("Veiligheidsstop actief")
        if ctx.paused:
            r.append("Gepauzeerd via Telegram")
        if ctx.market_status != "OPEN":
            r.append(f"Marktstatus {ctx.market_status}")
        if ctx.open_bot_positions >= c["max_open_positions"]:
            r.append("Maximaal aantal botposities bereikt")
        if ctx.trades_today >= c["max_trades_per_day"]:
            r.append("Maximaal aantal trades vandaag bereikt")
        if ctx.spread_points > c["max_spread_points"]:
            r.append(f"Spread {ctx.spread_points:.0f} > limiet {c['max_spread_points']}")
        if self.daily_loss_pct(ctx) >= c["max_daily_loss_pct"]:
            r.append(f"Daglimiet verlies bereikt ({self.daily_loss_pct(ctx):.2f}%)")
        if self.drawdown_pct(ctx) >= c["max_total_drawdown_pct"]:
            r.append(f"Maximale drawdown bereikt ({self.drawdown_pct(ctx):.2f}%)")
        if ctx.margin_free <= 0:
            r.append("Geen vrije marge")
        return RiskDecision(not r, r)

    @staticmethod
    def daily_loss_pct(ctx: RiskContext) -> float:
        return max(0.0, (ctx.day_start_equity - ctx.equity) / ctx.day_start_equity * 100)

    @staticmethod
    def drawdown_pct(ctx: RiskContext) -> float:
        return max(0.0, (ctx.initial_equity - ctx.equity) / ctx.initial_equity * 100)

    def drawdown_breached(self, ctx: RiskContext) -> bool:
        return self.drawdown_pct(ctx) >= self.cfg["max_total_drawdown_pct"]
