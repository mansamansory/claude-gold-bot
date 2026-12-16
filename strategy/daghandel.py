"""DAGHANDEL — poot "DAG": één trendpositie per handelsdag (opdracht eigenaar 16-12-2026, ONBEWEZEN).

Regels vooraf vastgelegd in research/prereg_ronde22_daghandel.md; live-uitwerking in docs/DAGHANDEL_REGELS.md.

- Handelsdag = de dag waarop goud SLUIT (ma t/m vr): van 18:00 NY de avond ervoor tot 17:00 NY. Max één positie per
  handelsdag; uit uiterlijk 16:50 NY (nooit door de dagpauze of het weekend heen).
- Richting = D1-trend in NY-dagen (17:00→17:00), alleen GESLOTEN D1-candles: slot > EMA20 > EMA50 = BUY,
  slot < EMA20 < EMA50 = SELL, anders geen trade.
- Instapmoment (instelling daghandel.instap): open 18:05 NY · londen 03:00 NY · newyork 09:30 NY ·
  londen_azie 03:00 NY alleen als 18:00→03:00 NY dezelfde kant op ging als de trend ·
  newyork_nacht 09:30 NY alleen als 18:00→09:30 NY dezelfde kant op ging.
- Vast volume (eigenaar: 0,01 lot). Stop = de koersafstand waarbij het verlies bij dat volume €25 is INCLUSIEF geschatte
  kosten (spread + commissie), EUR→USD via de EURUSD-koers van de broker (anders daghandel.eurusd_fallback); nooit meer
  dan 1,5% van de prijs. Geen vast doel (TP = 0).
- Meeloopstop (regel eigenaar): zolang de netto winst < €25 blijft de stop op de originele plek; vanaf +€25 netto volgt
  de stop de beste koers op de originele stopafstand (eerste stap = break-even) en gaat nooit terug.
- Blokkade: is het opgetelde NETTO resultaat van DAG sinds de laatste vrijgave ≤ −€50, dan geen nieuwe DAG-instappen
  tot de eigenaar hem vrijgeeft (/dag_vrijgeven). Status: /dag.
Alle tijden intern UTC; NY-tijd via core/timeutil.NY_TZ (zomer-/wintertijd automatisch).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from datetime import time as dtime

from core.models import BUY, CLOSE, HOLD, SELL, Signal
from core.timeutil import NY_TZ, UTC, fmt_nl, iso, parse_iso, utc_now

LEG = "DAG"
COMMISSION_PER_LOT = 7.0          # USD per lot heen en terug (gemeten op eigen trades; zie strategy/winststop.py)
MAX_STOP_PCT = 1.5                # stop nooit groter dan 1,5% van de prijs
ENTRY_WINDOW_MIN = 15             # instap mag binnen 15 min na het instapmoment (herkansing na een geweigerde order)
EXIT_NY = dtime(16, 50)
DAY_START_NY = dtime(18, 0)
PAUSE_NY = dtime(17, 0)
MIN_D1 = 60                       # minimaal aantal gesloten D1-candles voor een betrouwbare EMA50

# variant: (instaptijd NY, op de avond ervoor?, bevestiging 18:00→instap nodig?)
VARIANTEN = {
    "open": (dtime(18, 5), True, False),
    "londen": (dtime(3, 0), False, False),
    "newyork": (dtime(9, 30), False, False),
    "londen_azie": (dtime(3, 0), False, True),
    "newyork_nacht": (dtime(9, 30), False, True),
}
UITLEG = {
    "open": "open 18:05 NY",
    "londen": "Londen 03:00 NY",
    "newyork": "New York 09:30 NY",
    "londen_azie": "Londen 03:00 NY + Azië-bevestiging (18:00→03:00 NY mee met de trend)",
    "newyork_nacht": "New York 09:30 NY + nacht-bevestiging (18:00→09:30 NY mee met de trend)",
}


# ====================================================================== tijd (NY via core/timeutil)
def _ny_utc(d: date, t: dtime) -> datetime:
    return datetime.combine(d, t, tzinfo=NY_TZ).astimezone(UTC)


def trading_day(now: datetime) -> date | None:
    """Handelsdag (ma-vr) waartoe dit UTC-moment hoort; vanaf 17:00 NY telt de volgende dag. None = weekend."""
    ny = now.astimezone(NY_TZ)
    d = ny.date() + timedelta(days=1) if ny.time() >= PAUSE_NY else ny.date()
    return d if d.weekday() < 5 else None


def day_start_utc(day: date) -> datetime:
    """Begin van de handelsdag: 18:00 NY de avond ervoor (maandag: zondag 18:00 NY, de heropening)."""
    return _ny_utc(day - timedelta(days=1), DAY_START_NY)


def entry_utc(day: date, variant: str) -> datetime:
    t, evening, _ = VARIANTEN[variant]
    if evening:
        return _ny_utc(day_start_utc(day).astimezone(NY_TZ).date(), t)
    return _ny_utc(day, t)


def exit_utc(day: date) -> datetime:
    return _ny_utc(day, EXIT_NY)


# ====================================================================== trend en bevestiging
def _ema(vals: list[float], span: int) -> list[float]:
    from strategy.regime_r import ema
    return ema(vals, span)


def trend(d1, now: datetime) -> int:
    """+1 (OP) / −1 (NEER) / 0 uit de laatste GESLOTEN D1-candle (open + 24 u ≤ nu)."""
    closed = [c for c in (d1 or []) if c.open_utc + timedelta(days=1) <= now]
    if len(closed) < MIN_D1:
        return 0
    closes = [c.close for c in closed]
    e20, e50, c = _ema(closes, 20)[-1], _ema(closes, 50)[-1], closes[-1]
    if c > e20 > e50:
        return 1
    if c < e20 < e50:
        return -1
    return 0


def confirm(h1, day: date, price: float, direction: int, now: datetime) -> bool | None:
    """Ging de koers van 18:00 NY (begin handelsdag) tot nu dezelfde kant op als de trend? None = geen data."""
    start = day_start_utc(day)
    first = next((c for c in (h1 or []) if start <= c.open_utc < now), None)
    if first is None or first.open_utc - start > timedelta(hours=2):
        return None
    move = price - first.open
    return move * direction > 0


# ====================================================================== geld
def eur_rate(currency: str | None, eurusd: float | None, fallback: float) -> float:
    """Aantal eenheden accountvaluta per euro (USD-account: EURUSD; EUR-account: 1)."""
    if (currency or "").upper() == "EUR":
        return 1.0
    return eurusd if eurusd and eurusd > 0 else fallback


def stop_distance(price: float, volume: float, spread: float, spec, rate: float, max_eur: float) -> float | None:
    """Koersafstand waarbij het verlies bij `volume` = max_eur INCLUSIEF spread en commissie; ≤ 1,5% van de prijs.
    Afgerond naar beneden op de tickgrootte (iets kleiner = nooit meer dan het afgesproken verlies)."""
    tick = spec.tick_size or 0.01
    per_price = volume * spec.tick_value / tick                        # accountvaluta per 1,00 koersbeweging
    if per_price <= 0:
        return None
    costs = COMMISSION_PER_LOT * volume + max(0.0, spread or 0.0) * per_price
    d = (max_eur * rate - costs) / per_price
    d = min(d, price * MAX_STOP_PCT / 100)
    d = math.floor(d / tick + 1e-9) * tick
    return round(d, 8) if d > 0 else None


def net_eur(pos, rate: float) -> float:
    return (pos.profit + getattr(pos, "swap", 0.0) - COMMISSION_PER_LOT * pos.volume) / (rate or 1.0)


def is_dag(comment: str | None, leg: str = LEG) -> bool:
    parts = (comment or "").split("-")
    return len(parts) >= 3 and parts[1] == leg


# ====================================================================== de poot
class DagLeg:
    """Mechaniek van een daghandelpoot: €-stop, meeloopstop, uit 16:50 NY, eigen boekhouding + blokkade.
    AIDagLeg (strategy/ai_daghandel.py) gebruikt dezelfde mechaniek met een eigen poot en eigen state-sleutels."""
    leg = LEG                      # poot in het ordercommentaar CGB-<poot>-…
    prefix = "dag"                 # state-sleutels <prefix>_resultaten / _blokkade / _vrijgegeven_utc / _orig_<ticket> …
    naam = "Daghandel (DAG)"
    titel = "DAGHANDEL"
    cmd = "/dag"

    def __init__(self, cfg: dict, db, tg=None):
        self._common(cfg, db, tg)
        self.variant = self.cfg.get("instap", "newyork")
        if self.variant not in VARIANTEN:
            raise ValueError(f"daghandel.instap onbekend: {self.variant!r}")

    def _common(self, cfg: dict, db, tg) -> None:
        self.cfg = cfg or {}
        self.db, self.tg = db, tg
        self.volume = float(self.cfg.get("volume_lot", 0.01))
        self.max_loss = float(self.cfg.get("max_dagverlies_eur", 25.0))
        self.block_eur = float(self.cfg.get("blokkade_eur", 50.0))
        self.trail_from = float(self.cfg.get("meeloop_vanaf_eur", 25.0))
        self.fallback = float(self.cfg.get("eurusd_fallback", 1.05))
        self.min_step = float(self.cfg.get("min_stap_prijs", 0.05))
        self._done: set = set()

    # ------------------------------------------------------------------ boekhouding (state-sleutels in de DB)
    def _ledger(self) -> dict:
        return self.db.get(f"{self.prefix}_resultaten", {}) or {}

    def record_close(self, ticket: int, eur: float, close_utc: datetime) -> None:
        """Gesloten DAG-positie vastleggen (idempotent per ticket) en de blokkade controleren."""
        led = self._ledger()
        old = led.get(str(ticket))
        rec = old[2] if old and len(old) > 2 else iso(utc_now())      # boekmoment: telt voor de blokkade-teller
        led[str(ticket)] = [iso(close_utc), round(float(eur), 2), rec]
        self.db.set(f"{self.prefix}_resultaten", led)
        self.check_block()

    def since_release(self) -> float:
        rel = self.db.get(f"{self.prefix}_vrijgegeven_utc")
        return round(sum(x[1] for x in self._ledger().values() if rel is None or x[-1] >= rel), 2)

    def day_result(self, day: date) -> float:
        a, b = iso(day_start_utc(day)), iso(_ny_utc(day, PAUSE_NY))
        return round(sum(x[1] for x in self._ledger().values() if a <= x[0] < b), 2)

    def blocked(self) -> bool:
        return bool(self.db.get(f"{self.prefix}_blokkade", False))

    def check_block(self) -> bool:
        cum = self.since_release()
        if not self.blocked() and cum <= -self.block_eur + 1e-9:
            self.db.set(f"{self.prefix}_blokkade", True)
            self.db.set(f"{self.prefix}_blokkade_utc", iso(utc_now()))
            self.db.event("WARNING", f"{self.leg}_BLOKKADE", f"opgeteld netto €{cum:.2f} sinds vrijgave ≤ −€{self.block_eur:.0f}")
            if self.tg is not None:
                try:
                    self.tg.send(f"CLAUDE GOLD BOT\n\n⛔ {self.titel} GEBLOKKEERD ({self.leg})\nOpgeteld netto resultaat sinds de laatste "
                                 f"vrijgave: €{cum:.2f} (grens −€{self.block_eur:.0f}).\nGeen nieuwe {self.leg}-trades tot jij "
                                 f"hem vrijgeeft met {self.cmd}_vrijgeven. Andere poten draaien gewoon door.")
                except Exception:
                    pass
            return True
        return False

    def unblock(self, by: str = "eigenaar") -> str:
        was = self.blocked()
        cum = self.since_release()
        now = utc_now()
        self.db.set(f"{self.prefix}_blokkade", False)
        self.db.set(f"{self.prefix}_vrijgegeven_utc", iso(now))
        self.db.event("WARN", f"{self.leg}_VRIJGEGEVEN", f"door {by}; stand sinds vorige vrijgave €{cum:.2f}; teller op 0")
        return (f"✅ {self.naam} vrijgegeven ({'was geblokkeerd' if was else 'was niet geblokkeerd'}).\n"
                f"Stand sinds vorige vrijgave: €{cum:.2f}. De teller voor de blokkade (−€{self.block_eur:.0f}) begint "
                f"nu opnieuw bij €0 ({fmt_nl(now)[:16]}).")

    def traded_on(self, day: date) -> bool:
        """Is er op deze handelsdag al een order van deze poot verstuurd (gevuld, of nog onbekend)? Overleeft een herstart."""
        a, b = iso(day_start_utc(day)), iso(_ny_utc(day, PAUSE_NY))
        row = self.db.conn.execute(
            "SELECT COUNT(*) FROM orders WHERE client_id LIKE ? AND status IN ('FILLED','PENDING','UNKNOWN','PARTIAL') "
            "AND ts_utc >= ? AND ts_utc < ?", (f"%-{self.leg}-%", a, b)).fetchone()
        return bool(row and row[0])

    def status_text(self, now: datetime | None = None) -> str:
        now = now or utc_now()
        day = trading_day(now)
        lines = ["CLAUDE GOLD BOT — DAGHANDEL (DAG, ONBEWEZEN)",
                 f"Instap: {UITLEG[self.variant]} · richting = D1-trend (EMA20/50, gesloten candles)",
                 f"Volume {self.volume} lot · stop = €{self.max_loss:.0f} incl. kosten · meeloopstop vanaf "
                 f"+€{self.trail_from:.0f} · uit 16:50 NY"]
        if day is not None:
            ent = entry_utc(day, self.variant)
            lines.append(f"Handelsdag {day.isoformat()}: instap {fmt_nl(ent)[:16]} NL · "
                         f"{'al gehandeld' if self.traded_on(day) else 'nog niet gehandeld'} · resultaat €{self.day_result(day):+.2f}")
        else:
            lines.append("Weekend: geen handelsdag.")
        rel = self.db.get(f"{self.prefix}_vrijgegeven_utc")
        lines.append(f"Opgeteld netto sinds vrijgave{' ' + fmt_nl(parse_iso(rel))[:16] if rel else ' (start)'}: "
                     f"€{self.since_release():+.2f} (blokkade bij −€{self.block_eur:.0f})")
        lines.append("Geblokkeerd: " + (f"JA — vrijgeven met {self.cmd}_vrijgeven" if self.blocked() else "nee"))
        n = len(self._ledger())
        lines.append(f"Gesloten {self.leg}-trades totaal: {n}")
        return "\n".join(lines)

    def info(self, now: datetime | None = None) -> dict:
        now = now or utc_now()
        day = trading_day(now)
        return {"instap": self.variant, "geblokkeerd": self.blocked(), "sinds_vrijgave_eur": self.since_release(),
                "vandaag_eur": self.day_result(day) if day else 0.0,
                "vandaag_gehandeld": self.traded_on(day) if day else False}

    # ------------------------------------------------------------------ signalen
    def release(self, sig) -> None:
        """Engine: instap vóór verzending tegengehouden → binnen het instapvenster opnieuw proberen."""
        if sig.candle_utc is not None:
            day = trading_day(sig.candle_utc + timedelta(minutes=1))
            self._done.discard(day)

    def manage(self, position, now: datetime, bar) -> Signal:
        """Open positie van deze poot: uiterlijk 16:50 NY van haar handelsdag sluiten (nooit door pauze/weekend)."""
        meta = {"leg": self.leg}
        pday = trading_day(position.open_utc) if position.open_utc else None
        if pday is not None:
            if now >= exit_utc(pday):
                return Signal(CLOSE, f"{self.leg}: einde handelsdag (16:50 NY)", bar.open_utc, meta=meta)
        else:
            ny = now.astimezone(NY_TZ)
            if ny.weekday() >= 5 or EXIT_NY <= ny.time() < DAY_START_NY:
                return Signal(CLOSE, f"{self.leg}: einde handelsdag (16:50 NY)", bar.open_utc, meta=meta)
        return Signal(HOLD, f"{self.leg}-positie open", bar.open_utc, meta=meta)

    def evaluate(self, m1, h1, d1, position=None) -> Signal:
        if not m1:
            return Signal(HOLD, "Geen candles", meta={"leg": LEG})
        bar = m1[-1]
        now = bar.open_utc + timedelta(minutes=1)
        meta = {"leg": LEG}
        if position is not None:
            return self.manage(position, now, bar)
        day = trading_day(now)
        if day is None:
            return Signal(HOLD, "DAG: weekend", bar.open_utc, meta=meta)
        ent = entry_utc(day, self.variant)
        if not ent <= now < ent + timedelta(minutes=ENTRY_WINDOW_MIN) or now >= exit_utc(day):
            return Signal(HOLD, f"DAG: wacht op instap ({UITLEG[self.variant]})", bar.open_utc, meta=meta)
        if day in self._done:
            return Signal(HOLD, "DAG: vandaag al beoordeeld", bar.open_utc, meta=meta)
        self._done.add(day)
        if self.blocked():
            return Signal(HOLD, f"DAG GEBLOKKEERD (opgeteld ≤ −€{self.block_eur:.0f}); /dag_vrijgeven", bar.open_utc, meta=meta)
        if self.traded_on(day):
            return Signal(HOLD, "DAG: vandaag al een trade (max 1 per handelsdag)", bar.open_utc, meta=meta)
        if self.day_result(day) <= -self.max_loss + 1e-9:
            return Signal(HOLD, f"DAG: dagverlies €{self.max_loss:.0f} bereikt", bar.open_utc, meta=meta)
        direction = trend(d1, now)
        if direction == 0:
            return Signal(HOLD, "DAG: geen D1-trend (slot/EMA20/EMA50 niet op een rij) → geen trade", bar.open_utc, meta=meta)
        e = bar.close
        if VARIANTEN[self.variant][2]:
            ok = confirm(h1, day, e, direction, now)
            if not ok:
                why = "geen H1-data vanaf 18:00 NY" if ok is None else "beweging sinds 18:00 NY gaat tegen de trend in"
                return Signal(HOLD, f"DAG: geen bevestiging ({why})", bar.open_utc, meta=meta)
        side = BUY if direction > 0 else SELL
        d = e * 0.007                                  # voorlopig; de engine rekent de echte €25-stop uit
        sl = round(e - d, 2) if side == BUY else round(e + d, 2)
        reason = (f"DAG daghandel {'BUY' if side == BUY else 'SELL'} mee met de D1-trend · {UITLEG[self.variant]} · "
                  f"uit uiterlijk 16:50 NY (ONBEWEZEN)")
        return Signal(side, reason, bar.open_utc, e, sl, 0.0, dict(meta))

    def levels(self, side: str, price: float, spread: float, spec, rate: float) -> tuple[float, float] | None:
        """(SL, TP) voor de echte instapprijs: €-stop incl. kosten, geen vast doel (TP 0)."""
        d = stop_distance(price, self.volume, spread, spec, rate, self.max_loss)
        if d is None:
            return None
        sl = price - d if side == BUY else price + d
        return round(sl, spec.digits), 0.0

    # ------------------------------------------------------------------ meeloopstop
    def trail_plan(self, positions, tick, rate: float, spec, orig_sl) -> list[tuple[object, float, str]]:
        """(positie, nieuwe stop, uitleg) voor posities van deze poot. orig_sl(pos) = oorspronkelijke stop uit de orders-tabel."""
        if tick is None:
            return []
        out = []
        for pos in positions:
            if not is_dag(pos.comment, self.leg):
                continue
            k = pos.ticket
            orig = self.db.get(f"{self.prefix}_orig_{k}")
            if orig is None:
                orig = orig_sl(pos) or pos.sl
                if not orig:
                    continue
                self.db.set(f"{self.prefix}_orig_{k}", orig)
            dist = abs(pos.price_open - orig)
            if dist <= 0:
                continue
            px = tick.bid if pos.side == BUY else tick.ask
            best = self.db.get(f"{self.prefix}_best_{k}")
            best = px if best is None else (max(best, px) if pos.side == BUY else min(best, px))
            self.db.set(f"{self.prefix}_best_{k}", best)
            active = bool(self.db.get(f"{self.prefix}_meeloop_{k}"))
            if not active:
                if net_eur(pos, rate) < self.trail_from:
                    continue                                   # onder +€25: stop blijft op de originele plek
                self.db.set(f"{self.prefix}_meeloop_{k}", True)
            gap = (spec.stops_level_points or 0) * spec.point if spec else 0.0
            if pos.side == BUY:
                sl = max(best - dist, pos.price_open)          # eerste stap minstens break-even
                sl = math.floor(sl / spec.tick_size + 1e-9) * spec.tick_size
                if sl > tick.bid - gap or (pos.sl and sl < pos.sl + self.min_step):
                    continue                                   # te dicht bij de koers of geen verbetering: niets doen
            else:
                sl = min(best + dist, pos.price_open)
                sl = math.ceil(sl / spec.tick_size - 1e-9) * spec.tick_size
                if sl < tick.ask + gap or (pos.sl and sl > pos.sl - self.min_step):
                    continue
            out.append((pos, round(sl, spec.digits), f"meeloopstop {self.leg}: beste koers {best:.2f}, afstand {dist:.2f}"))
        return out

    def forget(self, ticket: int) -> None:
        for k in ("orig", "best", "meeloop", "gemeld"):
            self.db._x("DELETE FROM state WHERE key=?", (f"{self.prefix}_{k}_{ticket}",))
