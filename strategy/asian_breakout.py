"""ASIAN_RANGE_BREAKOUT_V1 — uitbraak uit de Aziatische range bij de opening van Londen/New York.

Hypothese: tijdens de rustige Aziatische sessie bouwt goud een range op; bij de komst van Europese en
Amerikaanse liquiditeit breekt de prijs daar vaak uit en zet de beweging door.

Regels (alle tijden in New Yorkse tijd → zomertijdbestendig; parameters VOORAF vastgelegd):
1. Range = hoogste high / laagste low van de M5-candles tussen 20:00 (vorige avond) en 02:00.
2. Range moet tussen min_range_pct en max_range_pct van de prijs liggen (geen dode of chaotische nacht).
3. Handelsvenster 02:00–10:00: eerste M5-close boven range-high → BUY, onder range-low → SELL.
   Maximaal één trade per dag; alleen de eerste uitbraak telt.
4. SL = midden van de range; TP = reward_risk × risico. Vlak om 15:55 (geen swap).
Een HYPOTHESE: pas na eerlijke backtest (ontwikkeling → validatie → test) telt hij.
"""
from __future__ import annotations

from datetime import datetime, time as dtime, timedelta

from core.models import BUY, CLOSE, HOLD, SELL, Candle, Signal
from core.timeutil import NY_TZ


class AsianBreakoutStrategy:
    name = "ASIAN_RANGE_BREAKOUT_V1"

    def __init__(self, cfg: dict):
        self.range_start = dtime.fromisoformat(cfg.get("asia_start_ny", "20:00"))
        self.range_end = dtime.fromisoformat(cfg.get("asia_end_ny", "02:00"))
        self.trade_end = dtime.fromisoformat(cfg.get("breakout_until_ny", "10:00"))
        self.flat_time = dtime.fromisoformat(cfg.get("flat_time_ny", "15:55"))
        self.rr = cfg.get("breakout_reward_risk", 2.0)
        self.min_pct = cfg.get("min_range_pct", 0.15)
        self.max_pct = cfg.get("max_range_pct", 1.0)
        self._traded_day = None
        self._m5_key = None
        self._range = None  # (handelsdag, high, low)

    def _asia_range(self, m5: list[Candle], trade_day):
        a = datetime.combine(trade_day - timedelta(days=1), self.range_start, NY_TZ)
        b = datetime.combine(trade_day, self.range_end, NY_TZ)
        sel = [c for c in m5 if a <= c.open_utc < b]
        if len(sel) < 30:  # minder dan 2,5 uur data = geen betrouwbare range
            return None
        return max(c.high for c in sel), min(c.low for c in sel)

    def evaluate(self, m1: list[Candle], m5: list[Candle], m15: list[Candle],
                 position_side: str | None = None) -> Signal:
        if not m1 or len(m5) < 100:
            return Signal(HOLD, "Onvoldoende historische candles")
        bar = m1[-1]
        ny = bar.open_utc.astimezone(NY_TZ)
        if position_side is not None:
            if ny.time() >= self.flat_time:
                return Signal(CLOSE, "Vlak vóór New York-close (geen swap/rollover)", bar.open_utc)
            return Signal(HOLD, "Positie open", bar.open_utc)
        day = ny.date()
        if not (self.range_end <= ny.time() < self.trade_end) or self._traded_day == day:
            return Signal(HOLD, "Buiten handelsvenster of al gehandeld", bar.open_utc)
        last5 = m5[-1]
        if last5.open_utc == self._m5_key:
            return Signal(HOLD, "Wacht op nieuwe M5-candle", bar.open_utc)
        self._m5_key = last5.open_utc
        t5 = last5.open_utc.astimezone(NY_TZ)
        if t5.date() != day or t5.time() < self.range_end:
            return Signal(HOLD, "Nog geen M5 in handelsvenster", bar.open_utc)
        if self._range is None or self._range[0] != day:
            r = self._asia_range(m5, day)
            self._range = (day, *r) if r else (day, None, None)
        _, hi, lo = self._range
        if hi is None:
            return Signal(HOLD, "Geen Aziatische range", bar.open_utc)
        width_pct = (hi - lo) / last5.close * 100
        if not (self.min_pct <= width_pct <= self.max_pct):
            self._traded_day = day
            return Signal(HOLD, f"Range {width_pct:.2f}% buiten filter", bar.open_utc)
        mid = (hi + lo) / 2
        e = bar.close
        meta = {"asia_high": round(hi, 2), "asia_low": round(lo, 2), "range_pct": round(width_pct, 2)}
        if last5.close > hi and e > mid:
            self._traded_day = day
            risk = e - mid
            return Signal(BUY, "M5-close boven Aziatische range", bar.open_utc, e, mid, e + self.rr * risk, meta)
        if last5.close < lo and e < mid:
            self._traded_day = day
            risk = mid - e
            return Signal(SELL, "M5-close onder Aziatische range", bar.open_utc, e, mid, e - self.rr * risk, meta)
        return Signal(HOLD, "Binnen range", bar.open_utc, meta=meta)
