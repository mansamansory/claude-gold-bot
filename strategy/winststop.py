"""Meebewegende winststop (regel eigenaar 15-12-2026 12:14, keuzes 12:1x):

"Laat de stop in de winst meebewegen tot de winstgrens van €50 als de markt dreigt te dalen in de min."
Keuzes eigenaar: ALLE botposities (G1, W3, R, AI; handmatige nooit) · "vastzetten op €50, daarna mee".

AANGEPAST 23-12-2026 12:36 (eigenaar): start bij €25 i.p.v. €60, vastzetten_eur 0 → altijd 70% van de piek. Zie settings.json.

Werking met de oorspronkelijke waarden (per positie, elke minuut):
- netto winst = winst + swap − geschatte commissie (7 USD/lot), in EUR via de EURUSD-koers van de broker
  (onbekend → 1:1, dat zet iets MINDER vast en is dus nooit te gretig);
- vanaf ≥ €60 netto (activering) gaat de stop naar de prijs waarbij de positie netto €50 oplevert;
- groeit de winst verder, dan schuift de stop mee: vastgezet = max(€50, 70% van de hoogste netto winst);
- de stop gaat ALLEEN de goede kant op (nooit terug), houdt de minimale stopafstand van de broker aan en wordt
  hooguit één keer per minuut per positie aangepast, en alleen als de verbetering ≥ 0,20 USD in prijs is;
- de stop staat bij de broker: hij werkt ook als de pc of de bot even uitvalt. Het doel (TP) blijft staan.
"""
from __future__ import annotations

COMMISSION_PER_LOT = 7.0
NOOIT_POTEN = ("DAG", "AIDAG")   # DAG en AIDAG hebben een eigen meeloopstop (regel eigenaar 16-12-2026): winststop raakt hem nooit aan


class ProfitLock:
    def __init__(self, db, cfg: dict | None = None):
        self.db = db
        self.cfg = cfg or {}
        self.activate = float(self.cfg.get("activeren_eur", 60.0))
        self.lock = float(self.cfg.get("vastzetten_eur", 50.0))
        self.keep = float(self.cfg.get("meenemen_deel", 0.70))
        self.min_step = float(self.cfg.get("min_stap_prijs", 0.20))

    @staticmethod
    def net_usd(pos) -> float:
        return pos.profit + getattr(pos, "swap", 0.0) - COMMISSION_PER_LOT * pos.volume

    def _peak(self, ticket: int, value: float) -> float:
        key = f"ws_piek_{ticket}"
        peak = max(float(self.db.get(key, value) or value), value)
        self.db.set(key, peak)
        return peak

    def forget(self, ticket: int) -> None:
        self.db._x("DELETE FROM state WHERE key=?", (f"ws_piek_{ticket}",))

    def target_sl(self, pos, lock_eur: float, eurusd: float | None, spec) -> float:
        """Stopprijs waarbij de positie netto `lock_eur` oplevert."""
        lock_usd = lock_eur * (eurusd if eurusd and eurusd > 0 else 1.0)
        gross = lock_usd + COMMISSION_PER_LOT * pos.volume - getattr(pos, "swap", 0.0)
        per_price = pos.volume * (spec.contract_size if spec else 100.0)     # USD per 1,00 prijsbeweging
        dist = gross / per_price
        raw = pos.price_open + dist if pos.side == "BUY" else pos.price_open - dist
        step = spec.tick_size if spec and spec.tick_size else 0.01
        # afronden naar de VOORZICHTIGE kant (iets meer winst vast, nooit minder)
        import math
        return (math.ceil(raw / step) * step) if pos.side == "BUY" else (math.floor(raw / step) * step)

    def plan(self, positions, tick, eurusd: float | None, spec) -> list[tuple[object, float, str]]:
        """(positie, nieuwe stop, uitleg) voor elke positie waarvan de stop omhoog/omlaag moet."""
        if not self.cfg.get("enabled", True) or tick is None:
            return []
        out = []
        legs = self.cfg.get("poten")                     # None = alle botposities (keuze eigenaar 15-12)
        for pos in positions:
            parts = (pos.comment or "").split("-")
            leg = parts[1] if len(parts) >= 3 and parts[0] == "CGB" else "bot"
            if leg in NOOIT_POTEN or (legs and leg not in legs):
                continue
            net_eur = self.net_usd(pos) / (eurusd if eurusd and eurusd > 0 else 1.0)
            peak = self._peak(pos.ticket, net_eur)
            if peak < self.activate:
                continue
            lock = max(self.lock, self.keep * peak)
            sl = self.target_sl(pos, lock, eurusd, spec)
            # minimale afstand tot de huidige prijs (broker-regel) + nooit aan de verkeerde kant van de koers
            gap = (spec.stops_level_points * spec.point) if spec else 0.0
            if pos.side == "BUY":
                limit = tick.bid - gap
                if sl > limit:
                    continue                      # koers al te dichtbij: niet forceren (winstbescherming/SL werken)
                better = (not pos.sl) or sl >= pos.sl + self.min_step
            else:
                limit = tick.ask + gap
                if sl < limit:
                    continue
                better = (not pos.sl) or sl <= pos.sl - self.min_step
            if better:
                out.append((pos, round(sl, spec.digits if spec else 2),
                            f"stop naar +€{lock:.0f} netto (hoogste €{peak:.0f})"))
        return out
