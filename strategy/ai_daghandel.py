"""AI-DAGHANDEL — poot "AIDAG": de AI kiest ZELF één keer per handelsdag moment en richting voor een eigen
daghandelpositie onder de DAG-regels (besluit eigenaar 16-12-2026 16:22, optie 'Eigen AI-daghandelpositie'). ONBEWEZEN.

Wat de AI kiest: het veld "daghandel" (BUY/SELL/NIETS) in zijn gewone besluit (strategy/ai_trader.py).
Wat de CODE afdwingt (docs/DAGHANDEL_REGELS.md, docs/AI_REGELS.md):
- max één AIDAG-instap per handelsdag (18:00 NY → 17:00 NY, ma-vr; telt via de orders-tabel, overleeft een herstart);
- alleen vóór ai_daghandel.laatste_instap_ny (standaard 12:00 NY) — zo heeft de positie tijd tot 16:50 NY; nooit in
  de dagpauze of het weekend;
- richting = de STERKSTE van koop_score/verkoop_score en R1 + R2 uit het regelboek van de AI;
- niet als AIDAG geblokkeerd is (−€50 opgeteld sinds vrijgave → tot /aidag_vrijgeven);
- positie: vast 0,01 lot, stop = €25 verlies incl. kosten, geen vast doel, meeloopstop vanaf +€25 (zelfde mechaniek
  als DAG: strategy/daghandel.DagLeg), uit uiterlijk 16:50 NY;
- telt NIET mee voor de gewone AI-grenzen (max_posities, R3/R4/R7, R6, AI-daglimiet) en de gewone AI-posities tellen
  niet mee voor AIDAG. De gewone engine-controles (nieuws, spread, botplafond, drawdown, pauze, marge, demo-check,
  live-blokkade) gelden wel.
Alle tijden intern UTC; NY-tijd via core/timeutil.NY_TZ (zomer-/wintertijd automatisch).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from datetime import time as dtime

from core.models import BUY, HOLD, SELL, Signal
from core.timeutil import NY_TZ, fmt_nl, parse_iso, utc_now
from strategy.daghandel import DAY_START_NY, DagLeg, exit_utc, trading_day

LEG = "AIDAG"


def parse_hhmm(text: str | None, default: dtime = dtime(12, 0)) -> dtime:
    try:
        h, m = str(text).split(":")
        return dtime(int(h), int(m))
    except (TypeError, ValueError, AttributeError):
        return default


class AIDagLeg(DagLeg):
    leg = LEG
    prefix = "aidag"
    naam = "AI-daghandel (AIDAG)"
    titel = "AI-DAGHANDEL"
    cmd = "/aidag"

    def __init__(self, cfg: dict, db, tg=None, ai=None):
        self._common(cfg, db, tg)
        self.ai = ai
        self.last_entry = parse_hhmm(self.cfg.get("laatste_instap_ny", "12:00"))
        self._last_pick: dict | None = None

    # ------------------------------------------------------------------ venster
    def window(self, now: datetime):
        """(handelsdag, None) als een AIDAG-instap nu mag, anders (handelsdag of None, reden)."""
        day = trading_day(now)
        if day is None:
            return None, "weekend"
        t = now.astimezone(NY_TZ).time()
        if self.last_entry <= t < DAY_START_NY or now >= exit_utc(day):
            return day, f"na {self.last_entry.strftime('%H:%M')} NY (geen tijd meer tot 16:50 NY) of dagpauze"
        return day, None

    def available(self, now: datetime) -> tuple[bool, str]:
        """Voor het marktbeeld van de AI: kan de eigen daghandelpositie vandaag nog?"""
        day, why = self.window(now)
        if why:
            return False, why
        if self.blocked():
            return False, f"geblokkeerd (opgeteld ≤ −€{self.block_eur:.0f}; eigenaar moet vrijgeven)"
        if self.traded_on(day):
            return False, "vandaag al gebruikt (max 1 per handelsdag)"
        if self.day_result(day) <= -self.max_loss + 1e-9:
            return False, f"dagverlies €{self.max_loss:.0f} bereikt"
        return True, f"beschikbaar tot {self.last_entry.strftime('%H:%M')} NY"

    def snapshot_info(self, now: datetime, position=None) -> dict:
        ok, why = self.available(now)
        out = {"beschikbaar": ok and position is None, "uitleg": why if position is None else "al een daghandelpositie open"}
        if position is not None:
            out["open_positie"] = {"richting": position.side, "instap": position.price_open, "sl": position.sl,
                                   "open_resultaat_usd": round(position.profit, 2)}
        return out

    # ------------------------------------------------------------------ signalen
    def release(self, sig) -> None:
        """Engine hield de instap vóór verzending tegen (nieuws, spread, marge …): vastleggen, geen herkansing; bij een
        volgend besluit mag de AI opnieuw kiezen (er is dan nog geen AIDAG-order op deze handelsdag)."""
        p = self._last_pick
        if p is not None and self.ai is not None:
            self.ai.set_day_status(p, "geblokkeerd door engine (risico/nieuws/marge)")
        self._last_pick = None

    def evaluate(self, m1, position=None) -> Signal:
        meta = {"leg": LEG}
        if not m1:
            return Signal(HOLD, "Geen candles", meta=meta)
        bar = m1[-1]
        now = bar.open_utc + timedelta(minutes=1)
        p = self.ai.take_day_pick() if self.ai is not None else None
        if position is not None:
            if p is not None:
                self.ai.set_day_status(p, "al een AIDAG-positie open")
            return self.manage(position, now, bar)
        if p is None:
            return Signal(HOLD, "AIDAG: geen daghandelkeuze van de AI", bar.open_utc, meta=meta)
        side = p["daghandel"]

        def no(status: str) -> Signal:
            self.ai.set_day_status(p, status)
            return Signal(HOLD, f"AIDAG {side}: {status}", bar.open_utc, meta=meta)

        day, why = self.window(now)
        if why:
            return no(why)
        if self.blocked():
            return no(f"GEBLOKKEERD (opgeteld ≤ −€{self.block_eur:.0f}); {self.cmd}_vrijgeven")
        if self.traded_on(day):
            return no("vandaag al een AIDAG-trade (max 1 per handelsdag)")
        if self.day_result(day) <= -self.max_loss + 1e-9:
            return no(f"dagverlies €{self.max_loss:.0f} bereikt")
        sc = p.get("scores")
        if not sc:
            return no("regel R1 (geen koop/verkoopscore)")
        strong = BUY if sc["BUY"] > sc["SELL"] else SELL if sc["SELL"] > sc["BUY"] else None
        if side != strong:
            return no(f"richting ≠ sterkste score (koop {sc['BUY']:.2f} / verkoop {sc['SELL']:.2f})")
        broken = self.ai.score_rules(p, side, sc["BUY"], sc["SELL"])
        if broken:
            return no(f"regel {broken}")
        self.ai.set_day_status(p, "instap")
        self._last_pick = p
        e = bar.close
        d = e * 0.007                                  # voorlopig; de engine rekent de echte €25-stop uit
        sl = round(e - d, 2) if side == BUY else round(e + d, 2)
        reason = (f"AIDAG eigen AI-daghandelpositie {side} (koop {sc['BUY']:.2f} / verkoop {sc['SELL']:.2f}) · "
                  f"€{self.max_loss:.0f}-stop, meeloop vanaf +€{self.trail_from:.0f}, uit uiterlijk 16:50 NY (ONBEWEZEN)")
        return Signal(side, reason, bar.open_utc, e, sl, 0.0, {"leg": LEG, "vertrouwen": max(sc["BUY"], sc["SELL"])})

    # ------------------------------------------------------------------ status
    def status_text(self, now: datetime | None = None) -> str:
        now = now or utc_now()
        day = trading_day(now)
        lines = ["CLAUDE GOLD BOT — AI-DAGHANDEL (AIDAG, ONBEWEZEN)",
                 f"De AI kiest zelf moment en richting (max 1 per handelsdag, instap tot "
                 f"{self.last_entry.strftime('%H:%M')} NY; richting = sterkste score + R1/R2)",
                 f"Volume {self.volume} lot · stop = €{self.max_loss:.0f} incl. kosten · meeloopstop vanaf "
                 f"+€{self.trail_from:.0f} · uit 16:50 NY"]
        if day is not None:
            ok, why = self.available(now)
            lines.append(f"Handelsdag {day.isoformat()}: {'al gehandeld' if self.traded_on(day) else 'nog niet gehandeld'}"
                         f" · resultaat €{self.day_result(day):+.2f} · nu: {why}")
        else:
            lines.append("Weekend: geen handelsdag.")
        rel = self.db.get(f"{self.prefix}_vrijgegeven_utc")
        lines.append(f"Opgeteld netto sinds vrijgave{' ' + fmt_nl(parse_iso(rel))[:16] if rel else ' (start)'}: "
                     f"€{self.since_release():+.2f} (blokkade bij −€{self.block_eur:.0f})")
        lines.append("Geblokkeerd: " + (f"JA — vrijgeven met {self.cmd}_vrijgeven" if self.blocked() else "nee"))
        lines.append(f"Gesloten AIDAG-trades totaal: {len(self._ledger())}")
        try:
            rows = self.db.conn.execute(
                "SELECT daghandel, COUNT(*), SUM(CASE WHEN daghandel_status='instap' THEN 1 ELSE 0 END) FROM ai_decisions "
                "WHERE daghandel IN ('BUY','SELL') GROUP BY daghandel").fetchall()
            if rows:
                lines.append("Keuzes van de AI: " + " · ".join(f"{d} {n}× (instap {i or 0})" for d, n, i in rows))
        except Exception:
            pass
        return "\n".join(lines)

    def info(self, now: datetime | None = None) -> dict:
        now = now or utc_now()
        day = trading_day(now)
        return {"geblokkeerd": self.blocked(), "sinds_vrijgave_eur": self.since_release(),
                "vandaag_eur": self.day_result(day) if day else 0.0,
                "vandaag_gehandeld": self.traded_on(day) if day else False}
