"""Oefenarena — de bot oefent 24/7 met papieren trades op de LIVE koers (eigenaar 15-12-2026 20:46: 'gooi hem in het
diepe en laat hem zelf naar boven zwemmen; praktijk beoefenen, 24/7 leren').

- 60 'spelers', elk een eigen tactiek: 1-3 voorwaarden op live kenmerken (kracht van de beweging over 1m..4u, positie
  in de range van het laatste uur / 4 uur, uur van de dag) + richting (BUY of SELL) + stop + doel + max duur.
- Een speler stapt in zodra zijn voorwaarden WAAR worden (niet bij elke seconde opnieuw), op de echte ask (BUY) of
  bid (SELL) van dat moment; uitstap op de tick die stop of doel raakt (bid voor BUY, ask voor SELL) of na de max duur.
  Kosten: spread zit erin via bid/ask, commissie 0,07 USD/oz eraf. Resultaat in R (1 R = de stop).
- Evolutie elke 4 uur: spelers met ≥ 10 trades en een negatief gemiddelde vallen af (zwakste eerst, max 25%),
  de besten krijgen gemuteerde kinderen, plus een paar nieuwe willekeurige.
- Eerlijk tellen: wie na ≥ 30 trades gemiddeld ≥ +0,10 R haalt, wordt KANDIDAAT en wordt BEVROREN; alleen de trades
  daarna (vooruit) tellen voor het oordeel (≥ 30 vooruit, gem > 0, t ≥ 2). Selectie op dezelfde trades zou toeval
  belonen. Een geslaagde kandidaat wordt GEMELD; activeren voor demo-orders gebeurt alleen met akkoord eigenaar.
Papier, geen orders, geen invloed op het account.
"""
from __future__ import annotations

import bisect
import json
import logging
import math
import random
from datetime import timedelta

from core.timeutil import iso

log = logging.getLogger("cgb.arena")

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS arena_spelers (id INTEGER PRIMARY KEY, gen INTEGER, ouder INTEGER, regel TEXT,
       status TEXT, n INTEGER DEFAULT 0, som_r REAL DEFAULT 0, som_r2 REAL DEFAULT 0, winst INTEGER DEFAULT 0,
       n_vooruit INTEGER DEFAULT 0, som_vooruit REAL DEFAULT 0, som2_vooruit REAL DEFAULT 0, geboren_utc TEXT,
       gestopt_utc TEXT)""",
    """CREATE TABLE IF NOT EXISTS arena_trades (id INTEGER PRIMARY KEY, speler INTEGER, side TEXT, open_utc TEXT,
       open_px REAL, sl REAL, tp REAL, close_utc TEXT, close_px REAL, r REAL, reden TEXT, vooruit INTEGER)""",
)
FEATURES = {   # naam: (min, max) voor willekeurige drempels
    "k1": (-1.5, 1.5), "k5": (-1.5, 1.5), "k15": (-1.5, 1.5), "k60": (-1.5, 1.5), "k240": (-1.5, 1.5),
    "pos60": (0.0, 1.0), "pos240": (0.0, 1.0), "uur": (0, 24),
}
HOR = {"k1": 60, "k5": 300, "k15": 900, "k60": 3600, "k240": 14400}
COMMISSIE = 0.07


def features(live, atr: float | None) -> dict | None:
    """Live kenmerken uit de tickstroom (één keer per seconde, gedeeld door alle spelers)."""
    if not live._t or not atr:
        return None
    t, b = live._t, live._b
    now, px = t[-1], b[-1]
    f = {}
    for k, sec in HOR.items():
        ref = live._price_at(now - sec * 1000)
        if ref is None:
            return None
        f[k] = (px - ref) / (atr * math.sqrt(sec / 300.0))
    for k, sec in (("pos60", 3600), ("pos240", 14400)):
        i = bisect.bisect_left(t, now - sec * 1000)
        if t[0] > now - sec * 1000 + 60_000:          # te weinig geschiedenis
            return None
        seg = b[i:]
        hi, lo = max(seg), min(seg)
        f[k] = (px - lo) / (hi - lo) if hi > lo else 0.5
    from datetime import datetime, timezone
    f["uur"] = datetime.fromtimestamp(now / 1000, tz=timezone.utc).hour
    return f


def random_rule(rng: random.Random) -> dict:
    conds = []
    for name in rng.sample(list(FEATURES), rng.randint(1, 3)):
        lo, hi = FEATURES[name]
        if name == "uur":
            a = rng.randint(0, 23)
            conds.append([name, "in", [a, (a + rng.randint(2, 8)) % 24]])
        else:
            conds.append([name, rng.choice([">", "<"]), round(rng.uniform(lo, hi), 2)])
    return {"voorwaarden": conds, "richting": rng.choice(["BUY", "SELL"]),
            "stop_pct": rng.choice([0.002, 0.003, 0.004, 0.005, 0.007]), "doel_x": rng.choice([1.0, 1.5, 2.0, 3.0]),
            "max_min": rng.choice([15, 30, 60, 120, 240])}


def mutate(rule: dict, rng: random.Random) -> dict:
    r = json.loads(json.dumps(rule))
    k = rng.random()
    if k < 0.5 and r["voorwaarden"]:
        c = rng.choice(r["voorwaarden"])
        if c[1] == "in":
            c[2] = [(c[2][0] + rng.choice([-1, 1])) % 24, (c[2][1] + rng.choice([-1, 1])) % 24]
        else:
            lo, hi = FEATURES[c[0]]
            c[2] = round(min(hi, max(lo, c[2] + rng.gauss(0, (hi - lo) * 0.1))), 2)
    elif k < 0.65:
        r["stop_pct"] = rng.choice([0.002, 0.003, 0.004, 0.005, 0.007])
    elif k < 0.8:
        r["doel_x"] = rng.choice([1.0, 1.5, 2.0, 3.0])
    elif k < 0.9:
        r["max_min"] = rng.choice([15, 30, 60, 120, 240])
    elif len(r["voorwaarden"]) < 3:
        r["voorwaarden"].append(random_rule(rng)["voorwaarden"][0])
    else:
        r["voorwaarden"].pop(rng.randrange(len(r["voorwaarden"])))
    return r


def holds(rule: dict, f: dict) -> bool:
    for name, op, v in rule["voorwaarden"]:
        x = f.get(name)
        if x is None:
            return False
        if op == ">" and not x > v:
            return False
        if op == "<" and not x < v:
            return False
        if op == "in":
            a, b = v
            if not ((a <= x < b) if a < b else (x >= a or x < b)):
                return False
    return True


def describe(rule: dict) -> str:
    nm = {"k1": "kracht 1m", "k5": "kracht 5m", "k15": "kracht 15m", "k60": "kracht 1u", "k240": "kracht 4u",
          "pos60": "positie in 1u-range", "pos240": "positie in 4u-range", "uur": "UTC-uur"}
    parts = [f"{nm[n]} {o} {v}" if o != "in" else f"{nm[n]} {v[0]}-{v[1]}" for n, o, v in rule["voorwaarden"]]
    return (f"{rule['richting']} als " + " en ".join(parts) +
            f" · stop {rule['stop_pct'] * 100:.1f}% · doel {rule['doel_x']}x · max {rule['max_min']} min")


class Arena:
    def __init__(self, db, tg, cfg: dict | None = None, seed: int | None = None):
        self.db, self.tg, self.cfg = db, tg, cfg or {}
        self.rng = random.Random(seed)
        for s in SCHEMA:
            db.conn.execute(s)
        self.size = int(self.cfg.get("spelers", 60))
        self.open: dict[int, dict] = {}            # speler-id → open papieren positie
        self.prev: dict[int, bool] = {}            # voorwaarden vorige seconde (instap alleen bij 'wordt waar')
        self.cool: dict[int, int] = {}             # speler-id → ms tot wanneer niet opnieuw instappen
        self.cursor = 0                            # tick-tijd (ms) tot waar posities zijn afgehandeld
        # na een herstart: open papieren posities zijn niet meer te volgen → als 'afgebroken' boeken (geen R)
        db._x("UPDATE arena_trades SET reden='afgebroken (herstart)' WHERE close_utc IS NULL AND reden IS NULL")
        self.players = {r[0]: {"id": r[0], "regel": json.loads(r[1]), "status": r[2]} for r in db.conn.execute(
            "SELECT id, regel, status FROM arena_spelers WHERE status IN ('actief','kandidaat')").fetchall()}
        self.gen = (db.conn.execute("SELECT MAX(gen) FROM arena_spelers").fetchone()[0] or 0)
        if not self.players:
            self.gen = 1
            for _ in range(self.size):
                self._born(random_rule(self.rng), None)
        self.last_evolve = db.get("arena_laatste_evolutie")
        self.last_report = db.get("arena_laatste_rapport")

    # ------------------------------------------------------------------ spelers
    def _born(self, rule, parent, now=None) -> int:
        cur = self.db._x("INSERT INTO arena_spelers(gen, ouder, regel, status, geboren_utc) VALUES(?,?,?,?,?)",
                         (self.gen, parent, json.dumps(rule), "actief", iso(now) if now else None))
        pid = cur.lastrowid if hasattr(cur, "lastrowid") else self.db.conn.execute(
            "SELECT MAX(id) FROM arena_spelers").fetchone()[0]
        self.players[pid] = {"id": pid, "regel": rule, "status": "actief"}
        return pid

    # ------------------------------------------------------------------ elke seconde
    def step(self, now, live, atr: float | None) -> None:
        if not live._t:
            return
        self._settle(live, now)
        f = features(live, atr)
        if f is not None:
            t_ms, bid, ask = live._t[-1], live._b[-1], live._a[-1]
            for pid, p in list(self.players.items()):
                ok = holds(p["regel"], f)
                was = self.prev.get(pid, True)       # na start/herstart eerst een 'onwaar' zien: geen instap-lawine
                self.prev[pid] = ok
                if ok and not was and pid not in self.open and self.cool.get(pid, 0) <= t_ms:
                    self._enter(pid, p, now, t_ms, bid, ask)
        self._maybe_evolve(now)
        self._maybe_report(now)

    def _enter(self, pid, p, now, t_ms, bid, ask):
        r = p["regel"]
        side = r["richting"]
        px = ask if side == "BUY" else bid
        stop = round(px * r["stop_pct"], 2)
        sl = px - stop if side == "BUY" else px + stop
        tp = px + stop * r["doel_x"] if side == "BUY" else px - stop * r["doel_x"]
        fwd = 1 if p["status"] == "kandidaat" else 0
        cur = self.db._x("INSERT INTO arena_trades(speler, side, open_utc, open_px, sl, tp, vooruit) VALUES(?,?,?,?,?,?,?)",
                         (pid, side, iso(now), px, round(sl, 2), round(tp, 2), fwd))
        tid = cur.lastrowid if hasattr(cur, "lastrowid") else self.db.conn.execute(
            "SELECT MAX(id) FROM arena_trades").fetchone()[0]
        self.open[pid] = {"tid": tid, "side": side, "px": px, "sl": sl, "tp": tp, "stop": stop, "t0": t_ms,
                          "tmax": t_ms + r["max_min"] * 60_000, "fwd": fwd}

    def _settle(self, live, now):
        """Alle ticks sinds de vorige ronde langslopen: raakt een open positie stop of doel? (tick-precies)"""
        t = live._t
        i0 = bisect.bisect_right(t, self.cursor)
        if not self.open:
            self.cursor = t[-1]
            return
        for j in range(i0, len(t)):
            tm, bid, ask = t[j], live._b[j], live._a[j]
            for pid in list(self.open):
                o = self.open[pid]
                if tm <= o["t0"]:
                    continue
                px = bid if o["side"] == "BUY" else ask
                hit = None
                if o["side"] == "BUY":
                    hit = "stop" if bid <= o["sl"] else "doel" if bid >= o["tp"] else None
                else:
                    hit = "stop" if ask >= o["sl"] else "doel" if ask <= o["tp"] else None
                if hit is None and tm >= o["tmax"]:
                    hit = "tijd"
                if hit:
                    self._close(pid, o, tm, px, hit)
        self.cursor = t[-1]

    def _close(self, pid, o, tm, px, why):
        from datetime import datetime, timezone
        gross = (px - o["px"]) if o["side"] == "BUY" else (o["px"] - px)
        r = (gross - COMMISSIE) / o["stop"]
        self.db._x("UPDATE arena_trades SET close_utc=?, close_px=?, r=?, reden=? WHERE id=?",
                   (iso(datetime.fromtimestamp(tm / 1000, tz=timezone.utc)), px, round(r, 4), why, o["tid"]))
        if o["fwd"]:
            self.db._x("UPDATE arena_spelers SET n_vooruit=n_vooruit+1, som_vooruit=som_vooruit+?, "
                       "som2_vooruit=som2_vooruit+? WHERE id=?", (r, r * r, pid))
        else:
            self.db._x("UPDATE arena_spelers SET n=n+1, som_r=som_r+?, som_r2=som_r2+?, winst=winst+? WHERE id=?",
                       (r, r * r, 1 if r > 0 else 0, pid))
        del self.open[pid]
        self.cool[pid] = tm + 5 * 60_000
        log.info("Oefentrade speler %d %s %s: %+.2f R (%s)", pid, o["side"], why, r, describe(self.players[pid]["regel"])
                 if pid in self.players else "")
        self._check_candidate(pid)

    # ------------------------------------------------------------------ eerlijk oordeel
    def _check_candidate(self, pid):
        row = self.db.conn.execute("SELECT status, n, som_r, n_vooruit, som_vooruit, som2_vooruit, regel FROM "
                                   "arena_spelers WHERE id=?", (pid,)).fetchone()
        if not row:
            return
        st, n, s, nf, sf, s2f, regel = row
        if st == "actief" and n >= 30 and s / n >= 0.10:
            self.db._x("UPDATE arena_spelers SET status='kandidaat' WHERE id=?", (pid,))
            self.players[pid]["status"] = "kandidaat"
            msg = (f"🏊 Oefenarena: speler {pid} is KANDIDAAT ({n} oefentrades, gem {s / n:+.2f} R).\n"
                   f"{describe(json.loads(regel))}\nVanaf nu bevroren: alleen de volgende 30 trades tellen voor het oordeel.")
            log.info(msg.replace("\n", " | "))
            self._send(msg)
        elif st == "kandidaat" and nf >= 30:
            m = sf / nf
            sd = math.sqrt(max(s2f / nf - m * m, 1e-12) * nf / (nf - 1))
            t = m / (sd / math.sqrt(nf))
            ok = m > 0 and t >= 2.0
            self.db._x("UPDATE arena_spelers SET status=? WHERE id=?", ("geslaagd" if ok else "afgevallen", pid))
            self.players.pop(pid, None)
            msg = (f"🏊 Oefenarena: kandidaat {pid} {'GESLAAGD' if ok else 'afgevallen'} op {nf} vooruit-trades "
                   f"(gem {m:+.2f} R, t {t:.2f}).\n{describe(json.loads(regel))}" +
                   ("\nNiet actief: demo-orders alleen met jouw akkoord." if ok else ""))
            log.info(msg.replace("\n", " | "))
            self._send(msg)

    # ------------------------------------------------------------------ evolutie
    def _maybe_evolve(self, now):
        hours = float(self.cfg.get("evolutie_uren", 4))
        if self.last_evolve and now - _p(self.last_evolve) < timedelta(hours=hours):
            return
        if self.last_evolve is None:
            self.last_evolve = iso(now)
            self.db.set("arena_laatste_evolutie", self.last_evolve)
            return
        rows = self.db.conn.execute("SELECT id, n, som_r FROM arena_spelers WHERE status='actief'").fetchall()
        ranked = sorted([(s / n, i) for i, n, s in rows if n >= 10], reverse=True)
        losers = [i for m, i in sorted(ranked)[: max(1, len(rows) // 4)] if m < 0]
        for i in losers:
            if i in self.open:
                continue
            self.db._x("UPDATE arena_spelers SET status='verdronken', gestopt_utc=? WHERE id=?", (iso(now), i))
            self.players.pop(i, None)
        self.gen += 1
        top = [i for m, i in ranked[:5] if m > 0]
        while sum(1 for p in self.players.values() if p["status"] == "actief") < self.size:
            if top and self.rng.random() < 0.7:
                par = self.rng.choice(top)
                self._born(mutate(self.players[par]["regel"], self.rng), par, now)
            else:
                self._born(random_rule(self.rng), None, now)
        self.last_evolve = iso(now)
        self.db.set("arena_laatste_evolutie", self.last_evolve)
        log.info("Oefenarena generatie %d: %d verdronken, %d kinderen/nieuw", self.gen, len(losers), len(losers))

    def _maybe_report(self, now):
        st = self.status(now)
        self.db.set("arena_status", st)
        key = now.date().isoformat()
        if now.hour == 21 and self.last_report != key:          # 21 UTC = 22 NL: dagrapport
            self.last_report = key
            self.db.set("arena_laatste_rapport", key)
            best = "\n".join(f"• {b['id']}: {b['n']} trades, gem {b['gem_r']:+.2f} R — {b['regel']}" for b in st["top"][:3])
            self._send(f"🏊 Oefenarena dag: {st['trades_vandaag']} oefentrades, gem {st['gem_vandaag']:+.3f} R, "
                       f"generatie {st['generatie']}, {st['kandidaten']} kandidaat/kandidaten.\nBeste spelers:\n{best}")

    def status(self, now) -> dict:
        day = now.date().isoformat()
        n, s = self.db.conn.execute("SELECT COUNT(*), COALESCE(SUM(r),0) FROM arena_trades WHERE r IS NOT NULL AND "
                                    "close_utc >= ?", (day,)).fetchone()
        tot = self.db.conn.execute("SELECT COUNT(*) FROM arena_trades WHERE r IS NOT NULL").fetchone()[0]
        top = [{"id": i, "n": nn, "gem_r": round(ss / nn, 3), "regel": describe(json.loads(rg)), "status": stt}
               for i, nn, ss, rg, stt in self.db.conn.execute(
                   "SELECT id, n, som_r, regel, status FROM arena_spelers WHERE n >= 5 AND status IN ('actief','kandidaat') "
                   "ORDER BY som_r * 1.0 / n DESC LIMIT 5").fetchall()]
        last = [{"tijd": t, "speler": sp, "side": sd, "r": r, "reden": why} for t, sp, sd, r, why in self.db.conn.execute(
            "SELECT close_utc, speler, side, r, reden FROM arena_trades WHERE r IS NOT NULL ORDER BY id DESC LIMIT 8")]
        kand = self.db.conn.execute("SELECT COUNT(*) FROM arena_spelers WHERE status='kandidaat'").fetchone()[0]
        ges = self.db.conn.execute("SELECT COUNT(*) FROM arena_spelers WHERE status='geslaagd'").fetchone()[0]
        return {"generatie": self.gen, "spelers": len(self.players), "open": len(self.open), "trades_vandaag": n,
                "gem_vandaag": round(s / n, 3) if n else 0.0, "trades_totaal": tot, "kandidaten": kand,
                "geslaagd": ges, "top": top, "laatste": last, "bijgewerkt_utc": iso(now)}

    def _send(self, text):
        try:
            self.tg.send(text)
        except Exception:
            log.warning("Oefenarena: Telegram-bericht mislukt", exc_info=True)


def _p(s):
    from core.timeutil import parse_iso
    return parse_iso(s)
