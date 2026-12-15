"""SIGNAALKANALEN METEN (verzoek eigenaar 15-12-2026: 't.me/FEROFX_FREEGROUP gebruiken als bron voor signalen').

Leest het OPENBARE webvoorbeeld van een Telegram-kanaal (https://t.me/s/<kanaal>, geen account, geen bot-lidmaatschap),
legt elk bericht vast en haalt er concrete signalen uit ("Buy/Sell NOW XAUUSD @ x SL @ y TP @ z"). Goudsignalen
worden op papier nagerekend met de echte MT5-koersen (eerst stop of eerst doel?). Resultaatclaims ("+250 pips")
worden apart bewaard, zodat 'geclaimd' naast 'werkelijk' kan. ALLEEN METEN: nooit orders (status ONBEWEZEN).
Toets vooraf vastgelegd: research/prereg_kanaal_signalen.md.
"""
from __future__ import annotations

import html
import logging
import re
import urllib.request
from datetime import timedelta

from core.timeutil import iso, parse_iso

log = logging.getLogger("cgb.kanaal")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS kanaal_berichten (post TEXT PRIMARY KEY, kanaal TEXT, ts_utc TEXT, tekst TEXT,
       soort TEXT)""",
    """CREATE TABLE IF NOT EXISTS kanaal_signalen (post TEXT PRIMARY KEY, kanaal TEXT, ts_utc TEXT, symbool TEXT,
       kant TEXT, instap REAL, sl REAL, tp REAL, status TEXT, r REAL, mfe_r REAL, mae_r REAL, afgesloten_utc TEXT,
       instap_markt REAL)""",
]
GOLD = {"XAUUSD", "GOLD", "XAU"}
SIG_RE = re.compile(r"\b(BUY|SELL)\b(?:\s+(?:NOW|LIMIT|STOP))?\s+(?:#)?([A-Z]{3,6}(?:/[A-Z]{3})?)\s*(?:@|AT|:)?\s*"
                    r"([\d.,]+)(?:\s*[-–/]\s*([\d.,]+))?.*?\bSL\b\s*(?:@|:|AT)?\s*([\d.,]+).*?\bTP\s*1?\b\s*(?:@|:|AT)?\s*"
                    r"([\d.,]+)", re.IGNORECASE | re.DOTALL)
CLAIM_RE = re.compile(r"[+＋]\s*\+?\s*([\d.,]+)\s*K?\s*PIPS?", re.IGNORECASE)


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_page(page: str, kanaal: str) -> list[dict]:
    """Berichten uit het webvoorbeeld: id, tijd (UTC) en tekst."""
    out = []
    for chunk in page.split('data-post="')[1:]:
        m = re.match(r"([^\"]+)\"", chunk)
        if not m or not m.group(1).lower().startswith(kanaal.lower() + "/"):
            continue
        post = m.group(1)
        t = re.search(r'<time[^>]*datetime="([^"]+)"', chunk)
        # alleen de EIGEN tekst; een geciteerd bericht (antwoord) staat in 'js-message_reply_text' en telt niet
        body = re.search(r'class="tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>', chunk, re.DOTALL)
        text = ""
        if body:
            text = re.sub(r"<br\s*/?>", "\n", body.group(1))
            text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if not t:
            continue
        try:
            ts = parse_iso(t.group(1))
        except (TypeError, ValueError):
            continue
        out.append({"post": post, "ts": ts, "tekst": text})
    return out


def parse_signal(text: str) -> dict | None:
    m = SIG_RE.search(text or "")
    if not m:
        return None
    side, sym = m.group(1).upper(), m.group(2).upper().replace("/", "")
    lo, hi = _num(m.group(3)), _num(m.group(4))
    entry = (lo + hi) / 2 if (lo and hi) else lo
    sl, tp = _num(m.group(5)), _num(m.group(6))
    if not (entry and sl and tp):
        return None
    if side == "BUY" and not (sl < entry < tp) or side == "SELL" and not (tp < entry < sl):
        return None                       # niveaus kloppen niet met de richting → niet meetbaar
    return {"kant": side, "symbool": "XAUUSD" if sym in GOLD else sym, "instap": entry, "sl": sl, "tp": tp}


class KanaalVolger:
    def __init__(self, db, cfg: dict | None = None, fetch=None):
        self.db, self.cfg = db, cfg or {}
        self.kanalen = list(self.cfg.get("kanalen", []))
        self.interval = timedelta(minutes=float(self.cfg.get("interval_minuten", 5)))
        self.fetch = fetch or self._http
        self._last = None
        for s in SCHEMA:
            db.conn.execute(s)
        db.conn.commit()

    @staticmethod
    def _http(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ClaudeGoldBot meetmodule)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", errors="replace")

    def step(self, now, broker) -> None:
        if self._last and now - self._last < self.interval:
            return
        self._last = now
        for k in self.kanalen:
            try:
                self.ingest(k, self.fetch(f"https://t.me/s/{k}"))
            except Exception as e:          # kanaal tijdelijk onbereikbaar: volgende keer opnieuw
                log.info("Kanaal %s niet gelezen (%s)", k, type(e).__name__)
        try:
            self.score(now, broker)
        except Exception:
            log.exception("Kanaal-signalen narekenen mislukt")

    def ingest(self, kanaal: str, page: str) -> int:
        new = 0
        for m in parse_page(page, kanaal):
            if self.db.conn.execute("SELECT 1 FROM kanaal_berichten WHERE post=?", (m["post"],)).fetchone():
                continue
            sig = parse_signal(m["tekst"])
            if sig and self.db.conn.execute(
                    "SELECT 1 FROM kanaal_signalen WHERE kanaal=? AND symbool=? AND kant=? AND instap=? AND sl=? AND tp=?",
                    (kanaal, sig["symbool"], sig["kant"], sig["instap"], sig["sl"], sig["tp"])).fetchone():
                sig = None                     # zelfde signaal opnieuw geplaatst: één keer tellen (eerste tijdstip)
            soort = "signaal" if sig else ("claim" if CLAIM_RE.search(m["tekst"]) else "overig")
            self.db._x("INSERT INTO kanaal_berichten(post, kanaal, ts_utc, tekst, soort) VALUES(?,?,?,?,?)",
                       (m["post"], kanaal, iso(m["ts"]), m["tekst"][:1500], soort))
            if sig:
                self.db._x("INSERT INTO kanaal_signalen(post, kanaal, ts_utc, symbool, kant, instap, sl, tp, status) "
                           "VALUES(?,?,?,?,?,?,?,?,?)", (m["post"], kanaal, iso(m["ts"]), sig["symbool"], sig["kant"],
                                                         sig["instap"], sig["sl"], sig["tp"],
                                                         "open" if sig["symbool"] == "XAUUSD" else "ander symbool"))
                log.info("Kanaal %s: signaal %s %s @ %s SL %s TP %s", kanaal, sig["kant"], sig["symbool"],
                         sig["instap"], sig["sl"], sig["tp"])
            new += 1
        return new

    def score(self, now, broker) -> None:
        rows = self.db.conn.execute("SELECT post, ts_utc, kant, instap, sl, tp FROM kanaal_signalen "
                                    "WHERE status='open' AND symbool='XAUUSD'").fetchall()
        for post, ts, side, entry, sl, tp in rows:
            t0 = parse_iso(ts)
            try:
                bars = broker.candles_range("M1", t0, min(now, t0 + timedelta(days=7)))
            except Exception:
                continue
            if not bars:
                continue
            # 'NOW'-signaal: we rekenen vanaf de marktprijs op het moment van posten (eerlijker dan de geclaimde prijs)
            e = bars[0].open
            risk = abs(e - sl)
            if risk <= 0 or (side == "BUY" and e <= sl) or (side == "SELL" and e >= sl):
                self.db._x("UPDATE kanaal_signalen SET status='ongeldig bij posten', instap_markt=? WHERE post=?",
                           (e, post))
                continue
            mfe = mae = 0.0
            res, end = None, None
            for b in bars:
                fav = (b.high - e) if side == "BUY" else (e - b.low)
                adv = (e - b.low) if side == "BUY" else (b.high - e)
                mfe, mae = max(mfe, fav / risk), max(mae, adv / risk)
                hit_sl = b.low <= sl if side == "BUY" else b.high >= sl
                hit_tp = b.high >= tp if side == "BUY" else b.low <= tp
                if hit_sl:                       # zelfde minuut: voorzichtig, eerst de stop
                    res, end = -1.0, b.open_utc
                    break
                if hit_tp:
                    res, end = abs(tp - e) / risk, b.open_utc
                    break
            if res is None and now >= t0 + timedelta(days=7):
                last = bars[-1].close
                res, end = ((last - e) if side == "BUY" else (e - last)) / risk, bars[-1].open_utc
            if res is not None:
                self.db._x("UPDATE kanaal_signalen SET status='klaar', r=?, mfe_r=?, mae_r=?, afgesloten_utc=?, "
                           "instap_markt=? WHERE post=?", (round(res, 3), round(mfe, 2), round(mae, 2), iso(end), e, post))


def kanaal_lines(conn) -> list[str]:
    try:
        rows = conn.execute("SELECT kanaal, COUNT(*), SUM(soort='signaal'), SUM(soort='claim') FROM kanaal_berichten "
                            "GROUP BY kanaal").fetchall()
        sc = conn.execute("SELECT kanaal, r FROM kanaal_signalen WHERE status='klaar'").fetchall()
    except Exception:
        return []
    L = []
    for k, n, nsig, nclaim in rows:
        rs = [r for kk, r in sc if kk == k]
        line = (f"Kanaal {k}: {n} berichten, {nsig or 0} met concrete niveaus, {nclaim or 0} resultaatclaims; "
                f"goud nagerekend: {len(rs)}")
        if rs:
            win = sum(r > 0 for r in rs) / len(rs)
            line += f" → gem {sum(rs) / len(rs):+.2f}R, winst {win:.0%}"
        L.append(line + " (ONBEWEZEN; oordeel bij ≥ 30, research/prereg_kanaal_signalen.md)")
    return ([""] + L) if L else []
