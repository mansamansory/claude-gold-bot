"""EMA_TREND_PULLBACK_V1 — de regelgebaseerde referentiestrategie.

Regels (alleen op AFGERONDE candles):
  M15  richting : close boven EMA(slow) = alleen BUY;  eronder = alleen SELL
  M5   trend    : EMA(fast) > EMA(slow) en close > EMA(fast)   (spiegelbeeld voor SELL)
  M1   trigger  : RSI kruist terug door 50 in de trendrichting (einde pullback)
  SL = sl_atr_mult x ATR(M5);  TP = reward_risk x SL-afstand
  CLOSE: open botpositie en de M5-trend draait (EMA fast kruist EMA slow tegen de positie)
Anders: HOLD.

Dit is een onderzoekshypothese, GEEN bewezen winstgevende strategie. Fase 4 (backtest
op echte data inclusief kosten) bepaalt of hij blijft, wordt aangepast of vervangen.
"""
from __future__ import annotations

from core.models import BUY, CLOSE, HOLD, SELL, Candle, Signal
from strategy.indicators import atr, ema, rsi


class EmaTrendStrategy:
    name = "EMA_TREND_PULLBACK_V1"

    def __init__(self, cfg: dict):
        self.fast = cfg["ema_fast"]
        self.slow = cfg["ema_slow"]
        self.rsi_p = cfg["rsi_period"]
        self.atr_p = cfg["atr_period"]
        self.sl_mult = cfg["sl_atr_mult"]
        self.rr = cfg["reward_risk"]
        self.min_bars = cfg.get("min_bars", self.slow + 10)

    def evaluate(self, m1: list[Candle], m5: list[Candle], m15: list[Candle],
                 position_side: str | None = None) -> Signal:
        if min(len(m1), len(m5), len(m15)) < self.min_bars:
            return Signal(HOLD, "Onvoldoende historische candles")
        last = m1[-1]

        c5 = [c.close for c in m5]
        e5f, e5s = ema(c5, self.fast), ema(c5, self.slow)
        up5 = e5f[-1] > e5s[-1] and c5[-1] > e5f[-1]
        dn5 = e5f[-1] < e5s[-1] and c5[-1] < e5f[-1]

        if position_side == BUY and e5f[-1] < e5s[-1]:
            return Signal(CLOSE, "M5-trend gedraaid tegen BUY", last.open_utc)
        if position_side == SELL and e5f[-1] > e5s[-1]:
            return Signal(CLOSE, "M5-trend gedraaid tegen SELL", last.open_utc)
        if position_side is not None:
            return Signal(HOLD, "Positie open, trend intact", last.open_utc)

        c15 = [c.close for c in m15]
        e15 = ema(c15, self.slow)
        up15, dn15 = c15[-1] > e15[-1], c15[-1] < e15[-1]

        r1 = rsi([c.close for c in m1], self.rsi_p)
        cross_up = r1[-2] < 50 <= r1[-1]
        cross_dn = r1[-2] > 50 >= r1[-1]

        a5 = atr([c.high for c in m5], [c.low for c in m5], c5, self.atr_p)[-1]
        if not a5 or a5 <= 0:
            return Signal(HOLD, "ATR niet beschikbaar", last.open_utc)
        dist = self.sl_mult * a5
        meta = {"rsi": round(r1[-1], 1), "atr_m5": round(a5, 3)}

        if up15 and up5 and cross_up:
            e = last.close
            return Signal(BUY, f"M15 boven EMA{self.slow}, M5 uptrend, M1 RSI>50",
                          last.open_utc, e, e - dist, e + self.rr * dist, meta)
        if dn15 and dn5 and cross_dn:
            e = last.close
            return Signal(SELL, f"M15 onder EMA{self.slow}, M5 downtrend, M1 RSI<50",
                          last.open_utc, e, e + dist, e - self.rr * dist, meta)
        return Signal(HOLD, "Geen verantwoorde setup", last.open_utc, meta=meta)
