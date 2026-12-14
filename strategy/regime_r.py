"""REGIME_SWITCH_R_V1 — poot "R": handelt de omslag bearish ↔ bullish (ONBEWEZEN; backtest 14-12-2026 ±0R).

Regels: research/prereg_regime_r.md (vastgelegd en gecommit vóór de test).
 Regime op afgeronde H1-candles: BULL = EMA50 > EMA200 én slot > EMA50; BEAR = EMA50 < EMA200 én slot < EMA50;
 anders blijft het regime gelijk. Omslag → instap binnen 5 min na het H1-slot (BUY bij BEAR→BULL, SELL andersom),
 niet bij H1-slot 16:00-18:00 NY, vrijdag ≥ 12:00 NY of in het weekend (za/zo NY).
 Stop = min(1,5 × ATR14(H1), 0,6% van de prijs), doel = 2 × stop. Uit bij tegengestelde omslag, 48 u, of vr 16:30 NY.
Live-afwijking (gemeld): EMA's worden berekend over de laatste ±1000 H1-candles i.p.v. de hele historie.
"""
from __future__ import annotations

from datetime import time as dtime
from datetime import timedelta

from core.models import BUY, CLOSE, HOLD, SELL, Candle, Signal
from core.timeutil import NY_TZ

BULL, BEAR = 1, -1
NAME = {BULL: "BULLISH", BEAR: "BEARISH", None: "nog onbekend"}


def ema(vals: list[float], span: int) -> list[float]:
    a, out = 2 / (span + 1), []
    for v in vals:
        out.append(v if not out else out[-1] + a * (v - out[-1]))
    return out


def atr(h1: list[Candle], n: int = 14) -> float | None:
    if len(h1) < n + 1:
        return None
    trs = [max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close)) for p, c in zip(h1[-n - 1:-1], h1[-n:])]
    return sum(trs) / n


def regimes(h1: list[Candle]) -> list[int | None]:
    closes = [c.close for c in h1]
    e50, e200 = ema(closes, 50), ema(closes, 200)
    cur, out = None, []
    for c, a, b in zip(closes, e50, e200):
        if a > b and c > a:
            cur = BULL
        elif a < b and c < a:
            cur = BEAR
        out.append(cur)
    return out


class RegimeR:
    leg = "R"

    def __init__(self, cfg: dict):
        self.mult = cfg.get("r_sl_atr_mult", 1.5)
        self.cap = cfg.get("r_sl_cap_pct", 0.6) / 100
        self.rr = cfg.get("r_reward_risk", 2.0)
        self.max_hours = cfg.get("r_max_hours", 48)
        self.brake = lambda leg: False
        self._done: set = set()
        self.state: dict = {"regime": None, "omslag": None, "h1_slot": None}

    def update(self, h1: list[Candle]) -> dict:
        """Regime + eventuele omslag bij het laatste afgeronde H1-slot. Geeft self.state terug."""
        if len(h1) < 210:
            self.state = {"regime": None, "omslag": None, "h1_slot": None}
            return self.state
        rg = regimes(h1)
        last, prev = rg[-1], rg[-2]
        slot = h1[-1].open_utc + timedelta(hours=1)
        self.state = {"regime": last, "omslag": (prev, last) if prev is not None and last != prev else None,
                      "h1_slot": slot, "atr": atr(h1)}
        return self.state

    @staticmethod
    def entry_allowed(slot) -> tuple[bool, str]:
        ny = slot.astimezone(NY_TZ)
        if ny.weekday() >= 5:
            return False, "weekend"
        if ny.weekday() == 4 and ny.hour >= 12:
            return False, "vrijdag na 12:00 NY"
        if 16 <= ny.hour < 18:
            return False, "dagpauze 16-18 NY"
        return True, ""

    def release(self, sig) -> None:
        """Engine: instap werd vóór verzending tegengehouden → binnen 5 min na het H1-slot opnieuw proberen."""
        slot = self.state.get("h1_slot")
        if slot is not None:
            self._done.discard(slot)

    def evaluate(self, m1: list[Candle], h1: list[Candle], position=None) -> Signal:
        if not m1:
            return Signal(HOLD, "Geen candles")
        bar = m1[-1]
        now = bar.open_utc + timedelta(minutes=1)
        st = self.update(h1)
        ny = now.astimezone(NY_TZ)
        if position is not None:
            side = 1 if position.side == BUY else -1
            if st["omslag"] and st["omslag"][1] == -side:
                return Signal(CLOSE, f"R: tegengestelde omslag naar {NAME[st['regime']]}", bar.open_utc, meta={"leg": "R"})
            if position.open_utc and now - position.open_utc >= timedelta(hours=self.max_hours):
                return Signal(CLOSE, f"R: {self.max_hours} uur verstreken", bar.open_utc, meta={"leg": "R"})
            if ny.weekday() == 4 and ny.time() >= dtime(16, 30) or ny.weekday() >= 5:
                return Signal(CLOSE, "R: geen weekend (vrijdag 16:30 NY)", bar.open_utc, meta={"leg": "R"})
            return Signal(HOLD, "R-positie open", bar.open_utc, meta={"leg": "R"})
        if not st["omslag"]:
            return Signal(HOLD, f"R: regime {NAME[st['regime']]}, geen omslag", bar.open_utc, meta={"leg": "R"})
        slot = st["h1_slot"]
        if slot in self._done or now - slot > timedelta(minutes=5):
            return Signal(HOLD, "R: omslag al verwerkt/te oud", bar.open_utc, meta={"leg": "R"})
        self._done.add(slot)
        ok, why = self.entry_allowed(slot)
        if not ok:
            return Signal(HOLD, f"R: omslag niet verhandeld ({why})", bar.open_utc, meta={"leg": "R"})
        if self.brake("R"):
            return Signal(HOLD, "R overgeslagen: automatische rem actief (/leren)", bar.open_utc, meta={"leg": "R"})
        e, a = bar.close, st["atr"] or 0.0
        d = min(self.mult * a, self.cap * e) if a else self.cap * e
        frm, to = NAME[st["omslag"][0]], NAME[st["omslag"][1]]
        reason = f"R trendomslag {frm} → {to} (H1, ONBEWEZEN; backtest ±0R)"
        if st["regime"] == BULL:
            return Signal(BUY, reason, bar.open_utc, e, round(e - d, 2), round(e + self.rr * d, 2), {"leg": "R"})
        return Signal(SELL, reason, bar.open_utc, e, round(e + d, 2), round(e - self.rr * d, 2), {"leg": "R"})
