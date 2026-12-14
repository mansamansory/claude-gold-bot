"""WEEKEND_G1_W3_V1 — automatische demo-handel op de twee sterkste sporen uit het onderzoek (ONBEWEZEN).

Opdracht eigenaar 12/13-12-2026: 'ik wil dat je geautomatiseerd trades creëert'. Alleen AUTO_DEMO (demo-account);
risicolimieten ongewijzigd (0,25% per trade, max 1 positie, daglimiet 1%, terugval 3%, SL altijd bij de broker).

Regels (New Yorkse tijd; servertijd = NY + 7 u):
 G1 weekend LONG  — instap vrijdag 14:00-14:14 NY (= server 21:00-21:14, zoals het onderzoek);
                    uit zondag 18:30 NY (= maandag 01:30 server, zoals het onderzoek).
                    Broker-SL = instap − g1_sl_pct (standaard 0,6%), TP = instap + 2 × die afstand (zelden geraakt).
 W3 maandag SHORT — instap zondag 18:31-18:45 NY, direct na het G1-slot (onderzoek: 15 min na heropening ≈ 18:15;
                    18:31 vooraf gekozen zodat G1 en W3 elkaar niet overlappen — kleine afwijking, gemeld);
                    uit maandag 16:50 NY (vóór de dagpauze). SL = instap + w3_sl_pct (0,6%), TP = 2 × die afstand.
Waarom 0,6%: bij 0,25% risico en €10.000 is 0,01 lot (minimum) het hoogste dat past; een wijdere stop zou geen
enkele trade toelaten. Het onderzoek (G1 zonder stop) gebruikte geen stop — deze stop wijkt daar dus van af en
wordt live meegemeten. Beide sporen hebben GEEN bewezen voorsprong (G1: kandidaat; W3: volglijst).
"""
from __future__ import annotations

from datetime import time as dtime

from core.models import BUY, CLOSE, HOLD, SELL, Candle, Signal
from core.timeutil import NY_TZ


class WeekendG1W3Strategy:
    name = "WEEKEND_G1_W3_V1"

    def __init__(self, cfg: dict):
        self.g1_sl = cfg.get("g1_sl_pct", 0.6) / 100
        self.w3_sl = cfg.get("w3_sl_pct", 0.6) / 100
        self.rr = cfg.get("g1w3_reward_risk", 2.0)
        self._done: set[tuple] = set()
        self._open_leg: str | None = None
        self.brake = lambda leg: False   # gezet door de engine (leerlus): True = poot automatisch gepauzeerd

    def release(self, sig) -> None:
        """Engine: instap werd vóór verzending tegengehouden → binnen het venster opnieuw proberen."""
        leg = sig.meta.get("leg")
        if leg in ("G1", "W3") and sig.candle_utc is not None:
            day = sig.candle_utc.astimezone(NY_TZ).date()
            self._done.discard((leg, day))
            if self._open_leg == leg:
                self._open_leg = None

    @staticmethod
    def _in(t: dtime, a: str, b: str) -> bool:
        return dtime.fromisoformat(a) <= t < dtime.fromisoformat(b)

    def evaluate(self, m1: list[Candle], m5: list[Candle], m15: list[Candle],
                 position_side: str | None = None) -> Signal:
        if not m1:
            return Signal(HOLD, "Geen candles")
        bar = m1[-1]
        ny = bar.open_utc.astimezone(NY_TZ)
        wd, t, day = ny.weekday(), ny.time(), ny.date()
        if position_side is not None:
            leg = self._open_leg or ("G1" if position_side == BUY else "W3")
            if leg == "G1" and position_side == BUY and (wd == 6 and t >= dtime(18, 30) or wd in (0, 1, 2, 3)):
                self._open_leg = None
                return Signal(CLOSE, "G1: weekend voorbij (zo 18:30 NY = ma 01:30 server)", bar.open_utc)
            if leg == "W3" and position_side == SELL and (wd == 0 and t >= dtime(16, 50) or wd in (1, 2, 3, 4)):
                self._open_leg = None
                return Signal(CLOSE, "W3: maandag voorbij (16:50 NY)", bar.open_utc)
            return Signal(HOLD, f"{leg}-positie open", bar.open_utc)
        e = bar.close
        if wd == 4 and self._in(t, "14:00", "14:15") and ("G1", day) not in self._done and self.brake("G1"):
            self._done.add(("G1", day))
            return Signal(HOLD, "G1 overgeslagen: automatische rem actief (/leren)", bar.open_utc)
        if wd == 6 and self._in(t, "18:31", "18:46") and ("W3", day) not in self._done and self.brake("W3"):
            self._done.add(("W3", day))
            return Signal(HOLD, "W3 overgeslagen: automatische rem actief (/leren)", bar.open_utc)
        if wd == 4 and self._in(t, "14:00", "14:15") and ("G1", day) not in self._done:
            self._done.add(("G1", day))
            self._open_leg = "G1"
            d = e * self.g1_sl
            return Signal(BUY, "G1 weekend-long (ONBEWEZEN, kandidaat): vrijdag 14:00 NY → zondag 18:30 NY",
                          bar.open_utc, e, round(e - d, 2), round(e + self.rr * d, 2), {"leg": "G1"})
        if wd == 6 and self._in(t, "18:31", "18:46") and ("W3", day) not in self._done:
            self._done.add(("W3", day))
            self._open_leg = "W3"
            d = e * self.w3_sl
            return Signal(SELL, "W3 maandag-short (ONBEWEZEN, volglijst): zondag 18:31 NY → maandag 16:50 NY",
                          bar.open_utc, e, round(e + d, 2), round(e - self.rr * d, 2), {"leg": "W3"})
        return Signal(HOLD, "Buiten G1/W3-venster", bar.open_utc)
