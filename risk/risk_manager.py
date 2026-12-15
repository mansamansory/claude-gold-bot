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
    open_risk_pct: float = 0.0       # som van het risico tot de SL van alle open botposities (% van equity)
    is_demo: bool = False            # alleen True als MT5 zelf meldt dat het een demo-account is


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
                      spec: SymbolSpec, risk_pct: float | None = None) -> tuple[float | None, float, str]:
        """Geeft (volume, risico_in_valuta, reden). volume None = geen trade.
        risk_pct: lager risico voor deze trade (bv. AI-plafond); nooit hoger dan risk_per_trade_pct."""
        if sl == entry:
            return None, 0.0, "SL gelijk aan entry"
        min_dist = spec.stops_level_points * spec.point
        if abs(entry - sl) < min_dist:
            return None, 0.0, f"SL-afstand kleiner dan brokerminimum ({min_dist})"
        pct = self.cfg["risk_per_trade_pct"] if risk_pct is None else min(risk_pct, self.cfg["risk_per_trade_pct"])
        budget = equity * pct / 100
        lpl = loss_per_lot(entry, sl, spec)
        vmin = max(spec.volume_min, self.cfg.get("min_volume_lots", 0.01))
        vmax = min(spec.volume_max, self.cfg.get("max_volume_lots", 0.12))
        vol = min(round_volume_down(budget / lpl, spec), round_volume_down(vmax, spec))
        if vol < vmin:
            risk_min = vmin * lpl
            return None, risk_min, (f"Minimale lotgrootte ({vmin}) zou "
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
        # Besluit eigenaar 14-12-2026 20:21 ("een demo-account is er om te experimenteren"): daglimiet UIT op demo.
        # Blijft altijd: 15% max. drawdown, 2% per trade, max posities, spread, marge, nieuws. Op live geldt de daglimiet.
        skip_daily = ctx.is_demo and bool(c.get("daglimiet_uit_op_demo", False))
        if skip_daily:
            pass
        elif self.daily_loss_pct(ctx) >= c["max_daily_loss_pct"]:
            r.append(f"Daglimiet verlies bereikt ({self.daily_loss_pct(ctx):.2f}%)")
        if not skip_daily and self.daily_loss_pct(ctx) + ctx.open_risk_pct + c["risk_per_trade_pct"] > c["max_daily_loss_pct"] + 1e-9:
            r.append(f"Dagverlies {self.daily_loss_pct(ctx):.2f}% + open risico {ctx.open_risk_pct:.2f}% + nieuwe trade "
                     f"{c['risk_per_trade_pct']}% > daglimiet {c['max_daily_loss_pct']}%")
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

    @staticmethod
    def open_risk_pct(positions, equity: float, spec: SymbolSpec) -> float:
        """Risico tot de SL van alle open posities. Positie zonder SL telt als 5% risico (hoort niet voor te komen)."""
        tot = 0.0
        for p in positions:
            if p.sl:
                lost = (p.price_open - p.sl) if p.side == "BUY" else (p.sl - p.price_open)
                tot += max(0.0, lost) / spec.tick_size * spec.tick_value * p.volume
            else:
                tot += equity * 0.05
        return tot / equity * 100 if equity else 0.0

    def drawdown_breached(self, ctx: RiskContext) -> bool:
        return self.drawdown_pct(ctx) >= self.cfg["max_total_drawdown_pct"]
