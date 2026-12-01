"""S1-OBSERVATIE — Aziatisch-blok-kandidaat, vooruit gemeten. PLAATST NOOIT ORDERS.

Goedgekeurd door de eigenaar op 28-11-2026 01:39 NL ("ja") als SIGNAL_ONLY-observatie.
Regels = exact de onderzoeksregel M130 uit research/s1_entry.py, vooraf vastgelegd (niet tunen!):
  - handelsdagen ma-vr in servertijd; instapvenster 01:30-01:44 server (≈ 00:30 NL);
  - 'koop' tegen de actuele ASK; stop = ask − 1,5 × ATR(14) op afgeronde H1-candles (gecontroleerd op de BID);
  - uit om 03:59 server tegen de BID, of eerder bij de stop;
  - resultaat in R = (uit_bid − in_ask − 0,07 commissie) / (1,5 × ATR). Spread zit er dus echt in.
Gemist instapvenster (bot uit/markt dicht) = dag telt niet mee. Gemiste uitstap wordt achteraf
gereconstrueerd uit M1-candles (bied-prijzen), zodat een herstart het resultaat niet vertekent.
"""
from __future__ import annotations

import logging
import math
from datetime import timedelta

from core.timeutil import fmt_nl, iso, parse_iso
from strategy import ai_observer

log = logging.getLogger("cgb.s1")

ENTRY_FROM, ENTRY_UNTIL, EXIT_AT = 90, 105, 239   # minuten na middernacht servertijd
ATR_N, ATR_MULT, COMMISSION = 14, 1.5, 0.07

SCHEMA = """CREATE TABLE IF NOT EXISTS s1_obs (day TEXT PRIMARY KEY, entry_utc TEXT, ask REAL, bid REAL,
 atr REAL, r_usd REAL, sl REAL, exit_utc TEXT, exit_bid REAL, reason TEXT, result_r REAL)"""


def atr(candles, n=ATR_N) -> float | None:
    if len(candles) < n + 1:
        return None
    trs = []
    for prev, c in zip(candles[-n - 1:-1], candles[-n:]):
        trs.append(max(c.high - c.low, abs(c.high - prev.close), abs(c.low - prev.close)))
    return sum(trs) / n


def stats(rs: list[float]) -> dict:
    n = len(rs)
    if not n:
        return {"n": 0}
    m = sum(rs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in rs) / (n - 1)) if n > 1 else 0.0
    gw, gl = sum(x for x in rs if x > 0), -sum(x for x in rs if x <= 0)
    return {"n": n, "gem_R": m, "totaal_R": sum(rs), "t": m / (sd / math.sqrt(n)) if sd else 0.0,
            "PF": gw / gl if gl else None, "winrate": 100 * sum(x > 0 for x in rs) / n}


def regime(daily) -> str:
    """Marktregime bij instap (hypothese R1, vastgelegd 01-12-2026; alleen vastleggen, NIET filteren):
    trend = slot vs SMA(200) op afgesloten dagcandles; volatiliteit = ATR(14)/slot vs mediaan daarvan over
    de beschikbare dagen (max ±280). Geeft bv. 'trend_neer_vol_hoog' of 'onbekend'."""
    if len(daily) < 215:
        return "onbekend"
    cl = [c.close for c in daily]
    sma200 = sum(cl[-200:]) / 200
    trs = [max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close)) for p, c in zip(daily[:-1], daily[1:])]
    ap = [sum(trs[i - 14:i]) / 14 / daily[i].close for i in range(14, len(trs) + 1)]
    cur, med = ap[-1], sorted(ap)[len(ap) // 2]
    return f"trend_{'op' if cl[-1] > sma200 else 'neer'}_vol_{'hoog' if cur > med else 'laag'}"


class S1Observer:
    def __init__(self, db, tg, symbol: str = "XAUUSD"):
        self.db, self.tg, self.symbol = db, tg, symbol
        db.conn.execute(SCHEMA)
        for col in ("regime TEXT", "ai_p REAL", "ai_meedoen INTEGER"):
            try:
                db.conn.execute(f"ALTER TABLE s1_obs ADD COLUMN {col}")
            except Exception:
                pass  # kolom bestaat al
        db.conn.commit()

    # ------------------------------------------------------------------ opslag
    def _open(self):
        return db_row(self.db, "SELECT day, entry_utc, ask, bid, atr, r_usd, sl FROM s1_obs WHERE exit_utc IS NULL")

    def results(self) -> list[float]:
        return [r[0] for r in self.db.conn.execute(
            "SELECT result_r FROM s1_obs WHERE result_r IS NOT NULL ORDER BY day")]

    # ------------------------------------------------------------------ hoofdstap
    def step(self, now, broker, market_open: bool) -> None:
        """Aanroepen in elke engine-cyclus. Alleen met geverifieerde serverklok."""
        if not broker.clock_verified or broker.server_offset is None:
            return
        srv = now + timedelta(seconds=broker.server_offset)
        mins = srv.hour * 60 + srv.minute
        day = srv.date().isoformat()
        open_obs = self._open()
        if open_obs:
            self._monitor(open_obs, now, srv, mins, broker)
            return
        if srv.weekday() >= 5 or not (ENTRY_FROM <= mins < ENTRY_UNTIL) or not market_open:
            return
        if db_row(self.db, "SELECT 1 FROM s1_obs WHERE day=?", (day,)):
            return
        tick = broker.tick()
        h1 = [c for c in broker.candles("H1", ATR_N + 5) if c.open_utc + timedelta(hours=1) <= now]
        a = atr(h1)
        if not tick or a is None or a <= 0:
            return
        r_usd = ATR_MULT * a
        sl = round(tick.ask - r_usd, 2)
        try:
            d1 = [c for c in broker.candles("D1", 300) if c.open_utc + timedelta(days=1) <= now]
            reg = regime(d1)
        except Exception:
            d1, reg = [], "onbekend"
        ai = None
        try:  # fase 6 OBSERVATIEMODUS: alleen vastleggen, beslist niets; fouten nooit fataal
            h4 = [c for c in broker.candles("H4", 60) if c.open_utc + timedelta(hours=4) <= now]
            ai = ai_observer.advise(d1, h4, now)
        except Exception as e:
            self.db.event("WARNING", "AI_OBS_FOUT", str(e)[:200])
        self.db._x("INSERT INTO s1_obs(day,entry_utc,ask,bid,atr,r_usd,sl,regime,ai_p,ai_meedoen) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (day, iso(now), tick.ask, tick.bid, a, r_usd, sl, reg,
                    ai[0] if ai else None, (1 if ai[1] else 0) if ai else None))
        ai_line = (f"AI-filter (observatie, beslist niets): zou {'MEEDOEN' if ai[1] else 'OVERSLAAN'} "
                   f"(kans {ai[0]:.2f})\n") if ai else "AI-filter (observatie): geen advies (te weinig data)\n"
        self.db.event("INFO", "S1_OBS_IN", f"{day} ask {tick.ask} sl {sl}")
        self.tg.send(
            "CLAUDE GOLD BOT\n\n🔭 S1-OBSERVATIE (GEEN order)\n"
            f"Zou nu KOPEN {self.symbol} — {fmt_nl(now)}\n"
            f"Ask {tick.ask:.2f} | spread {tick.ask - tick.bid:.2f}\n"
            f"Stop {sl:.2f} (1,5×ATR H1 = {r_usd:.2f})\n"
            f"Marktregime: {reg.replace('_', ' ')}\n"
            + ai_line +
            "Meting sluit om 03:59 servertijd (≈ 03:00 NL).")

    def _monitor(self, row, now, srv, mins, broker) -> None:
        day, entry_utc, ask, bid0, a, r_usd, sl = row
        entered = parse_iso(entry_utc)
        if srv.date().isoformat() != day or mins > EXIT_AT + 15:
            self._reconstruct(row, broker, now)   # uitstap gemist (bot uit/geen data)
            return
        tick = broker.tick()
        if tick and tick.bid <= sl:
            self._close(row, now, sl, "STOP")
        elif mins >= EXIT_AT and tick and now > entered:
            self._close(row, now, tick.bid, "TIJD")

    def _reconstruct(self, row, broker, now) -> None:
        day, entry_utc, ask, bid0, a, r_usd, sl = row
        entered = parse_iso(entry_utc)
        off = broker.server_offset or 0
        exit_utc = parse_iso(day + "T00:00:00+00:00") + timedelta(minutes=EXIT_AT, seconds=-off)
        m1 = [c for c in broker.candles("M1", 1440) if entered <= c.open_utc < exit_utc + timedelta(minutes=1)]
        if not m1 or m1[-1].open_utc < exit_utc - timedelta(minutes=5):
            self.db._x("UPDATE s1_obs SET exit_utc=?, reason=? WHERE day=?", (iso(now), "ONVOLLEDIG", day))
            self.tg.send(f"CLAUDE GOLD BOT\n\n🔭 S1-OBSERVATIE {day}: geen volledige data → telt niet mee.")
            return
        hit = next((c for c in m1 if c.low <= sl), None)
        if hit:
            self._close(row, hit.open_utc, sl, "STOP (achteraf)")
        else:
            self._close(row, m1[-1].open_utc, m1[-1].close, "TIJD (achteraf)")

    def _close(self, row, when, exit_bid: float, reason: str) -> None:
        day, entry_utc, ask, bid0, a, r_usd, sl = row
        res = (exit_bid - ask - COMMISSION) / r_usd
        self.db._x("UPDATE s1_obs SET exit_utc=?, exit_bid=?, reason=?, result_r=? WHERE day=?",
                   (iso(when), exit_bid, reason, res, day))
        self.db.event("INFO", "S1_OBS_UIT", f"{day} {reason} {res:+.3f}R")
        self.tg.send("CLAUDE GOLD BOT\n\n🔭 S1-OBSERVATIE resultaat " + day + "\n"
                     f"Uit {exit_bid:.2f} ({reason}) → {res:+.2f} R ({exit_bid - ask - COMMISSION:+.2f} USD/oz)\n"
                     + self.summary_line())

    def summary_line(self) -> str:
        s = stats(self.results())
        if not s["n"]:
            return "S1 totaal: nog geen afgeronde metingen."
        pf = f"{s['PF']:.2f}" if s["PF"] is not None else "–"
        return (f"S1 totaal: {s['n']} dagen | gem {s['gem_R']:+.3f} R | totaal {s['totaal_R']:+.1f} R | "
                f"t {s['t']:.2f} | PF {pf} | winst {s['winrate']:.0f}%")

    def ai_line(self) -> str:
        rows = self.db.conn.execute(
            "SELECT ai_meedoen, result_r FROM s1_obs WHERE result_r IS NOT NULL AND ai_meedoen IS NOT NULL").fetchall()
        if not rows:
            return "AI-filter (observatie): nog geen metingen met advies."
        part = []
        for flag, name in ((1, "meedoen"), (0, "overslaan")):
            r = [x for f, x in rows if f == flag]
            part.append(f"{name} {len(r)}× gem {sum(r) / len(r):+.3f} R" if r else f"{name} 0×")
        return "AI-filter (observatie): " + " | ".join(part)

    def report(self) -> str:
        return ("CLAUDE GOLD BOT\n\n🔭 S1-OBSERVATIE (Aziatisch blok, geen orders)\n"
                "Onderzoek verwacht ≈ +0,06 R per dag; pas na ±3 maanden betekenisvol.\n" + self.summary_line()
                + "\n" + self.ai_line())


def db_row(db, sql, args=()):
    return db.conn.execute(sql, args).fetchone()
