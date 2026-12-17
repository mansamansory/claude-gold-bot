"""Winstbescherming AI-posities (regel eigenaar 15-12-2026 11:16, uitgewerkt 11:3x):

"Als een AI-positie ≥ €50 NETTO winst heeft, het doel (TP) nog niet is gehaald en waarschijnlijk ook niet gehaald
wordt: sluiten terwijl hij nog in de winst staat. Alleen boven €50 netto."

Uitwerking (keuzes eigenaar):
- alleen posities van de AI-poot (commentaar CGB-AI-…); handmatige en andere botposities NOOIT;
- netto = winst + swap + geschatte commissie (7 USD per lot, gemeten op eigen trades), omgerekend naar EUR met de
  actuele EURUSD-koers van de broker (geen koers → euro's 1:1 als dollars; dat is strenger, want $50 < €50);
- aanwijzingen dat het doel niet gehaald wordt (minstens één):
    1. winst zakt ≥ 30% terug vanaf de hoogste netto winst van deze positie;
    2. de M5-candles in de richting van de positie verzwakken (strategy/marktstructuur.candle_strength);
    3. de M5-structuur breekt tegen de positie in (CHoCH/BOS tegen);
- bevestiging op M1: de laatste GESLOTEN M1-candle sluit tegen de positie in én voorbij het laag (BUY) of hoog
  (SELL) van de M1-candle ervoor;
- en op dat moment nog steeds ≥ €50 netto. Zakt de winst onder €50, dan geldt de regel niet meer (SL/TP blijven).
"""
from __future__ import annotations

from strategy import marktstructuur as M

COMMISSION_PER_LOT = 7.0
NOOIT_POTEN = ("DAG", "AIDAG")   # DAG en AIDAG hebben een eigen meeloopstop (regel eigenaar 16-12-2026): nooit door winstbescherming sluiten


def leg_of(comment: str) -> str | None:
    parts = (comment or "").split("-")
    return parts[1] if len(parts) >= 3 and parts[0] == "CGB" else None


def net_eur(pos, eurusd: float | None) -> float:
    usd = pos.profit + getattr(pos, "swap", 0.0) - COMMISSION_PER_LOT * pos.volume
    return usd / eurusd if eurusd and eurusd > 0 else usd


def m1_confirms(pos, m1) -> bool:
    if len(m1) < 2:
        return False
    last, prev = m1[-1], m1[-2]
    if pos.side == "BUY":
        return last.close < last.open and last.close < prev.low
    return last.close > last.open and last.close > prev.high


class ProfitGuard:
    def __init__(self, db, cfg: dict | None = None):
        self.db = db
        self.cfg = cfg or {}
        self.threshold = float(self.cfg.get("drempel_eur", 50.0))
        self.giveback = float(self.cfg.get("terugval", 0.30))

    def _peak(self, ticket: int, value: float) -> float:
        key = f"wb_piek_{ticket}"
        peak = max(float(self.db.get(key, value) or value), value)
        self.db.set(key, peak)
        return peak

    def indicators(self, pos, net: float, peak: float, m5) -> list[str]:
        out = []
        if peak >= self.threshold and net <= (1 - self.giveback) * peak:
            out.append(f"winst {round(100 * (1 - net / peak))}% teruggezakt (piek €{peak:.0f})")
        want = M.UP if pos.side == "BUY" else M.DOWN
        if m5 and len(m5) >= 30:
            seg = m5[-120:]
            cs = M.candle_strength(seg)
            if cs["richting"] == want and cs["verzwakking"]:
                out.append("M5-candles verzwakken: " + ", ".join(cs["redenen"]))
            br = M.structure(seg)["breuk"]
            if br in (("CHOCH_NEER", "BOS_NEER") if pos.side == "BUY" else ("CHOCH_OP", "BOS_OP")):
                out.append(f"M5-structuur breekt tegen de positie ({br})")
        return out

    def check(self, positions, m1, m5, eurusd: float | None) -> list[tuple[object, str]]:
        """Geeft (positie, reden) terug voor elke AI-positie die nu gesloten moet worden."""
        if not self.cfg.get("enabled", True):
            return []
        todo = []
        for pos in positions:
            if leg_of(pos.comment) in NOOIT_POTEN or leg_of(pos.comment) not in ("AI", "AIB"):
                continue
            net = net_eur(pos, eurusd)
            peak = self._peak(pos.ticket, net)
            if net < self.threshold:
                continue
            if pos.tp and ((pos.side == "BUY" and m1 and m1[-1].high >= pos.tp) or
                           (pos.side == "SELL" and m1 and m1[-1].low <= pos.tp)):
                continue                                   # doel wordt nu gehaald: laat de broker het doen
            ind = self.indicators(pos, net, peak, m5)
            if ind and m1_confirms(pos, m1):
                todo.append((pos, f"€{net:.2f} netto vastgezet — " + "; ".join(ind) + "; bevestigd op M1"))
        return todo

    def forget(self, ticket: int) -> None:
        self.db._x("DELETE FROM state WHERE key=?", (f"wb_piek_{ticket}",))
