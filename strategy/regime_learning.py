"""Regime-bewaking (H1 + D1) en R-leerlus (opdracht eigenaar 14-12-2026).

1. BEWAKING: elke omslag bearish ↔ bullish op het UUR (H1) en de DAG (D1) gaat naar Telegram, ook als er niet op
   gehandeld wordt ("zodat we in details op de hoogte zijn"). Zelfde regel op beide: BULL = EMA50 > EMA200 én slot >
   EMA50; BEAR = omgekeerd; anders ongewijzigd. Alleen afgeronde candles. D1 = brokerdagen.
2. SCHADUWVARIANTEN R (nooit orders), vooraf vastgelegd in research/prereg_regime_r.md:
   R_basis, R_doel_1R, R_met_D1 (D1-slot boven/onder D1-EMA50 in de richting van de omslag).
   Kosten: 0,32/3650 × prijs per trade; swap niet meegerekend (max 48 u, ±0,02R) — gemeld.
3. REM: laatste 12 R_basis samen ≤ −6R of 8 verliezen op rij → R automatisch op pauze. Weer aan: /leren aan R.
4. VOORSTEL na ≥ 30 metingen, verschil ≥ 0,10R en t ≥ 2,0 — alleen met akkoord eigenaar.
"""
from __future__ import annotations

import logging
from datetime import time as dtime
from datetime import timedelta

from core.timeutil import NY_TZ, fmt_nl, iso, parse_iso
from strategy.g1w3_learning import BRAKE_STREAK, BRAKE_SUM_R, BRAKE_WINDOW, PROPOSE_MIN_DIFF, PROPOSE_MIN_N, PROPOSE_MIN_T, _t
from strategy.regime_r import BEAR, BULL, NAME, RegimeR, ema, regimes

log = logging.getLogger("cgb.regime")
SCHEMA = """CREATE TABLE IF NOT EXISTS r_shadow (variant TEXT, key TEXT, side INTEGER, entry_utc TEXT, entry REAL,
 dist REAL, rr REAL, exit_utc TEXT, exit REAL, result_r REAL, note TEXT, PRIMARY KEY(variant, key))"""
COST_F = 0.32 / 3650
VARIANTS = ("R_basis", "R_doel_1R", "R_met_D1")
ICON = {BULL: "🟢", BEAR: "🔴", None: "⚪"}


class RegimeLearner:
    def __init__(self, db, tg, strategy_r: RegimeR | None = None):
        self.db, self.tg, self.r = db, tg, strategy_r
        db.conn.execute(SCHEMA)
        db.conn.commit()

    # ------------------------------------------------------------------ rem (zelfde sleutel als G1/W3)
    def braked(self, leg: str = "R") -> bool:
        return bool(self.db.get(f"leren_rem_{leg}", False))

    def set_brake(self, on: bool, why: str = "") -> None:
        self.db.set("leren_rem_R", on)
        self.db.event("WARNING" if on else "INFO", "LEREN_REM", f"R {'AAN' if on else 'UIT'} {why}")
        if on:
            self.tg.send(f"⚠️ AUTOMATISCHE REM R (trendomslag)\n{why}\nNieuwe R-trades staan stil. Weer aan: /leren aan R")

    def results(self, variant: str) -> list[float]:
        return [r[0] for r in self.db.conn.execute(
            "SELECT result_r FROM r_shadow WHERE variant=? AND result_r IS NOT NULL ORDER BY entry_utc", (variant,))]

    def _check_brake(self) -> None:
        if self.braked():
            return
        r = self.results("R_basis")
        last, streak = r[-BRAKE_WINDOW:], 0
        for x in reversed(r):
            if x >= 0:
                break
            streak += 1
        if len(last) >= BRAKE_WINDOW and sum(last) <= BRAKE_SUM_R:
            self.set_brake(True, f"laatste {BRAKE_WINDOW} metingen samen {sum(last):+.1f}R (grens {BRAKE_SUM_R}R)")
        elif streak >= BRAKE_STREAK:
            self.set_brake(True, f"{streak} verliezen op rij (grens {BRAKE_STREAK})")

    # ------------------------------------------------------------------ bewaking H1 + D1
    def _watch(self, tf: str, reg, slot, extra: str = "") -> None:
        key = f"regime_{tf}"
        old = self.db.get(key)
        if old is None or reg is None:
            if reg is not None:
                self.db.set(key, {"regime": reg, "sinds": iso(slot)})
            return
        if old.get("regime") != reg:
            self.db.set(key, {"regime": reg, "sinds": iso(slot)})
            label = {"H1": "UUR (H1)", "D1": "DAG (D1)"}[tf]
            self.db.event("INFO", "REGIME_OMSLAG", f"{tf} {NAME[old.get('regime')]} → {NAME[reg]}")
            self.tg.send(f"🔄 TRENDOMSLAG XAUUSD — {label}\n{ICON[old.get('regime')]} {NAME[old.get('regime')]} → "
                         f"{ICON[reg]} {NAME[reg]}\nSlot candle: {fmt_nl(slot)[:16]} NL{extra}")

    def regime_d1(self, d1) -> tuple:
        if not d1 or len(d1) < 210:
            return None, None, None
        rg = regimes(d1)
        e50 = ema([c.close for c in d1], 50)[-1]
        return rg[-1], d1[-1].open_utc + timedelta(days=1), (1 if d1[-1].close > e50 else -1)

    # ------------------------------------------------------------------ schaduw
    def _open(self, variant, key, side, now, price, dist, rr):
        self.db._x("INSERT OR IGNORE INTO r_shadow(variant,key,side,entry_utc,entry,dist,rr) VALUES(?,?,?,?,?,?,?)",
                   (variant, key, side, iso(now), price, dist, rr))

    def _resolve(self, now, m1, flip_to) -> None:
        rows = self.db.conn.execute("SELECT variant, key, side, entry_utc, entry, dist, rr FROM r_shadow "
                                    "WHERE exit_utc IS NULL").fetchall()
        closed = False
        for v, k, side, t0, e, dist, rr in rows:
            t0 = parse_iso(t0)
            sl, tp = e - side * dist, e + side * rr * dist
            x, note = None, ""
            for b in m1:
                if b.open_utc < t0:
                    continue
                if (side == 1 and b.low <= sl) or (side == -1 and b.high >= sl):
                    x, note = sl, "stop"
                    break
                if (side == 1 and b.high >= tp) or (side == -1 and b.low <= tp):
                    x, note = tp, "doel"
                    break
            ny = now.astimezone(NY_TZ)
            if x is None and m1:
                last = m1[-1].close
                if flip_to == -side:
                    x, note = last, "tegengestelde omslag"
                elif now - t0 >= timedelta(hours=48):
                    x, note = last, "48 uur"
                elif ny.weekday() == 4 and ny.time() >= dtime(16, 30) or ny.weekday() >= 5:
                    x, note = last, "vrijdag 16:30 NY"
            if x is None:
                continue
            res = (side * (x - e) - COST_F * e) / dist
            self.db._x("UPDATE r_shadow SET exit_utc=?, exit=?, result_r=?, note=? WHERE variant=? AND key=?",
                       (iso(now), x, res, note, v, k))
            closed = closed or v == "R_basis"
        if closed:
            self._check_brake()

    def step(self, now, m1, h1, d1) -> None:
        """Na strategy.evaluate_all aanroepen (gebruikt de H1-stand van de R-poot)."""
        st = self.r.state if self.r else {}
        dreg, dslot, dside = self.regime_d1(d1)
        if dslot:
            self._watch("D1", dreg, dslot)
        if st.get("h1_slot"):
            ok, why = RegimeR.entry_allowed(st["h1_slot"]) if st.get("omslag") else (True, "")
            extra = ""
            if st.get("omslag"):
                extra = ("\nVerhandeld door poot R (ONBEWEZEN) als de risicoregels het toelaten." if ok
                         else f"\nNiet verhandeld: {why}.") + f"\nDagregime (D1): {NAME[dreg]}"
            self._watch("H1", st.get("regime"), st["h1_slot"], extra)
        flip_to = st["omslag"][1] if st.get("omslag") else None
        self._resolve(now, m1 or [], flip_to)
        if st.get("omslag") and m1:
            slot = st["h1_slot"]
            ok, _ = RegimeR.entry_allowed(slot)
            if ok and now - slot <= timedelta(minutes=5):
                side, e, a = flip_to, m1[-1].close, st.get("atr") or 0.0
                dist = min(1.5 * a, 0.006 * e) if a else 0.006 * e
                key = iso(slot)
                if not self.db.conn.execute("SELECT 1 FROM r_shadow WHERE variant='R_basis' AND exit_utc IS NULL "
                                            "AND key != ?", (key,)).fetchone():
                    self._open("R_basis", key, side, now, e, dist, 2.0)
                    self._open("R_doel_1R", key, side, now, e, dist, 1.0)
                    if dside == side:
                        self._open("R_met_D1", key, side, now, e, dist, 2.0)

    # ------------------------------------------------------------------ rapport
    def status_text(self) -> str:
        L = ["📐 MARKTREGIME XAUUSD (EMA50/EMA200)"]
        for tf, label in (("H1", "Uur (H1)"), ("D1", "Dag (D1)")):
            s = self.db.get(f"regime_{tf}") or {}
            reg = s.get("regime")
            since = fmt_nl(parse_iso(s["sinds"]))[:16] + " NL" if s.get("sinds") else "—"
            L.append(f"{label}: {ICON[reg]} {NAME[reg]} sinds {since}")
        L.append(f"Poot R (handelt H1-omslag, ONBEWEZEN): rem {'AAN' if self.braked() else 'uit'}")
        return "\n".join(L)

    def proposals(self) -> list[str]:
        base = dict(self._pairs("R_basis"))
        out = []
        for v in VARIANTS[1:]:
            pairs = [(k, r) for k, r in self._pairs(v) if k in base]
            if len(pairs) < PROPOSE_MIN_N:
                continue
            diff = [r - base[k] for k, r in pairs]
            m = sum(diff) / len(diff)
            if m >= PROPOSE_MIN_DIFF and _t(diff) >= PROPOSE_MIN_T:
                out.append(f"VOORSTEL R: overschakelen naar {v} (+{m:.2f}R per trade, t {_t(diff):.1f}, n {len(diff)}). "
                           "Alleen na akkoord eigenaar.")
        return out

    def _pairs(self, variant):
        return self.db.conn.execute("SELECT key, result_r FROM r_shadow WHERE variant=? AND result_r IS NOT NULL",
                                    (variant,)).fetchall()

    def report(self) -> str:
        L = ["LEERLUS R — trendomslag (schaduwvarianten, geen orders)", f"R: rem {'AAN' if self.braked() else 'uit'}"]
        for v in VARIANTS:
            r = self.results(v)
            L.append(f"  {v}: n {len(r)}, gem {sum(r) / len(r):+.2f}R, totaal {sum(r):+.1f}R" if r else f"  {v}: nog geen metingen")
        L += self.proposals() or [f"Nog geen voorstel (minimaal {PROPOSE_MIN_N} metingen nodig)."]
        return "\n".join(L)

    def summary_line(self) -> str:
        n = self.db.conn.execute("SELECT COUNT(*) FROM r_shadow WHERE result_r IS NOT NULL").fetchone()[0]
        h = (self.db.get("regime_H1") or {}).get("regime")
        d = (self.db.get("regime_D1") or {}).get("regime")
        return (f"Regime: uur {ICON[h]} {NAME[h]} · dag {ICON[d]} {NAME[d]} · leerlus R: {n} metingen"
                + (", REM R" if self.braked() else ""))


class Learners:
    """Bundelt de G1/W3- en R-leerlus achter één interface voor de engine."""

    def __init__(self, g1w3, regime):
        self.g1w3, self.regime = g1w3, regime

    def braked(self, leg: str) -> bool:
        return bool(self.g1w3.db.get(f"leren_rem_{leg}", False))

    def step(self, now, broker, market_open):
        self.g1w3.step(now, broker, market_open)

    def command(self, text: str) -> str:
        parts = text.split()
        if len(parts) >= 3 and parts[1] == "aan" and parts[2].upper() == "R":
            self.regime.set_brake(False, "handmatig door eigenaar")
            return "Rem R uit. Nieuwe R-trades weer toegestaan."
        if len(parts) >= 3 and parts[1] == "aan":
            return self.g1w3.command(text)
        return self.g1w3.report() + "\n\n" + self.regime.report()

    def report(self) -> str:
        return self.command("/leren")

    def summary_line(self) -> str:
        return self.g1w3.summary_line() + "\n" + self.regime.summary_line()

    def proposals(self) -> list[str]:
        return self.g1w3.proposals() + self.regime.proposals()
