"""G1/W3-LEERLUS — 'zichzelf slimmer maken' binnen de vaste regels (opdracht eigenaar 13-12-2026).

Wat het doet (automatisch, elke week):
1. SCHADUWVARIANTEN meten: naast de live regel worden vooraf vastgelegde varianten op papier meegehandeld
   (nooit orders). Zo groeit er per variant een eigen live-trackrecord.
2. AUTOMATISCHE REM (alleen risico verlagen, dus toegestaan): verliest de live regel van een poot (basisvariant) in
   de laatste 12 metingen samen ≥ 6R, of 8× achter elkaar, dan zet de bot die poot zelf op pauze + Telegram-melding.
   Weer aan met /leren aan G1|W3.
3. VOORSTEL, GEEN ZELFSTANDIGE WIJZIGING: is een variant na ≥ 30 metingen duidelijk beter dan de basis
   (verschil ≥ 0,10R per trade én t-waarde van het verschil ≥ 2,0), dan stuurt de bot een VOORSTEL. Overschakelen
   gebeurt alleen na akkoord van de eigenaar (masterprompt: AI wijzigt nooit zelfstandig regels/productiecode).

Varianten (vooraf vastgelegd 13-12-2026, niet tunen):
  G1_basis        = live regel: long vr 14:00 NY → zo 18:30 NY, stop 0,6%
  G1_zonder_stop  = onderzoeksversie (alleen tijd-uitstap)
  G1_na_daling    = alleen als de prijs bij instap lager is dan ±3 handelsdagen eerder (300 M15-candles)
  G1_na_stijging  = alleen als hoger
  W3_basis        = live regel: short zo 18:31 NY → ma 16:50 NY, stop 0,6%
  W3_na_gap_op    = alleen als de heropening (zo 18:31) hoger ligt dan de G1-instap van vrijdag
  W3_na_gap_neer  = alleen als lager
R = resultaat in % / 0,6 (de stopafstand). Kosten: commissie 0,07 USD/oz + spread zit in ask/bid; G1 1 nacht swap.
"""
from __future__ import annotations

import logging
import math
from datetime import timedelta

from core.timeutil import NY_TZ, iso, parse_iso

log = logging.getLogger("cgb.leren")

SCHEMA = """CREATE TABLE IF NOT EXISTS g1w3_shadow (leg TEXT, variant TEXT, key TEXT, entry_utc TEXT, entry REAL,
 exit_utc TEXT, exit REAL, result_r REAL, note TEXT, PRIMARY KEY(variant, key))"""
SL = 0.006
COMMISSION, SWAP_PCT = 0.07, 0.766 / 3650 * 100
VARIANTS = {"G1": ("G1_basis", "G1_zonder_stop", "G1_na_daling", "G1_na_stijging"),
            "W3": ("W3_basis", "W3_na_gap_op", "W3_na_gap_neer")}
BRAKE_WINDOW, BRAKE_SUM_R, BRAKE_STREAK = 12, -6.0, 8
PROPOSE_MIN_N, PROPOSE_MIN_DIFF, PROPOSE_MIN_T = 30, 0.10, 2.0


def _t(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    if sd == 0:
        return math.copysign(math.inf, m) if m else 0.0
    return m / sd * math.sqrt(n)


class G1W3Learner:
    def __init__(self, db, tg):
        self.db, self.tg = db, tg
        db.conn.execute(SCHEMA)
        db.conn.commit()

    # ------------------------------------------------------------------ rem
    def braked(self, leg: str) -> bool:
        return bool(self.db.get(f"leren_rem_{leg}", False))

    def set_brake(self, leg: str, on: bool, why: str = "") -> None:
        self.db.set(f"leren_rem_{leg}", on)
        self.db.event("WARNING" if on else "INFO", "LEREN_REM", f"{leg} {'AAN' if on else 'UIT'} {why}")
        if on:
            self.tg.send(f"⚠️ AUTOMATISCHE REM {leg}\n{why}\nNieuwe {leg}-trades staan stil. Weer aan: /leren aan {leg}")

    def results(self, variant: str) -> list[float]:
        return [r[0] for r in self.db.conn.execute(
            "SELECT result_r FROM g1w3_shadow WHERE variant=? AND result_r IS NOT NULL ORDER BY entry_utc", (variant,))]

    def _check_brake(self, leg: str) -> None:
        if self.braked(leg):
            return
        r = self.results(f"{leg}_basis")
        last = r[-BRAKE_WINDOW:]
        streak = 0
        for x in reversed(r):
            if x < 0:
                streak += 1
            else:
                break
        if len(last) >= BRAKE_WINDOW and sum(last) <= BRAKE_SUM_R:
            self.set_brake(leg, True, f"laatste {BRAKE_WINDOW} metingen samen {sum(last):+.1f}R (grens {BRAKE_SUM_R}R)")
        elif streak >= BRAKE_STREAK:
            self.set_brake(leg, True, f"{streak} verliezen op rij (grens {BRAKE_STREAK})")

    # ------------------------------------------------------------------ meten
    def _open(self, leg, variant, key, now, price, note=""):
        self.db._x("INSERT OR IGNORE INTO g1w3_shadow(leg,variant,key,entry_utc,entry,note) VALUES(?,?,?,?,?,?)",
                   (leg, variant, key, iso(now), price, note))

    def _close(self, variant, key, now, broker, side):
        row = self.db.conn.execute("SELECT entry_utc, entry FROM g1w3_shadow WHERE variant=? AND key=? AND exit_utc IS NULL",
                                   (variant, key)).fetchone()
        if not row:
            return
        t0, e = parse_iso(row[0]), row[1]
        tick = broker.tick()
        if tick is None:
            return
        x = tick.bid if side == 1 else tick.ask
        note = ""
        if not variant.endswith("zonder_stop"):
            stop = e * (1 - side * SL)
            try:
                bars = broker.candles_range("M1", t0, now)
                hit = any((side == 1 and b.low <= stop) or (side == -1 and b.high >= stop) for b in bars)
                if hit:
                    x, note = stop, "stop"
            except Exception:  # simulator of broker zonder historie: stop niet te controleren
                note = "stop niet gecontroleerd"
        pct = side * (x - e) / e * 100 - COMMISSION / e * 100 - (SWAP_PCT if side == 1 else 0.0)
        self.db._x("UPDATE g1w3_shadow SET exit_utc=?, exit=?, result_r=?, note=? WHERE variant=? AND key=?",
                   (iso(now), x, pct / (SL * 100), note, variant, key))

    def step(self, now, broker, market_open: bool) -> None:
        if not market_open:
            return
        ny = now.astimezone(NY_TZ)
        wd, hm = ny.weekday(), ny.hour * 60 + ny.minute
        fri = (ny - timedelta(days=(wd - 4) % 7)).date().isoformat()     # vrijdag van deze week-cyclus
        if wd == 4 and 14 * 60 <= hm < 14 * 60 + 15:
            tick = broker.tick()
            if tick is None:
                return
            m15 = broker.candles("M15", 300) or []
            past = m15[0].close if m15 else None
            for v in VARIANTS["G1"]:
                if v == "G1_na_daling" and not (past and tick.ask < past):
                    continue
                if v == "G1_na_stijging" and not (past and tick.ask >= past):
                    continue
                self._open("G1", v, fri, now, tick.ask)
        if wd == 6 and 18 * 60 + 30 <= hm < 18 * 60 + 45:
            for v in VARIANTS["G1"]:
                self._close(v, fri, now, broker, 1)
            self._check_brake("G1")
        if wd == 6 and 18 * 60 + 31 <= hm < 18 * 60 + 46:
            tick = broker.tick()
            if tick is None:
                return
            g1 = self.db.conn.execute("SELECT entry FROM g1w3_shadow WHERE variant='G1_basis' AND key=?", (fri,)).fetchone()
            for v in VARIANTS["W3"]:
                if v == "W3_na_gap_op" and not (g1 and tick.bid > g1[0]):
                    continue
                if v == "W3_na_gap_neer" and not (g1 and tick.bid <= g1[0]):
                    continue
                self._open("W3", v, fri, now, tick.bid)
        if wd == 0 and 16 * 60 + 50 <= hm < 17 * 60:
            for v in VARIANTS["W3"]:
                self._close(v, fri, now, broker, -1)
            self._check_brake("W3")

    # ------------------------------------------------------------------ rapport + voorstel
    def proposals(self) -> list[str]:
        out = []
        for leg, vs in VARIANTS.items():
            base = dict(zip([r[0] for r in self._pairs(f"{leg}_basis")], [r[1] for r in self._pairs(f"{leg}_basis")]))
            for v in vs[1:]:
                pairs = [(k, r) for k, r in self._pairs(v) if k in base]
                if len(pairs) < PROPOSE_MIN_N:
                    continue
                diff = [r - base[k] for k, r in pairs]
                m = sum(diff) / len(diff)
                if m >= PROPOSE_MIN_DIFF and _t(diff) >= PROPOSE_MIN_T:
                    out.append(f"VOORSTEL {leg}: overschakelen naar {v} (+{m:.2f}R per trade t.o.v. basis, "
                               f"t {_t(diff):.1f}, n {len(diff)}). Alleen na akkoord eigenaar.")
        return out

    def _pairs(self, variant):
        return self.db.conn.execute("SELECT key, result_r FROM g1w3_shadow WHERE variant=? AND result_r IS NOT NULL",
                                    (variant,)).fetchall()

    def report(self) -> str:
        lines = ["LEERLUS G1/W3 (schaduwvarianten, geen orders)"]
        for leg, vs in VARIANTS.items():
            lines.append(f"{leg}: rem {'AAN' if self.braked(leg) else 'uit'}")
            for v in vs:
                r = self.results(v)
                if r:
                    lines.append(f"  {v}: n {len(r)}, gem {sum(r) / len(r):+.2f}R, totaal {sum(r):+.1f}R, t {_t(r):.1f}")
                else:
                    lines.append(f"  {v}: nog geen metingen")
        props = self.proposals()
        lines += props if props else [f"Nog geen voorstel (minimaal {PROPOSE_MIN_N} metingen per variant nodig)."]
        return "\n".join(lines)

    def summary_line(self) -> str:
        n = self.db.conn.execute("SELECT COUNT(*) FROM g1w3_shadow WHERE result_r IS NOT NULL").fetchone()[0]
        p = self.proposals()
        rem = [leg for leg in VARIANTS if self.braked(leg)]
        return f"Leerlus G1/W3: {n} metingen" + (f", REM: {', '.join(rem)}" if rem else "") + (f", {len(p)} voorstel(len)" if p else "")

    def command(self, text: str) -> str:
        parts = text.split()
        if len(parts) >= 3 and parts[1] == "aan" and parts[2].upper() in VARIANTS:
            self.set_brake(parts[2].upper(), False, "handmatig door eigenaar")
            return f"Rem {parts[2].upper()} uit. Nieuwe {parts[2].upper()}-trades weer toegestaan."
        return self.report()
