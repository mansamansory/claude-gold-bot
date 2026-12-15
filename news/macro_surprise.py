"""NIEUWS-VERRASSINGEN BIJHOUDEN (besluit eigenaar 15-12-2026) — alleen meten, nooit orders.

Per Amerikaans High-impact-event uit de kalender: verwachting en vorige waarde (ForexFactory-feed), en na de
publicatie de goudreactie (koers 1 min vóór, +5, +15, +60 min, uit MT5-M1). Voor de drie grootste goudbewegers
haalt de bot ook de ECHTE uitkomst op bij het Amerikaanse statistiekbureau BLS (gratis, geen sleutel, publieke API v1,
max 25 verzoeken per dag): banenrapport (Non-Farm Employment Change), inflatie (CPI m/m en Core CPI m/m) en
werkloosheid. Verrassing = uitkomst − verwachting. Toets vooraf vastgelegd: research/prereg_macro_verrassing.md.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.request
from datetime import timedelta

from core.timeutil import iso, parse_iso

log = logging.getLogger("cgb.macro")

BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/{}"
SCHEMA = """CREATE TABLE IF NOT EXISTS macro_events (key TEXT PRIMARY KEY, ts_utc TEXT, country TEXT, title TEXT,
 impact TEXT, forecast TEXT, previous TEXT, actual REAL, verwachting REAL, verrassing REAL, bron TEXT,
 p_voor REAL, r5 REAL, r15 REAL, r60 REAL, pogingen INTEGER DEFAULT 0, status TEXT)"""
# titel (ForexFactory) → (BLS-reeks, soort berekening)
SERIES = {
    "non-farm employment change": ("CES0000000001", "verschil"),     # duizenden banen
    "cpi m/m": ("CUSR0000SA0", "pct"),
    "core cpi m/m": ("CUSR0000SA0L1E", "pct"),
    "unemployment rate": ("LNS14000000", "niveau"),
}
# richting voor goud: positieve verrassing in deze cijfers = sterkere dollar/hogere rente = verwacht goud omlaag
USD_POSITIEF = {"non-farm employment change": 1, "cpi m/m": 1, "core cpi m/m": 1, "unemployment rate": -1}


def parse_number(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else None


def bls_value(raw: dict, kind: str, ref_year: int, ref_month: int) -> float | None:
    """Waarde voor de referentiemaand uit een BLS-antwoord, of None als die maand er (nog) niet in staat."""
    try:
        data = raw["Results"]["series"][0]["data"]
    except (KeyError, IndexError, TypeError):
        return None
    pts = {(int(d["year"]), int(d["period"][1:])): float(d["value"]) for d in data
           if str(d.get("period", "")).startswith("M") and d.get("period") != "M13"}
    cur = pts.get((ref_year, ref_month))
    if cur is None:
        return None
    if kind == "niveau":
        return cur
    py, pm = (ref_year, ref_month - 1) if ref_month > 1 else (ref_year - 1, 12)
    prev = pts.get((py, pm))
    if prev is None:
        return None
    return round(cur - prev, 0) if kind == "verschil" else round((cur / prev - 1) * 100, 1)


class MacroLogger:
    def __init__(self, db, cfg: dict | None = None, fetch=None):
        self.db, self.cfg = db, cfg or {}
        self.fetch = fetch or self._http
        self.max_pogingen = int(self.cfg.get("max_pogingen_uitkomst", 12))
        self._last_minute = None
        db.conn.execute(SCHEMA)
        db.conn.commit()

    @staticmethod
    def _http(url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": "ClaudeGoldBot/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    # ------------------------------------------------------------------ vastleggen
    def record(self, events) -> int:
        n = 0
        for e in events:
            if e.country != "USD" or e.impact != "High":
                continue
            key = f"{iso(e.time_utc)}|{e.title}"
            cur = self.db.conn.execute("SELECT key FROM macro_events WHERE key=?", (key,)).fetchone()
            if cur:   # verwachting kan nog wijzigen tot de publicatie
                self.db._x("UPDATE macro_events SET forecast=?, previous=?, verwachting=? WHERE key=? AND actual IS NULL",
                           (e.forecast, e.previous, parse_number(e.forecast), key))
                continue
            self.db._x("INSERT INTO macro_events(key, ts_utc, country, title, impact, forecast, previous, verwachting, "
                       "status) VALUES(?,?,?,?,?,?,?,?,?)", (key, iso(e.time_utc), e.country, e.title, e.impact,
                                                             e.forecast, e.previous, parse_number(e.forecast), "wacht"))
            n += 1
        return n

    # ------------------------------------------------------------------ elke minuut
    def step(self, now, broker, events) -> None:
        mk = now.replace(second=0, microsecond=0)
        if mk == self._last_minute:
            return
        self._last_minute = mk
        try:
            self.record(events or [])
        except Exception:
            log.exception("Macro: kalender vastleggen mislukt")
        rows = self.db.conn.execute("SELECT key, ts_utc, title, verwachting, actual, p_voor, pogingen FROM macro_events "
                                    "WHERE status != 'klaar' AND ts_utc <= ?", (iso(now),)).fetchall()
        for key, ts, title, exp, actual, p_voor, tries in rows:
            t = parse_iso(ts)
            if actual is None and title.lower() in SERIES and now >= t + timedelta(minutes=3) \
                    and (tries or 0) < self.max_pogingen and (tries == 0 or mk.minute % 10 == 0):
                self._actual(key, t, title, exp, tries or 0)
            if p_voor is None and now >= t + timedelta(minutes=61):
                self._reaction(key, t, broker, now)
            self._finish(key, t, now)

    def _actual(self, key, t, title, exp, tries) -> None:
        series, kind = SERIES[title.lower()]
        ref_y, ref_m = (t.year, t.month - 1) if t.month > 1 else (t.year - 1, 12)
        self.db._x("UPDATE macro_events SET pogingen=? WHERE key=?", (tries + 1, key))
        try:
            val = bls_value(self.fetch(BLS_URL.format(series)), kind, ref_y, ref_m)
        except Exception as e:
            log.info("Macro: BLS niet bereikbaar (%s)", type(e).__name__)
            return
        if val is None:
            return
        sur = None if exp is None else round(val - exp, 3)
        self.db._x("UPDATE macro_events SET actual=?, verrassing=?, bron=? WHERE key=?", (val, sur, f"BLS {series}", key))
        log.info("Macro: %s uitkomst %s (verwachting %s, verrassing %s)", title, val, exp, sur)

    def _reaction(self, key, t, broker, now) -> None:
        try:
            bars = broker.candles_range("M1", t - timedelta(minutes=5), t + timedelta(minutes=62))
        except Exception as e:   # klok nog niet geverifieerd of geen verbinding: later opnieuw
            log.info("Macro: koersen nog niet op te halen (%s)", type(e).__name__)
            return
        before = [b for b in bars if b.open_utc < t]
        if not before:
            if now > t + timedelta(hours=24):
                self.db._x("UPDATE macro_events SET status='geen koersen' WHERE key=?", (key,))
            return
        p0 = before[-1].close

        def at(mins):
            xs = [b for b in bars if b.open_utc < t + timedelta(minutes=mins)]
            return round((xs[-1].close / p0 - 1) * 100, 4) if xs and xs[-1].open_utc >= t else None
        self.db._x("UPDATE macro_events SET p_voor=?, r5=?, r15=?, r60=? WHERE key=?", (p0, at(5), at(15), at(60), key))

    def _finish(self, key, t, now) -> None:
        row = self.db.conn.execute("SELECT title, actual, p_voor, pogingen, status FROM macro_events WHERE key=?",
                                   (key,)).fetchone()
        title, actual, p_voor, tries, status = row
        if status in ("klaar", "geen koersen"):
            return
        needs_actual = title.lower() in SERIES
        done_actual = actual is not None or not needs_actual or (tries or 0) >= self.max_pogingen
        if p_voor is not None and done_actual:
            self.db._x("UPDATE macro_events SET status='klaar' WHERE key=?", (key,))


def macro_lines(conn) -> list[str]:
    """Regel voor /bewijs: wat is er al gemeten (beschrijvend; de toets is vooraf vastgelegd)."""
    try:
        n, n_act = conn.execute("SELECT COUNT(*), COUNT(actual) FROM macro_events WHERE p_voor IS NOT NULL").fetchone()
        rows = conn.execute("SELECT title, verrassing, r5, r60 FROM macro_events WHERE verrassing IS NOT NULL "
                            "AND r60 IS NOT NULL").fetchall()
    except Exception:
        return []
    if not n:
        return ["", "Nieuws-verrassingen: nog geen gemeten publicaties (wordt vanzelf bijgehouden)."]
    L = ["", f"Nieuws-verrassingen: {n} publicaties met goudreactie, {n_act} met echte uitkomst (BLS)."]
    if rows:
        L.append(f"  Met verrassing: {len(rows)} (toets vooraf vastgelegd; oordeel pas bij ≥ 40, "
                 f"research/prereg_macro_verrassing.md)")
    return L
