"""WT — WEEKTREND_V1, papieren meetpoot (akkoord eigenaar 23-12-2026 12:15). PLAATST NOOIT ORDERS.

Status: ONBEWEZEN. Ronde 40: 0 van 12 varianten geslaagd; UITBRAAK + TREND + KOOP is ná de uitslag gekozen, dus alleen
deze nieuwe metingen tellen als bewijs. Regels exact als research/ronde40_weektrend.py (niet tunen):
- Servertijd, alleen gesloten candles. Trend OP: dagslot > EMA50, EMA20 > EMA50 (D1) en weekslot > EMA20 (W1).
- Koop: H4-slot boven de hoogste koers van de week ervoor. Max 1 per dag, 4 per week, 4 open; geen instap op vrijdag.
- Stop 1 × ATR14(D1) = 1R, doel 5R. Na +1,5R loopt de stop 1,5R onder de top mee (per H4-candle).
- Dicht op een nieuwe dag als EMA20 < EMA50 (D1) of na 20 handelsdagen.
Meting: instap op de echte ask, daarna M1-candles (bid) in volgorde; stop gaat vóór doel. Zo haalt hij ook uitval in.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from core.timeutil import fmt_nl, iso
from strategy.s1_observer import db_row, stats

log = logging.getLogger("cgb.wt")

DOEL_R, SLEEP_VANAF_R, SLEEP_R, MAX_DAGEN = 5.0, 1.5, 1.5, 20
MAX_OPEN, MAX_WEEK, MIN_D1, VENSTER_MIN, MAX_M1 = 4, 4, 300, 15, 20_000
COMMISSIE, SWAP = 0.07, 0.766 / 3650            # USD/oz per trade; deel van de koers per nacht (woensdag 3×)

SCHEMA = """CREATE TABLE IF NOT EXISTS wt_obs (sig TEXT PRIMARY KEY, entry_utc TEXT, entry_srv TEXT, ask REAL, r REAL,
 top REAL, stop REAL, laatste TEXT, exit_utc TEXT, exit REAL, reden TEXT, result_r REAL)"""


def _week(d):
    return d - timedelta(days=d.weekday())


def _h4(t: datetime) -> datetime:
    return t.replace(hour=t.hour // 4 * 4, minute=0, second=0, microsecond=0)


def _ema(x, n):
    a, out = 2 / (n + 1), [x[0]]
    for v in x[1:]:
        out.append(out[-1] + a * (v - out[-1]))
    return out


def dagbeeld(d1) -> tuple[list, list]:
    """d1 = [(datum, o, h, l, c)] oplopend → (datums, teken EMA20−EMA50 na het slot van die dag)."""
    c = [x[4] for x in d1]
    return [x[0] for x in d1], [1 if a > b else -1 for a, b in zip(_ema(c, 20), _ema(c, 50))]


def situatie(d1, vandaag, sig_dag) -> dict | None:
    """Trend, ATR en top van de week vóór de signaalcandle; alleen dagen vóór `vandaag`."""
    d = [x for x in d1 if x[0] < vandaag]
    if len(d) < MIN_D1:
        return None
    c = [x[4] for x in d]
    e20, e50 = _ema(c, 20)[-1], _ema(c, 50)[-1]
    weken: dict = {}
    for x in d:
        w = weken.setdefault(_week(x[0]), [x[2], x[4]])
        w[0], w[1] = max(w[0], x[2]), x[4]
    af = [k for k in weken if k < _week(vandaag)]
    ew = _ema([weken[k][1] for k in af], 20)[-1]
    voor = [k for k in weken if k < _week(sig_dag)]
    atr = sum(max(g[2] - g[3], abs(g[2] - p[4]), abs(g[3] - p[4])) for p, g in zip(d[-15:], d[-14:])) / 14
    ws = weken[af[-1]][1]
    return {"trend": 1 if c[-1] > e50 and e20 > e50 and ws > ew else -1 if c[-1] < e50 and e20 < e50 and ws < ew else 0,
            "atr": atr, "week_top": weken[voor[-1]][0]}


def volg(pos: dict, bars, datums, teken) -> tuple | None:
    """Werk pos (ask, r, top, stop, dag, laatste) bij met bars [(servertijd, o, h, l, c)]. Geeft (tijd, koers, reden) bij uitstap."""
    doel = pos["ask"] + DOEL_R * pos["r"]
    for t, o, h, l, _c in bars:
        if t <= pos["laatste"]:
            continue
        vorige, pos["laatste"] = pos["laatste"], t
        if _h4(t) != _h4(vorige) and pos["top"] - pos["ask"] >= SLEEP_VANAF_R * pos["r"]:
            pos["stop"] = max(pos["stop"], pos["top"] - SLEEP_R * pos["r"])
        if t.date() != vorige.date():
            eerder = [k for k, d in enumerate(datums) if d < t.date()]
            if sum(pos["dag"] < d <= t.date() for d in set(datums) | {t.date()}) >= MAX_DAGEN:
                return t, o, "20 handelsdagen"
            if eerder and teken[eerder[-1]] < 0:
                return t, o, "dagtrend omgeslagen"
        if o <= pos["stop"]:
            return t, o, "STOP (gat)"
        if l <= pos["stop"]:
            return t, pos["stop"], "STOP" if pos["stop"] < pos["ask"] else "MEELOPENDE STOP"
        if h >= doel:
            return t, doel, "DOEL 5R"
        pos["top"] = max(pos["top"], h)
    return None


def nachten(a, b) -> int:
    n = 0
    while a < b:
        n += 3 if a.weekday() == 2 else 1 if a.weekday() < 5 else 0
        a += timedelta(days=1)
    return n


class WeekTrendObserver:
    def __init__(self, db, tg, symbol: str = "XAUUSD"):
        self.db, self.tg, self.symbol = db, tg, symbol
        self._minuut = None
        db.conn.execute(SCHEMA)
        db.conn.commit()

    def results(self) -> list[float]:
        return [r[0] for r in self.db.conn.execute(
            "SELECT result_r FROM wt_obs WHERE result_r IS NOT NULL ORDER BY entry_utc")]

    def _open(self) -> list:
        return self.db.conn.execute("SELECT sig, entry_srv, ask, r, top, stop, laatste FROM wt_obs "
                                    "WHERE exit_utc IS NULL ORDER BY entry_utc").fetchall()

    def step(self, now, broker, market_open: bool) -> None:
        if not market_open or not broker.clock_verified or broker.server_offset is None:
            return
        off = timedelta(seconds=broker.server_offset)
        srv = (now + off).replace(tzinfo=None)
        minuut = srv.replace(second=0, microsecond=0)
        if minuut == self._minuut:
            return
        self._minuut = minuut

        def rows(tf, n):
            return [((c.open_utc + off).replace(tzinfo=None), c.open, c.high, c.low, c.close) for c in broker.candles(tf, n)]

        blok = _h4(srv)
        sinds = (srv - blok).total_seconds() / 60 - (60 if blok.hour == 0 else 0)      # goud opent om 01:00 server
        kans = 0 <= sinds < VENSTER_MIN and srv.weekday() < 4
        pos = self._open()
        if not pos and not kans:
            return
        d1 = [(t.date(), o, h, l, c) for t, o, h, l, c in rows("D1", 700) if t.weekday() < 5]
        if not d1:
            return
        if pos:
            self._volg_alle(pos, rows, d1, srv, off)
        if kans:
            self._instap(rows, d1, srv, now, broker)

    def _volg_alle(self, pos, rows, d1, srv, off) -> None:
        oudste = min(datetime.fromisoformat(p[6]) for p in pos)
        m1 = [b for b in rows("M1", min(MAX_M1, int((srv - oudste).total_seconds() / 60) + 5))
              if b[0] + timedelta(minutes=1) <= srv]
        if not m1:
            return
        datums, teken = dagbeeld(d1)
        for sig, entry_srv, ask, r, top, stop, laatste in pos:
            p = {"ask": ask, "r": r, "top": top, "stop": stop, "laatste": datetime.fromisoformat(laatste),
                 "dag": datetime.fromisoformat(entry_srv).date()}
            if m1[0][0] - p["laatste"] > timedelta(days=4):          # te lang uit: niet meer eerlijk te meten
                self.db._x("UPDATE wt_obs SET exit_utc=?, reden=? WHERE sig=?", (srv.isoformat(), "ONVOLLEDIG", sig))
                self.tg.send(f"CLAUDE GOLD BOT\n\n🔭 WEEKTREND-METING {sig}: geen volledige data → telt niet mee.")
                continue
            uit = volg(p, m1, datums, teken)
            if not uit:
                self.db._x("UPDATE wt_obs SET top=?, stop=?, laatste=? WHERE sig=?",
                           (p["top"], p["stop"], p["laatste"].isoformat(), sig))
                continue
            t, px, reden = uit
            res = (px - ask - COMMISSIE - SWAP * ask * nachten(p["dag"], t.date())) / r
            utc = (t - off).isoformat() + "+00:00"
            self.db._x("UPDATE wt_obs SET top=?, stop=?, laatste=?, exit_utc=?, exit=?, reden=?, result_r=? WHERE sig=?",
                       (p["top"], p["stop"], t.isoformat(), utc, px, reden, res, sig))
            self.db.event("INFO", "WT_OBS_UIT", f"{sig} {reden} {res:+.2f}R")
            self.tg.send("CLAUDE GOLD BOT\n\n🔭 WEEKTREND-METING gesloten (GEEN order)\n"
                         f"In {ask:.2f} → uit {px:.2f} ({reden}) = {res:+.2f}R\n" + self.summary_line())

    def _instap(self, rows, d1, srv, now, broker) -> None:
        h4 = [b for b in rows("H4", 10) if b[0] + timedelta(hours=4) <= srv]
        if not h4 or srv - h4[-1][0] > timedelta(days=5):
            return
        sig = h4[-1][0].isoformat()
        if self.db.get("wt_laatste_h4") == sig:
            return
        x = situatie(d1, srv.date(), h4[-1][0].date())
        if x is None:
            return
        self.db.set("wt_laatste_h4", sig)
        self.db.set("wt_trend", x["trend"])
        if x["trend"] != 1 or h4[-1][4] <= x["week_top"]:
            return
        week = _week(srv.date()).isoformat()
        n_week, n_dag = (db_row(self.db, "SELECT COUNT(*) FROM wt_obs WHERE entry_srv>=?", (d,))[0]
                         for d in (week, srv.date().isoformat()))
        if n_dag or n_week >= MAX_WEEK or len(self._open()) >= MAX_OPEN:
            return
        tick = broker.tick()
        if not tick:
            return
        r = x["atr"]
        self.db._x("INSERT INTO wt_obs(sig,entry_utc,entry_srv,ask,r,top,stop,laatste) VALUES(?,?,?,?,?,?,?,?)",
                   (sig, iso(now), srv.isoformat(), tick.ask, r, tick.ask, tick.ask - r,
                    srv.replace(second=0, microsecond=0).isoformat()))
        self.db.event("INFO", "WT_OBS_IN", f"{sig} ask {tick.ask} stop {tick.ask - r:.2f}")
        self.tg.send("CLAUDE GOLD BOT\n\n🔭 WEEKTREND-METING (GEEN order)\n"
                     f"Zou nu KOPEN {self.symbol} — {fmt_nl(now)}\n"
                     f"Ask {tick.ask:.2f} | stop {tick.ask - r:.2f} | doel {tick.ask + DOEL_R * r:.2f} (5R)\n"
                     f"H4-slot {h4[-1][4]:.2f} boven de top van vorige week {x['week_top']:.2f}. Looptijd: dagen tot weken.")

    def summary_line(self) -> str:
        s, n = stats(self.results()), len(self._open())
        if not s["n"]:
            return f"Weektrend (WT): nog geen afgeronde metingen, {n} open."
        pf = f"{s['PF']:.2f}" if s["PF"] is not None else "–"
        return (f"Weektrend (WT): {s['n']} klaar, {n} open | gem {s['gem_R']:+.2f}R | totaal {s['totaal_R']:+.1f}R | "
                f"PF {pf} | winst {s['winrate']:.0f}%")

    def report(self) -> str:
        t = {1: "OP", -1: "NEER → koopt niet", 0: "geen duidelijke trend → koopt niet"}.get(self.db.get("wt_trend"), "nog niet gemeten")
        L = ["CLAUDE GOLD BOT", "", "🔭 WEEKTREND (WT) — papieren meting, GEEN orders, ONBEWEZEN",
             "Koopt mee met dag- en weektrend bij uitbraak boven vorige week; doel 5R, meelopende stop.",
             f"Trend: {t}", self.summary_line()]
        L += [f"• in {p[2]:.2f} · stop {p[5]:.2f} · doel {p[2] + DOEL_R * p[3]:.2f}" for p in self._open()]
        return "\n".join(L + ["Backtest 2003-2026: ±37 trades per jaar, PF 1,26 t/m 2020 en 2,14 vanaf 2021 (niet geslaagd)."])
