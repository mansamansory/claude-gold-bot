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
- FAMILIES (eigenaar 15-12-2026 20:50: 'alle bekende taktieken zoals S1, W3 … moeten praktijk leren'): naast de
  vrije spelers (familie 'vrij') krijgt elke bestaande tactiek (S1, G1, W3, R) een eigen familie van spelers die
  PARAMETERVARIANTEN van die tactiek zijn (instapuur, stop, doel, duur, spiegel-richting; R: EMA-paar). De variant
  'basis' = de huidige regels uit de code/config en blijft altijd leven als vergelijking (wordt nooit vervangen en
  nooit kandidaat). Elke 4 uur: binnen de familie valt de zwakste negatieve variant af (≥ familie_min_trades) en
  komt er een mutatie van de beste van de familie bij. Dezelfde eerlijke regels: kandidaat → bevroren → oordeel
  alleen op vooruit-trades; NOOIT automatisch actief (demo alleen met akkoord eigenaar). De echte poten (G1/W3/R)
  en de S1-observatie veranderen hier NIET door.
  Gebeurtenis-gebaseerd op de live tickstroom: S1/G1/W3 stappen in bij het begin van hun tijdvenster (eerste verse
  tick, max 1× per venster) en gaan uit op het tijdstip, de stop of het doel (tick-precies). G1/W3 handelen dus
  hooguit 1× per week per variant → hun oordeel duurt maanden; dat is zo bedoeld. R stapt in binnen 5 min na een
  H1-slot met regime-omslag (afgeronde H1-candles van de engine) en gaat uit bij de volgende omslag/stop/doel/max duur.
  Na een herstart zijn open papieren posities 'afgebroken (herstart)' en tellen niet mee.
- FAMILIE DAG (eigenaar 16-12-2026: daghandel op demo ÉN in de oefenarena): precies 5 vaste spelers, één per
  instapvariant (open/londen/newyork/londen_azie/newyork_nacht, research/prereg_ronde22_daghandel.md). Zelfde regels
  als de echte poot (strategy/daghandel.py): richting = D1-trend uit gesloten D1-candles, max 1× per handelsdag,
  stop 0,7% van de prijs, meeloopstop vanaf +1 R op 1 R afstand (eerst break-even, nooit terug), uit 16:50 NY.
  Basis = de variant uit daghandel.instap. Geen evolutie/mutatie: alle 5 worden naast elkaar gemeten.
Papier, geen orders, geen invloed op het account.
"""
from __future__ import annotations

import bisect
import json
import logging
import math
import random
from datetime import datetime, timedelta, timezone

from core.timeutil import NY_TZ, iso, ny_close_offset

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
MIGRATIONS = ("ALTER TABLE arena_spelers ADD COLUMN familie TEXT DEFAULT 'vrij'",
              "ALTER TABLE arena_spelers ADD COLUMN basis INTEGER DEFAULT 0")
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
    if rule.get("familie"):
        return mutate_family(rule, rng)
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
    if rule.get("familie"):
        return describe_family(rule)
    nm = {"k1": "kracht 1m", "k5": "kracht 5m", "k15": "kracht 15m", "k60": "kracht 1u", "k240": "kracht 4u",
          "pos60": "positie in 1u-range", "pos240": "positie in 4u-range", "uur": "UTC-uur"}
    parts = [f"{nm[n]} {o} {v}" if o != "in" else f"{nm[n]} {v[0]}-{v[1]}" for n, o, v in rule["voorwaarden"]]
    return (f"{rule['richting']} als " + " en ".join(parts) +
            f" · stop {rule['stop_pct'] * 100:.1f}% · doel {rule['doel_x']}x · max {rule['max_min']} min")


# ====================================================================== families (bestaande tactieken)
FAMILIES = ("S1", "G1", "W3", "R", "DAG")
VASTE_FAMILIES = ("DAG",)                 # geen spiegel/mutatie/evolutie: elke variant blijft staan
DAG_STOP_PCT = 0.007                      # prereg ronde 22: stop 0,7% van de instapprijs
DAG_MEELOOP_R = 1.0                       # meeloopstop vanaf +1 R, op 1 R afstand
DAGNAAM = ("ma", "di", "wo", "do", "vr", "za", "zo")
STOP_F = (0.5, 0.75, 1.25, 1.5)          # factoren voor stop-mutaties
DOEL_X = (0.0, 1.0, 1.5, 2.0, 3.0)       # 0 = geen doel (alleen tijd/stop)


def family_seeds(strategy_cfg: dict | None = None) -> dict:
    """Basisregels per tactiek, gelezen uit de echte code/config (niet verzonnen):
    S1: strategy/s1_observer.py ENTRY_FROM/ENTRY_UNTIL/EXIT_AT/ATR_MULT (servertijd, koop, stop 1,5×ATR14 H1, geen doel).
    G1/W3: tijden uit strategy/weekend_g1_w3.py (G1 vr 14:00-14:15 NY → zo 18:30 NY; W3 zo 18:31-18:46 NY → ma 16:50
    NY), stop/doel uit config strategy.g1_sl_pct / w3_sl_pct / g1w3_reward_risk via WeekendG1W3Strategy.
    R: strategy/regime_r.py (EMA50/EMA200 op H1, instap ≤ 5 min na het H1-slot, stop min(r_sl_atr_mult × ATR14,
    r_sl_cap_pct), doel r_reward_risk, max r_max_hours) via RegimeR."""
    from strategy import s1_observer as s1
    from strategy.regime_r import RegimeR
    from strategy.weekend_g1_w3 import WeekendG1W3Strategy
    c = strategy_cfg or {}
    g, r = WeekendG1W3Strategy(c), RegimeR(c)
    return {
        "S1": {"familie": "S1", "soort": "tijd", "klok": "server", "dagen": [0, 1, 2, 3, 4], "richting": "BUY",
               "in_min": s1.ENTRY_FROM, "venster_min": s1.ENTRY_UNTIL - s1.ENTRY_FROM,
               "duur_min": s1.EXIT_AT - s1.ENTRY_FROM, "stop_atr": s1.ATR_MULT, "stop_pct": None, "doel_x": 0.0},
        "G1": {"familie": "G1", "soort": "tijd", "klok": "NY", "dagen": [4], "richting": "BUY",
               "in_min": 14 * 60, "venster_min": 15, "duur_min": 2 * 1440 + (18 * 60 + 30) - 14 * 60,
               "stop_atr": None, "stop_pct": g.g1_sl, "doel_x": g.rr},
        "W3": {"familie": "W3", "soort": "tijd", "klok": "NY", "dagen": [6], "richting": "SELL",
               "in_min": 18 * 60 + 31, "venster_min": 15, "duur_min": 1440 - (18 * 60 + 31) + 16 * 60 + 50,
               "stop_atr": None, "stop_pct": g.w3_sl, "doel_x": g.rr},
        "R": {"familie": "R", "soort": "omslag", "richting": "mee", "ema_snel": 50, "ema_traag": 200,
              "stop_atr": r.mult, "cap_pct": r.cap, "doel_x": r.rr, "max_uur": r.max_hours, "venster_min": 5},
    }


def dag_seeds() -> list[dict]:
    """De 5 DAG-varianten (één speler per instapmoment)."""
    from strategy.daghandel import VARIANTEN
    return [{"familie": "DAG", "soort": "dag", "instap": v, "richting": "trend", "stop_pct": DAG_STOP_PCT,
             "meeloop_r": DAG_MEELOOP_R, "doel_x": 0.0} for v in VARIANTEN]


def mutate_family(rule: dict, rng: random.Random) -> dict:
    """Eén parameter van een tactiek-variant iets verschuiven (de soort tactiek blijft dezelfde)."""
    r = json.loads(json.dumps(rule))
    k = rng.random()
    if k < 0.1:                                                    # spiegel: andere richting
        if r["soort"] == "omslag":
            r["richting"] = "tegen" if r["richting"] == "mee" else "mee"
        else:
            r["richting"] = "SELL" if r["richting"] == "BUY" else "BUY"
    elif r["soort"] == "tijd" and k < 0.4:                          # instapmoment
        r["in_min"] = min(1440 - r["venster_min"], max(0, r["in_min"] + rng.choice([-60, -30, -15, 15, 30, 60])))
    elif r["soort"] == "tijd" and k < 0.6:                          # duur
        r["duur_min"] = max(15, int(round(r["duur_min"] * rng.choice([0.5, 0.75, 1.25, 1.5]))))
    elif r["soort"] == "omslag" and k < 0.4:                        # EMA-paar
        r["ema_snel"] = rng.choice([20, 30, 50, 80, 100])
        r["ema_traag"] = rng.choice([x for x in (100, 150, 200, 300) if x > r["ema_snel"]])
    elif r["soort"] == "omslag" and k < 0.6:
        r["max_uur"] = rng.choice([12, 24, 48, 72])
    elif k < 0.8:                                                  # stop
        f = rng.choice(STOP_F)
        if r.get("stop_atr"):
            r["stop_atr"] = round(r["stop_atr"] * f, 3)
        if r.get("stop_pct"):
            r["stop_pct"] = round(r["stop_pct"] * f, 5)
        if r.get("cap_pct"):
            r["cap_pct"] = round(r["cap_pct"] * f, 5)
    else:                                                          # doel
        r["doel_x"] = rng.choice([x for x in DOEL_X if x != r["doel_x"]])
    return r


def describe_family(r: dict) -> str:
    doel = f"doel {r['doel_x']}x" if r.get("doel_x") else "geen doel"
    if r["soort"] == "dag":
        from strategy.daghandel import UITLEG
        return (f"DAG {UITLEG.get(r['instap'], r['instap'])} · mee met D1-trend · stop {r['stop_pct'] * 100:.1f}% · "
                f"meeloop vanaf +{r['meeloop_r']:g} R · uit 16:50 NY")
    if r["soort"] == "omslag":
        return (f"R {'MEE met' if r['richting'] == 'mee' else 'TEGEN'} de H1-omslag EMA{r['ema_snel']}/{r['ema_traag']}"
                f" · stop min({r['stop_atr']}×ATR, {r['cap_pct'] * 100:.2f}%) · {doel} · max {r['max_uur']} u")
    hm = f"{r['in_min'] // 60:02d}:{r['in_min'] % 60:02d}"
    dagen = "ma-vr" if r["dagen"] == [0, 1, 2, 3, 4] else "/".join(DAGNAAM[d] for d in r["dagen"])
    stop = f"stop {r['stop_atr']}×ATR H1" if r.get("stop_atr") else f"stop {r['stop_pct'] * 100:.2f}%"
    d = r["duur_min"]
    duur = f"{d // 60} u {d % 60:02d}" if d >= 60 else f"{d} min"
    return f"{r['familie']} {r['richting']} {dagen} {hm} {r['klok']}-tijd · uit na {duur} · {stop} · {doel}"


def _wall(now: datetime, klok: str) -> datetime:
    """Wandkloktijd (naief) in de klok van de tactiek: NY, of servertijd volgens de brokerregel (core/timeutil)."""
    if klok == "server":
        return (now + timedelta(seconds=ny_close_offset(now))).replace(tzinfo=None)
    return now.astimezone(NY_TZ).replace(tzinfo=None)


def _from_wall(w: datetime, klok: str) -> datetime:
    if klok == "server":
        g = w.replace(tzinfo=timezone.utc)
        g = g - timedelta(seconds=ny_close_offset(g - timedelta(hours=3)))
        return w.replace(tzinfo=timezone.utc) - timedelta(seconds=ny_close_offset(g))
    return w.replace(tzinfo=NY_TZ).astimezone(timezone.utc)


def _atr_h1(h1, n: int = 14) -> float | None:
    from strategy.regime_r import atr
    try:
        return atr(h1, n) if h1 else None
    except Exception:
        return None


def regime_series(h1, fast: int, slow: int) -> list:
    """Zelfde regel als strategy/regime_r.regimes, maar met instelbaar EMA-paar."""
    from strategy.regime_r import BEAR, BULL, ema
    closes = [c.close for c in h1]
    ef, es = ema(closes, fast), ema(closes, slow)
    cur, out = None, []
    for c, a, b in zip(closes, ef, es):
        if a > b and c > a:
            cur = BULL
        elif a < b and c < a:
            cur = BEAR
        out.append(cur)
    return out


class Arena:
    def __init__(self, db, tg, cfg: dict | None = None, seed: int | None = None, strategy_cfg: dict | None = None,
                 dag_cfg: dict | None = None):
        self.db, self.tg, self.cfg = db, tg, cfg or {}
        self.dag_basis = (dag_cfg or {}).get("instap", "newyork")
        self.rng = random.Random(seed)
        for s in SCHEMA:
            db.conn.execute(s)
        for m in MIGRATIONS:                       # oudere database: kolommen familie/basis toevoegen
            try:
                db.conn.execute(m)
            except Exception:
                pass                               # bestaat al
        db.conn.commit()
        self.size = int(self.cfg.get("spelers", 60))
        self.fam_size = max(2, int(self.cfg.get("familie_spelers", 8)))
        self.fam_min = int(self.cfg.get("familie_min_trades", 8))
        self.seeds = family_seeds(strategy_cfg)
        self.fam_done: dict[int, str] = {}         # speler-id → venster/H1-slot waarin al ingestapt
        self._reg_cache: dict = {}
        self.open: dict[int, dict] = {}            # speler-id → open papieren positie
        self.prev: dict[int, bool] = {}            # voorwaarden vorige seconde (instap alleen bij 'wordt waar')
        self.cool: dict[int, int] = {}             # speler-id → ms tot wanneer niet opnieuw instappen
        self.cursor = 0                            # tick-tijd (ms) tot waar posities zijn afgehandeld
        # na een herstart: open papieren posities zijn niet meer te volgen → als 'afgebroken' boeken (geen R)
        db._x("UPDATE arena_trades SET reden='afgebroken (herstart)' WHERE close_utc IS NULL AND reden IS NULL")
        self.players = {r[0]: {"id": r[0], "regel": json.loads(r[1]), "status": r[2], "familie": r[3] or "vrij",
                               "basis": bool(r[4])} for r in db.conn.execute(
            "SELECT id, regel, status, familie, basis FROM arena_spelers WHERE status IN ('actief','kandidaat')").fetchall()}
        self.gen = (db.conn.execute("SELECT MAX(gen) FROM arena_spelers").fetchone()[0] or 0)
        if not any(p["familie"] == "vrij" for p in self.players.values()):
            self.gen = max(self.gen, 1)
            for _ in range(self.size):
                self._born(random_rule(self.rng), None)
        self._seed_families()
        self.last_evolve = db.get("arena_laatste_evolutie")
        self.last_report = db.get("arena_laatste_rapport")

    # ------------------------------------------------------------------ spelers
    def _born(self, rule, parent, now=None, familie: str = "vrij", basis: bool = False) -> int:
        cur = self.db._x("INSERT INTO arena_spelers(gen, ouder, regel, status, geboren_utc, familie, basis) "
                         "VALUES(?,?,?,?,?,?,?)", (self.gen, parent, json.dumps(rule), "actief",
                                                   iso(now) if now else None, familie, 1 if basis else 0))
        pid = cur.lastrowid if hasattr(cur, "lastrowid") else self.db.conn.execute(
            "SELECT MAX(id) FROM arena_spelers").fetchone()[0]
        self.players[pid] = {"id": pid, "regel": rule, "status": "actief", "familie": familie, "basis": basis}
        return pid

    def _fam_players(self, fam: str, status: str | None = "actief") -> list[dict]:
        return [p for p in self.players.values() if p["familie"] == fam and (status is None or p["status"] == status)]

    def _seed_families(self, now=None) -> None:
        """Per tactiek: basis (huidige regels) + spiegel + gemuteerde buren, tot familie_spelers. Basis altijd aanwezig."""
        self._seed_dag(now)
        for fam in FAMILIES:
            if fam in VASTE_FAMILIES:
                continue
            base = self.seeds[fam]
            if not any(p["basis"] for p in self._fam_players(fam, None)):
                self._born(base, None, now, fam, True)
            bid = next(p["id"] for p in self._fam_players(fam, None) if p["basis"])
            if not any(p["regel"].get("richting") != base["richting"] for p in self._fam_players(fam, None)):
                mirror = json.loads(json.dumps(base))
                mirror["richting"] = {"BUY": "SELL", "SELL": "BUY", "mee": "tegen", "tegen": "mee"}[base["richting"]]
                self._born(mirror, bid, now, fam)
            while len(self._fam_players(fam)) < self.fam_size:
                self._born(mutate_family(base, self.rng), bid, now, fam)

    def _seed_dag(self, now=None) -> None:
        """Familie DAG: precies één speler per instapvariant; basis = daghandel.instap (wordt bij elke start bijgewerkt)."""
        have = {p["regel"].get("instap"): p for p in self._fam_players("DAG", None)}
        for rule in dag_seeds():
            if rule["instap"] not in have:
                self._born(rule, None, now, "DAG", rule["instap"] == self.dag_basis)
        for p in self._fam_players("DAG", None):
            want = p["regel"].get("instap") == self.dag_basis
            if p["basis"] != want:
                p["basis"] = want
                self.db._x("UPDATE arena_spelers SET basis=? WHERE id=?", (1 if want else 0, p["id"]))

    # ------------------------------------------------------------------ elke seconde
    def step(self, now, live, atr: float | None, h1=None, d1=None) -> None:
        """Elke seconde. h1 = afgeronde H1-candles (voor S1-stop en R-regime); zonder h1 slaan S1/R gewoon over.
        d1 = afgeronde D1-candles (NY-dagen) voor de DAG-trend; zonder d1 slaat DAG over."""
        if not live._t:
            return
        self._settle(live, now)
        try:                                       # families mogen de vrije arena nooit hinderen
            self._step_families(now, live, h1, d1)
        except Exception:
            log.exception("Oefenarena families fout")
        f = features(live, atr)
        if f is not None:
            t_ms, bid, ask = live._t[-1], live._b[-1], live._a[-1]
            for pid, p in list(self.players.items()):
                if p["familie"] != "vrij":
                    continue
                ok = holds(p["regel"], f)
                was = self.prev.get(pid, True)       # na start/herstart eerst een 'onwaar' zien: geen instap-lawine
                self.prev[pid] = ok
                if ok and not was and pid not in self.open and self.cool.get(pid, 0) <= t_ms:
                    self._enter(pid, p, now, t_ms, bid, ask)
        self._maybe_evolve(now)
        self._maybe_report(now)

    def _enter(self, pid, p, now, t_ms, bid, ask, side=None, stop=None, tmax=None, extra=None):
        r = p["regel"]
        side = side or r["richting"]
        px = ask if side == "BUY" else bid
        stop = round(stop if stop is not None else px * r["stop_pct"], 2)
        if stop <= 0:
            return
        sl = px - stop if side == "BUY" else px + stop
        tp = None
        if r.get("doel_x"):
            tp = round(px + stop * r["doel_x"] if side == "BUY" else px - stop * r["doel_x"], 2)
        fwd = 1 if p["status"] == "kandidaat" else 0
        cur = self.db._x("INSERT INTO arena_trades(speler, side, open_utc, open_px, sl, tp, vooruit) VALUES(?,?,?,?,?,?,?)",
                         (pid, side, iso(now), px, round(sl, 2), tp, fwd))
        tid = cur.lastrowid if hasattr(cur, "lastrowid") else self.db.conn.execute(
            "SELECT MAX(id) FROM arena_trades").fetchone()[0]
        self.open[pid] = {"tid": tid, "side": side, "px": px, "sl": sl, "tp": tp, "stop": stop, "t0": t_ms,
                          "tmax": tmax if tmax is not None else t_ms + r["max_min"] * 60_000, "fwd": fwd}
        if extra:
            self.open[pid].update(extra)

    # ------------------------------------------------------------------ families: gebeurtenissen op de tickstroom
    def _step_families(self, now, live, h1, d1=None) -> None:
        t_ms, bid, ask = live._t[-1], live._b[-1], live._a[-1]
        fresh = abs(int(now.timestamp() * 1000) - t_ms) <= 120_000    # geen instap op een oude koers (markt dicht)
        for pid, p in list(self.players.items()):
            if p["familie"] == "vrij":
                continue
            r = p["regel"]
            try:
                if r["soort"] == "omslag":
                    self._step_r(pid, p, now, t_ms, bid, ask, h1, fresh)
                elif r["soort"] == "dag":
                    if fresh and pid not in self.open:
                        self._step_dag(pid, p, now, t_ms, bid, ask, h1, d1)
                elif fresh and pid not in self.open:
                    self._step_time(pid, p, now, t_ms, bid, ask, h1)
            except Exception:
                log.exception("Oefenarena: familiespeler %s overgeslagen", pid)

    def _step_time(self, pid, p, now, t_ms, bid, ask, h1) -> None:
        """S1/G1/W3-varianten: instap bij de eerste verse tick in het venster, uit op wandklok-tijd/stop/doel."""
        r = p["regel"]
        w = _wall(now, r["klok"])
        mins = w.hour * 60 + w.minute
        if w.weekday() not in r["dagen"] or not (r["in_min"] <= mins < r["in_min"] + r["venster_min"]):
            return
        key = w.date().isoformat()
        if self.fam_done.get(pid) == key:
            return
        side = r["richting"]
        px = ask if side == "BUY" else bid
        if r.get("stop_atr"):
            a = _atr_h1(h1)
            if not a:
                return                              # S1-stop heeft ATR(H1) nodig; zonder candles (nog) geen instap
            stop = r["stop_atr"] * a
        else:
            stop = px * r["stop_pct"]
        self.fam_done[pid] = key
        start = w.replace(hour=r["in_min"] // 60, minute=r["in_min"] % 60, second=0, microsecond=0)
        tmax = int(_from_wall(start + timedelta(minutes=r["duur_min"]), r["klok"]).timestamp() * 1000)
        if tmax <= t_ms:
            return
        self._enter(pid, p, now, t_ms, bid, ask, side=side, stop=stop, tmax=tmax)

    def _step_dag(self, pid, p, now, t_ms, bid, ask, h1, d1) -> None:
        """DAG-variant: op het instapmoment (≤ 15 min, eerste verse tick) mee met de D1-trend, max 1× per handelsdag."""
        from strategy import daghandel as D
        r = p["regel"]
        day = D.trading_day(now)
        if day is None:
            return
        ent = D.entry_utc(day, r["instap"])
        if not ent <= now < ent + timedelta(minutes=D.ENTRY_WINDOW_MIN) or now >= D.exit_utc(day):
            return
        key = day.isoformat()
        if self.fam_done.get(pid) == key:
            return
        self.fam_done[pid] = key
        direction = D.trend(d1, now)
        if direction == 0:
            return
        if D.VARIANTEN[r["instap"]][2] and not D.confirm(h1, day, (bid + ask) / 2, direction, now):
            return
        side = "BUY" if direction > 0 else "SELL"
        px = ask if side == "BUY" else bid
        self._enter(pid, p, now, t_ms, bid, ask, side=side, stop=px * r["stop_pct"],
                    tmax=int(D.exit_utc(day).timestamp() * 1000),
                    extra={"meeloop": r.get("meeloop_r", 1.0), "best": px})

    def _regime(self, h1, fast, slow):
        key = (h1[-1].open_utc, len(h1), fast, slow)
        if key not in self._reg_cache:
            if len(self._reg_cache) > 64:
                self._reg_cache.clear()
            rg = regime_series(h1, fast, slow)
            self._reg_cache[key] = (rg[-2], rg[-1])
        return self._reg_cache[key]

    def _step_r(self, pid, p, now, t_ms, bid, ask, h1, fresh) -> None:
        """R-varianten: omslag op afgeronde H1 (eigen EMA-paar); 'mee' = in de nieuwe richting, 'tegen' = spiegel."""
        from strategy.regime_r import BULL, RegimeR
        r = p["regel"]
        if not h1 or len(h1) < r["ema_traag"] + 10:
            return
        prev, last = self._regime(h1, r["ema_snel"], r["ema_traag"])
        o = self.open.get(pid)
        if o is not None:                                         # uit bij de volgende omslag
            if last is not None and last != o.get("regime"):
                self._close(pid, o, t_ms, bid if o["side"] == "BUY" else ask, "omslag")
            return
        if prev is None or last == prev or not fresh:
            return
        slot = h1[-1].open_utc + timedelta(hours=1)
        if now - slot > timedelta(minutes=r.get("venster_min", 5)) or now < slot:
            return
        if self.fam_done.get(pid) == iso(slot) or self.cool.get(pid, 0) > t_ms:
            return
        self.fam_done[pid] = iso(slot)
        if not RegimeR.entry_allowed(slot)[0]:
            return
        up = last == BULL
        side = "BUY" if up == (r["richting"] == "mee") else "SELL"
        px = ask if side == "BUY" else bid
        a = _atr_h1(h1)
        stop = min(r["stop_atr"] * a, r["cap_pct"] * px) if a else r["cap_pct"] * px
        tmax = now + timedelta(hours=r["max_uur"])
        ny = now.astimezone(NY_TZ)                                 # geen weekend: uiterlijk vrijdag 16:30 NY
        fri = (ny + timedelta(days=(4 - ny.weekday()) % 7)).replace(hour=16, minute=30, second=0, microsecond=0)
        tmax = min(tmax, fri.astimezone(timezone.utc))
        self._enter(pid, p, now, t_ms, bid, ask, side=side, stop=stop, tmax=int(tmax.timestamp() * 1000),
                    extra={"regime": last})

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
                    hit = "stop" if bid <= o["sl"] else "doel" if o["tp"] is not None and bid >= o["tp"] else None
                else:
                    hit = "stop" if ask >= o["sl"] else "doel" if o["tp"] is not None and ask <= o["tp"] else None
                if hit == "stop" and o.get("meeloop") and o.get("verplaatst"):
                    hit = "meeloopstop"
                if hit is None and tm >= o["tmax"]:
                    hit = "tijd"
                if hit:
                    self._close(pid, o, tm, px, hit)
                elif o.get("meeloop"):
                    self._trail(o, bid, ask)
        self.cursor = t[-1]

    @staticmethod
    def _trail(o, bid, ask) -> None:
        """DAG-meeloopstop: vanaf +meeloop × stop volgt de stop de beste koers op 1 × stopafstand; alleen strakker."""
        st = o["stop"]
        if o["side"] == "BUY":
            o["best"] = max(o.get("best", o["px"]), bid)
            if o["best"] - o["px"] >= o["meeloop"] * st - 1e-9:
                new = max(o["best"] - st, o["px"])
                if new > o["sl"]:
                    o["sl"], o["verplaatst"] = new, True
        else:
            o["best"] = min(o.get("best", o["px"]), ask)
            if o["px"] - o["best"] >= o["meeloop"] * st - 1e-9:
                new = min(o["best"] + st, o["px"])
                if new < o["sl"]:
                    o["sl"], o["verplaatst"] = new, True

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
        if self.players.get(pid, {}).get("basis"):
            return                                  # basis = vergelijkingsmaat; de echte poot heeft eigen leerlus
        if st == "actief" and n >= 30 and s / n >= 0.10:
            self.db._x("UPDATE arena_spelers SET status='kandidaat' WHERE id=?", (pid,))
            self.players[pid]["status"] = "kandidaat"
            fam = self.players[pid].get("familie", "vrij")
            msg = (f"🏊 Oefenarena: speler {pid}{'' if fam == 'vrij' else ' (familie ' + fam + ')'} is KANDIDAAT ({n} oefentrades, gem {s / n:+.2f} R).\n"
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
        rows = self.db.conn.execute("SELECT id, n, som_r FROM arena_spelers WHERE status='actief' AND "
                                    "COALESCE(familie,'vrij')='vrij'").fetchall()
        ranked = sorted([(s / n, i) for i, n, s in rows if n >= 10], reverse=True)
        losers = [i for m, i in sorted(ranked)[: max(1, len(rows) // 4)] if m < 0]
        for i in losers:
            if i in self.open:
                continue
            self.db._x("UPDATE arena_spelers SET status='verdronken', gestopt_utc=? WHERE id=?", (iso(now), i))
            self.players.pop(i, None)
        self.gen += 1
        top = [i for m, i in ranked[:5] if m > 0]
        while len(self._fam_players("vrij")) < self.size:
            if top and self.rng.random() < 0.7:
                par = self.rng.choice(top)
                self._born(mutate(self.players[par]["regel"], self.rng), par, now)
            else:
                self._born(random_rule(self.rng), None, now)
        try:
            self._evolve_families(now)
        except Exception:
            log.exception("Oefenarena: familie-evolutie mislukt")
        self.last_evolve = iso(now)
        self.db.set("arena_laatste_evolutie", self.last_evolve)
        log.info("Oefenarena generatie %d: %d verdronken, %d kinderen/nieuw", self.gen, len(losers), len(losers))

    def _evolve_families(self, now) -> None:
        """Binnen elke familie: zwakste negatieve variant (≥ fam_min trades) eruit, mutatie van de beste erbij.
        De basis wordt nooit vervangen; kandidaten blijven bevroren (een kind is een nieuwe speler)."""
        for fam in FAMILIES:
            if fam in VASTE_FAMILIES:
                continue
            rows = self.db.conn.execute("SELECT id, n, som_r, basis FROM arena_spelers WHERE familie=? AND "
                                        "status='actief'", (fam,)).fetchall()
            scored = sorted((s / n, i) for i, n, s, b in rows if n >= self.fam_min and not b)
            out = [i for m, i in scored[: max(1, len(rows) // 4)] if m < 0 and i not in self.open]
            for i in out:
                self.db._x("UPDATE arena_spelers SET status='verdronken', gestopt_utc=? WHERE id=?", (iso(now), i))
                self.players.pop(i, None)
            best = self.db.conn.execute(
                "SELECT id FROM arena_spelers WHERE familie=? AND status IN ('actief','kandidaat') AND n >= ? "
                "AND som_r > 0 ORDER BY som_r * 1.0 / n DESC LIMIT 1", (fam, self.fam_min)).fetchone()
            par = best[0] if best and best[0] in self.players else None
            for _ in range(self.fam_size - len(self._fam_players(fam))):
                src = self.players[par]["regel"] if par else self.seeds[fam]
                self._born(mutate_family(src, self.rng), par, now, fam)
            if out:
                log.info("Oefenarena familie %s: %d variant(en) afgevallen, kinderen van %s", fam, len(out), par or "basis")
        self._seed_families(now)

    def families(self) -> dict:
        """Per tactiek: basis vs beste variant (alleen gemeten oefentrades; vooruit-trades apart)."""
        out = {}
        for fam in FAMILIES:
            rows = self.db.conn.execute(
                "SELECT id, n, som_r, n_vooruit, som_vooruit, status, basis, regel FROM arena_spelers WHERE familie=? "
                "AND status IN ('actief','kandidaat','geslaagd')", (fam,)).fetchall()
            def item(i, n, s, nf, sf, st, b, rg):
                return {"id": i, "n": n, "gem_r": round(s / n, 3) if n else None, "n_vooruit": nf,
                        "gem_vooruit": round(sf / nf, 3) if nf else None, "status": st, "regel": describe(json.loads(rg))}
            base = next((item(*x) for x in rows if x[6]), None)
            cand = [x for x in rows if not x[6] and x[1] >= 3]
            best = item(*max(cand, key=lambda x: x[2] / x[1])) if cand else None
            if best and base and base["gem_r"] is not None:
                best["vs_basis"] = round(best["gem_r"] - base["gem_r"], 3)
            out[fam] = {"spelers": sum(1 for x in rows if x[5] == "actief"), "kandidaten": sum(1 for x in rows if x[5] == "kandidaat"),
                        "trades": sum(x[1] + x[3] for x in rows), "basis": base, "beste": best}
        return out

    def _maybe_report(self, now):
        st = self.status(now)
        self.db.set("arena_status", st)
        key = now.date().isoformat()
        if now.hour == 21 and self.last_report != key:          # 21 UTC = 22 NL: dagrapport
            self.last_report = key
            self.db.set("arena_laatste_rapport", key)
            best = "\n".join(f"• {b['id']}: {b['n']} trades, gem {b['gem_r']:+.2f} R — {b['regel']}" for b in st["top"][:3])
            fams = "\n".join(_fam_line(k, v) for k, v in (st.get("families") or {}).items())
            self._send(f"🏊 Oefenarena dag: {st['trades_vandaag']} oefentrades, gem {st['gem_vandaag']:+.3f} R, "
                       f"generatie {st['generatie']}, {st['kandidaten']} kandidaat/kandidaten.\nBeste spelers:\n{best}"
                       + (f"\nTactiek-families (beste variant vs basis):\n{fams}" if fams else ""))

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
        try:
            fams = self.families()
        except Exception:
            log.exception("Oefenarena: familiestatus mislukt")
            fams = {}
        return {"generatie": self.gen, "spelers": len(self.players), "open": len(self.open), "trades_vandaag": n,
                "gem_vandaag": round(s / n, 3) if n else 0.0, "trades_totaal": tot, "kandidaten": kand,
                "geslaagd": ges, "top": top, "laatste": last, "families": fams, "bijgewerkt_utc": iso(now)}

    def _send(self, text):
        try:
            self.tg.send(text)
        except Exception:
            log.warning("Oefenarena: Telegram-bericht mislukt", exc_info=True)


def _fam_line(fam: str, v: dict) -> str:
    b, x = v.get("basis") or {}, v.get("beste")
    bl = f"basis {b.get('n', 0)} tr" + (f" {b['gem_r']:+.2f} R" if b.get("gem_r") is not None else "")
    if not x:
        return f"• {fam}: {bl}; nog geen variant met ≥ 3 trades"
    return (f"• {fam}: {bl}; beste #{x['id']} {x['n']} tr {x['gem_r']:+.2f} R"
            + (f" ({x['vs_basis']:+.2f} vs basis)" if x.get("vs_basis") is not None else "") + f" — {x['regel']}")


def _p(s):
    from core.timeutil import parse_iso
    return parse_iso(s)
