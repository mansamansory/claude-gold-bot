"""LIVE DASHBOARD (alleen lezen) — candles met de signalen en posities van de bot, in je browser op de pc.

Start: DASHBOARD.bat → opent http://127.0.0.1:8765 (alleen bereikbaar vanaf deze pc).
- Haalt candles en open posities rechtstreeks uit de draaiende MT5-terminal (alleen lezen; geen orders, geen login).
- Haalt signalen (BUY/SELL), S1-/G1-observaties en knop-orders uit data/bot.sqlite (alleen lezen).
- AUTO-TRADE-knop: zichtbaar maar GEBLOKKEERD. Wordt pas actief als er een strategie met aangetoonde voorsprong is,
  AUTO_DEMO is goedgekeurd door de eigenaar en de bot dat via de database vrijgeeft. Dit dashboard kan zelf NOOIT
  handelen of instellingen wijzigen: er bestaat geen schrijf-endpoint.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.timeutil import fmt_nl, server_epoch_to_utc_ny_close, to_nl  # noqa: E402

TFS = {"M1": 60, "M5": 300, "M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}
HOST, PORT = "127.0.0.1", 8765
LWC_URL = "https://unpkg.com/lightweight-charts@4.2.0/dist/lightweight-charts.standalone.production.js"
LWC_LOCAL = Path(__file__).resolve().parent / "static" / "lightweight-charts.js"


def ensure_library() -> bool:
    """Grafiekbibliotheek (open source, TradingView) één keer lokaal bewaren, zodat het dashboard niet van een CDN afhangt."""
    if LWC_LOCAL.exists() and LWC_LOCAL.stat().st_size > 50_000:
        return True
    try:
        import urllib.request
        LWC_LOCAL.parent.mkdir(exist_ok=True)
        data = urllib.request.urlopen(LWC_URL, timeout=20).read()
        if len(data) > 50_000:
            LWC_LOCAL.write_bytes(data)
            return True
    except Exception as e:
        print(f"Grafiekbibliotheek niet lokaal opgeslagen ({e}); de browser laadt hem van internet.")
    return False


def nl_ts(dt: datetime) -> int:
    """Unix-seconden verschoven naar NL-kloktijd, zodat de grafiek NL-tijd toont."""
    return int(dt.timestamp() + to_nl(dt).utcoffset().total_seconds())


def parse_utc(s: str | None) -> datetime | None:
    if not s:
        return None
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------------------------- bronnen
class MT5Source:
    """Alleen-lezen koppeling met de al draaiende MT5-terminal (geen login, geen orders)."""

    def __init__(self, symbol: str, magic: int, terminal_path: str | None = None, mt5=None):
        if mt5 is None:
            import MetaTrader5 as mt5  # alleen op de pc beschikbaar
        self.mt5, self.symbol, self.magic = mt5, symbol, magic
        self.lock = threading.Lock()
        # Vastpinnen op de terminal van KANTOOR 1 (fout 21-12: zonder pad koppelde het dashboard soms aan de
        # FTMO-terminal van kantoor 2 → 'geen open posities' terwijl die er wel waren).
        ok = mt5.initialize(path=terminal_path, timeout=20000) if terminal_path else mt5.initialize()
        if not ok:
            raise RuntimeError(f"MT5 niet bereikbaar: {mt5.last_error()}")
        if terminal_path:
            ti = mt5.terminal_info()
            from pathlib import PureWindowsPath as W
            if ti is None or str(W(ti.path)).lower().rstrip("\\") != str(W(terminal_path).parent).lower():
                mt5.shutdown()
                raise RuntimeError(f"Dashboard gekoppeld aan verkeerde terminal ({ti.path if ti else '?'}); gestopt")
        self.tf = {"M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15,
                   "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}

    def candles(self, tf: str, n: int):
        with self.lock:
            rates = self.mt5.copy_rates_from_pos(self.symbol, self.tf[tf], 0, n)
        out = []
        for r in rates if rates is not None else []:
            try:
                t = server_epoch_to_utc_ny_close(float(r["time"]))
            except ValueError:
                continue
            out.append((t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
        return out

    def tick(self):
        """Laatste koers (bid/ask) met tijd; voor de live grafiek."""
        with self.lock:
            t = self.mt5.symbol_info_tick(self.symbol)
        if not t:
            return None
        try:
            ts = server_epoch_to_utc_ny_close(float(t.time))
        except ValueError:
            return None
        return ts, float(t.bid), float(t.ask)

    def positions(self):
        with self.lock:
            ps = self.mt5.positions_get(symbol=self.symbol) or []
        def ts(p):                         # openingstijd (servertijd → NL-tijdas van de grafiek), voor de instappijl
            try:
                return nl_ts(server_epoch_to_utc_ny_close(float(p.time)))
            except Exception:
                return None
        return [{"ticket": p.ticket, "side": "BUY" if p.type == 0 else "SELL", "volume": p.volume,
                 "open": p.price_open, "sl": p.sl, "tp": p.tp, "profit": p.profit, "nl_ts": ts(p),
                 "bot": p.magic == self.magic, "poot": leg_of(getattr(p, "comment", ""), p.magic == self.magic)}
                for p in ps]

    def tp_deals(self, days: int = 3) -> list[dict]:
        """Gesloten op het winstdoel (DEAL_REASON_TP = 5) — voor de 💰-melding (eigenaar 21-12-2026)."""
        now = datetime.now(timezone.utc)
        with self.lock:
            deals = self.mt5.history_deals_get(now - timedelta(days=days), now + timedelta(hours=3)) or []
        out = []
        for d in deals:
            if d.entry in (1, 3) and getattr(d, "reason", None) == 5:
                try:
                    t = fmt_nl(server_epoch_to_utc_ny_close(float(d.time)))[11:16]
                except Exception:
                    t = ""
                out.append({"id": f"K1-{d.ticket}", "kantoor": "K1", "side": "BUY" if d.type == 1 else "SELL",
                            "volume": d.volume, "prijs": d.price, "winst": round(d.profit + d.swap + d.commission, 2),
                            "tijd": t})
        return out

    def deal_history(self, days: int = 30):
        now = datetime.now(timezone.utc)
        with self.lock:
            deals = self.mt5.history_deals_get(now - timedelta(days=days), now + timedelta(hours=3)) or []
        out = []
        for d in deals:
            if d.entry in (1, 2, 3):
                out.append((datetime.fromtimestamp(d.time, tz=timezone.utc), d.profit + d.commission + d.swap))
        return sorted(out)

    def deal_history_full(self, days: int = 3650):
        """Alle gesloten deals sinds het begin (eigenaar 16-12: grafiek winst/verlies vanaf het begin)."""
        now = datetime.now(timezone.utc)
        deals = []
        for dd in (days, 730, 365, 120):    # sommige terminals geven bij een heel lange periode niets terug
            with self.lock:
                deals = self.mt5.history_deals_get(now - timedelta(days=dd), now + timedelta(hours=3)) or []
            if deals:
                break
        out = []
        # MT5 geeft bij het SLUITEN vaak geen botcommentaar mee: tactiek opzoeken via de instapdeal van dezelfde positie
        entry_comment = {getattr(d, "position_id", None): getattr(d, "comment", "") for d in deals if d.entry == 0}
        for d in deals:
            if d.entry in (1, 2, 3) and getattr(d, "symbol", self.symbol) == self.symbol:
                bot = getattr(d, "magic", 0) == self.magic
                cmt = entry_comment.get(getattr(d, "position_id", None)) or getattr(d, "comment", "")
                out.append((datetime.fromtimestamp(d.time, tz=timezone.utc), d.profit + d.commission + d.swap,
                            leg_of(cmt, bot)))
        return sorted(out, key=lambda x: x[0])

    def today_result(self):
        start = to_nl(datetime.now(timezone.utc)).replace(hour=0, minute=0, second=0, microsecond=0)
        with self.lock:
            deals = self.mt5.history_deals_get(start.astimezone(timezone.utc) - timedelta(hours=3),
                                               datetime.now(timezone.utc) + timedelta(hours=3)) or []
        rel = [d for d in deals if d.symbol == self.symbol and d.entry in (1, 3)]   # uitgaande deals
        return {"trades": len(rel), "resultaat": round(sum(d.profit + d.commission + d.swap for d in rel), 2)}

    def account(self):
        with self.lock:
            a = self.mt5.account_info()
            t = self.mt5.symbol_info_tick(self.symbol)
        acc = {"equity": a.equity, "balance": a.balance, "currency": a.currency,
               "demo": a.trade_mode == 0} if a else {}
        if t:
            acc.update({"bid": t.bid, "ask": t.ask})
        return acc


class TickFeed:
    """Eén lezer van de MT5-koers voor ALLE open dashboards (pc + telefoon): elke 0,15 s kijken, en alleen bij een
    nieuwe koers iedereen wakker maken. Zo krijgt de grafiek elke tick, zonder MT5 per browser te belasten."""

    def __init__(self, src, interval: float = 0.15):
        self.src, self.interval = src, interval
        self.cond = threading.Condition()
        self.seq, self.last = 0, None
        self._started = False

    def _run(self):
        import time
        while True:
            try:
                tk = self.src.tick()
                if tk:
                    ts, bid, ask = tk
                    if not self.last or (bid, ask) != (self.last["bid"], self.last["ask"]):
                        with self.cond:
                            self.last = {"t": nl_ts(ts), "bid": bid, "ask": ask}
                            self.seq += 1
                            self.cond.notify_all()
                time.sleep(self.interval)
            except Exception:
                time.sleep(1.0)

    def start(self):
        if not self._started:
            self._started = True
            threading.Thread(target=self._run, name="ticks", daemon=True).start()

    def wait(self, seen: int, timeout: float):
        """Wacht op een koers nieuwer dan `seen`; geeft (seq, laatste) terug (zelfde seq = time-out)."""
        self.start()
        with self.cond:
            if self.seq == seen:
                self.cond.wait(timeout)
            return self.seq, self.last


class StaticSource:
    """Voor tests/droogdraai: vaste candles (UTC) en geen posities."""

    def __init__(self, candles_by_tf: dict, positions=None, account=None):
        self.c, self.p, self.a = candles_by_tf, positions or [], account or {}

    def candles(self, tf, n):
        return self.c.get(tf, [])[-n:]

    def tick(self):
        return getattr(self, "t", None)

    def positions(self):
        return self.p

    def account(self):
        return self.a

    def deal_history(self, days=30):
        return getattr(self, "deals", [])

    def deal_history_full(self, days=3650):
        return getattr(self, "deals_full", [])


# ---------------------------------------------------------------------------------------------- API
def api_candles(src, tf: str, n: int) -> list[dict]:
    return [{"time": nl_ts(t), "open": o, "high": h, "low": l, "close": c} for t, o, h, l, c in src.candles(tf, n)]


def _db(path: Path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def _has(c, table):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def api_markers(db_path: Path, tf: str, start_utc: datetime | None) -> list[dict]:
    """Markeringen op de candle waarin ze vielen (afgerond op het tijdframe)."""
    if not db_path.exists():
        return []
    step = TFS[tf]
    since = (start_utc or datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    out = []

    def add(ts, kind, text, pos, shape, color):
        d = parse_utc(ts)
        if not d:
            return
        t = nl_ts(d)
        out.append({"time": t - t % step, "position": pos, "shape": shape, "color": color, "text": text, "kind": kind})

    c = _db(db_path)
    try:
        for ts, action, reason, entry, sl, tp, outcome in c.execute(
                "SELECT ts_utc, action, reason, entry_ref, sl, tp, outcome FROM signals "
                "WHERE action IN ('BUY','SELL') AND ts_utc>=? ORDER BY ts_utc", (since,)):
            buy = action == "BUY"
            add(ts, "signaal", f"{action} {entry or 0:.2f}", "belowBar" if buy else "aboveBar",
                "arrowUp" if buy else "arrowDown", "#0aac23" if buy else "#dc3c3d")
        if _has(c, "s1_obs"):
            for day, ent, ask, ext, exb, res in c.execute(
                    "SELECT day, entry_utc, ask, exit_utc, exit_bid, result_r FROM s1_obs WHERE entry_utc>=?", (since,)):
                add(ent, "s1", f"S1 in {ask:.2f}", "belowBar", "circle", "#257de0")
                if ext and res is not None:
                    add(ext, "s1", f"S1 uit {res:+.2f}R", "aboveBar", "square", "#257de0")
        if _has(c, "g1_obs"):
            for wk, ent, ask, ext, res in c.execute(
                    "SELECT week, entry_utc, ask, exit_utc, result_pct FROM g1_obs WHERE entry_utc>=?", (since,)):
                add(ent, "g1", f"G1 in {ask:.2f}", "belowBar", "circle", "#6a4ce2")
                if ext and res is not None:
                    add(ext, "g1", f"G1 uit {res:+.2f}%", "aboveBar", "square", "#6a4ce2")
        if _has(c, "ai_decisions"):     # eigenaar 16-12 16:46: de AI zet zijn eigen aantekeningen in de grafiek
            cols = {r[1] for r in c.execute("PRAGMA table_info(ai_decisions)")}
            nsel = "notitie" if "notitie" in cols else "''"
            vsel = "variant" if "variant" in cols else "'AI'"
            last_hour = {}
            for ts, act, st, conf, note, why, var in c.execute(
                    f"SELECT ts_utc, actie, status, vertrouwen, {nsel}, reden, {vsel} FROM ai_decisions WHERE ts_utc>=? "
                    "ORDER BY ts_utc", (since,)):
                txt = (note or "").strip()
                if act in ("BUY", "SELL"):
                    done = st == "instap"
                    lab = f"{'AI-B' if var == 'AIB' else 'AI'} {act} {conf or 0:.1f}" + ("" if done else f" ✗ {(st or '')[:18]}")
                    add(ts, "ai", lab + (f" · {txt}" if txt else ""), "belowBar" if act == "BUY" else "aboveBar",
                        "arrowUp" if act == "BUY" else "arrowDown", "#a855f7" if done else "#7c6a99")
                else:
                    last_hour[(ts or "")[:13]] = (ts, txt or f"AI: niets ({(why or '')[:30]})")
            for ts, txt in last_hour.values():          # 'niets' hooguit één notitie per uur (overzicht)
                add(ts, "ai", txt, "aboveBar", "circle", "#8b7fa8")
        if _has(c, "orders"):
            for ts, side, price, status in c.execute(
                    "SELECT ts_utc, side, price, status FROM orders WHERE ts_utc>=?", (since,)):
                add(ts, "order", f"ORDER {side} {price or 0:.2f} ({status})", "belowBar" if side == "BUY" else "aboveBar",
                    "arrowUp" if side == "BUY" else "arrowDown", "#f2a600")
    finally:
        c.close()
    out.sort(key=lambda m: m["time"])
    return out


def api_levels(src) -> dict:
    """Hoogste hoog / laagste laag van de laatste 24 afgesloten H1-candles (methode eigenaar) + vorige dag."""
    h1 = src.candles("H1", 26)
    d1 = src.candles("D1", 3)
    out = {}
    if len(h1) >= 25:
        last = h1[-25:-1]
        out["h1_hoog"], out["h1_laag"] = max(c[2] for c in last), min(c[3] for c in last)
    if len(d1) >= 2:
        out["vorige_dag_hoog"], out["vorige_dag_laag"] = d1[-2][2], d1[-2][3]
    return out


def next_moments(now: datetime) -> list[str]:
    """Volgende vaste momenten (servertijd = New York + 7 u), in NL-tijd."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    srv_now = now.astimezone(ny).replace(tzinfo=None) + timedelta(hours=7)

    def to_utc(srv):
        return (srv - timedelta(hours=7)).replace(tzinfo=ny).astimezone(timezone.utc)

    s1 = srv_now.replace(hour=1, minute=30, second=0, microsecond=0)
    while s1 <= srv_now or s1.weekday() > 4:
        s1 += timedelta(days=1)
    g1 = srv_now.replace(hour=21, minute=0, second=0, microsecond=0)
    while g1 <= srv_now or g1.weekday() != 4:
        g1 += timedelta(days=1)
    return [f"S1-meting: {fmt_nl(to_utc(s1))[:16]}", f"G1 weekend-meting: {fmt_nl(to_utc(g1))[:16]}"]


def api_journal(db_path: Path, tf: str) -> list[dict]:
    if not db_path.exists():
        return []
    c = _db(db_path)
    try:
        if not _has(c, "journal"):
            return []
        step = TFS[tf]
        out = []
        for ts, text in c.execute("SELECT ts_utc, text FROM journal ORDER BY id DESC LIMIT 50"):
            d = parse_utc(ts)
            t = nl_ts(d)
            out.append({"time": t - t % step, "position": "aboveBar", "shape": "circle", "color": "#ee7fac",
                        "text": "📝 " + text[:40], "kind": "dagboek"})
        return sorted(out, key=lambda m: m["time"])
    finally:
        c.close()


def signal_outcome(side: str, entry: float, sl: float, tp: float, after: list) -> str:
    """Wat zou het signaal hebben gedaan? Eerst geraakt: SL of TP (zelfde candle → SL eerst). Alleen ter leering."""
    if not (entry and sl and tp) or not after:
        return "loopt nog / geen data"
    risk = abs(entry - sl)
    for _, o, h, l, c in after:
        if side == "BUY":
            if l <= sl:
                return "SL geraakt (−1 R)"
            if h >= tp:
                return f"TP geraakt (+{abs(tp - entry) / risk:.1f} R)"
        else:
            if h >= sl:
                return "SL geraakt (−1 R)"
            if l <= tp:
                return f"TP geraakt (+{abs(entry - tp) / risk:.1f} R)"
    last = after[-1][4]
    r = ((last - entry) if side == "BUY" else (entry - last)) / risk if risk else 0
    return f"nog open ({r:+.2f} R)"


def session_strip(candles_nl: list[dict]) -> list[dict]:
    """Gekleurde balk per candle: Azië / Londen / New York (op basis van UTC-uur; grof, alleen ter oriëntatie)."""
    out = []
    for c in candles_nl:
        utc_h = datetime.fromtimestamp(c["time"], tz=timezone.utc)
        d = utc_h - (to_nl(utc_h).utcoffset() or timedelta(0))     # terug naar echte UTC
        h = d.hour
        color = "rgba(37,125,224,0.35)" if (h >= 23 or h < 7) else "rgba(212,167,44,0.35)" if h < 13 else "rgba(10,172,35,0.35)"
        out.append({"time": c["time"], "value": 1, "color": color})
    return out


def api_day(src) -> dict:
    """Dagstatistiek zoals in trading-apps: opening, hoog, laag, verandering t.o.v. opening."""
    d1 = src.candles("D1", 2)
    if not d1:
        return {}
    t, o, h, l, c = d1[-1]
    return {"open": o, "hoog": h, "laag": l, "laatst": c, "verschil": c - o, "pct": (c / o - 1) * 100 if o else 0}


def api_equity(src, days: int = 30) -> list[dict]:
    """Cumulatief resultaat van gesloten deals (laatste 30 dagen) voor de mini-grafiek."""
    try:
        deals = src.deal_history(days)
    except Exception:
        return []
    cum, out, last = 0.0, [], None
    for t, pnl in sorted(deals, key=lambda d: d[0]):
        cum += pnl
        ts = nl_ts(t)
        if last is not None and ts <= last:            # grafiek eist oplopende, unieke tijden (anders 'Value is null')
            ts = last + 1
        last = ts
        out.append({"time": ts, "value": round(cum, 2)})
    return out


def api_resultaat(src, filt: str = "alles") -> dict:
    """Winst en verlies per gesloten trade + opgeteld resultaat sinds het begin. filt: alles | bot | handmatig | <poot>."""
    try:
        deals = src.deal_history_full()
    except Exception:
        return {"punten": [], "poten": [], "totaal": 0.0}
    poten = sorted({leg for _, _, leg in deals})
    cum, pts, win, loss, nw, nl, last = 0.0, [], 0.0, 0.0, 0, 0, None
    for t, pnl, leg in deals:
        if filt == "bot" and leg == "handmatig" or filt not in ("alles", "bot") and leg != filt:
            continue
        cum += pnl
        ts = nl_ts(t)
        if last is not None and ts <= last:            # grafiek eist oplopende, unieke tijden
            ts = last + 1
        last = ts
        pts.append({"time": ts, "pnl": round(pnl, 2), "cum": round(cum, 2), "poot": leg})
        if pnl >= 0:
            win, nw = win + pnl, nw + 1
        else:
            loss, nl = loss + pnl, nl + 1
    return {"punten": pts, "poten": poten, "totaal": round(cum, 2), "winst": round(win, 2), "verlies": round(loss, 2),
            "n_winst": nw, "n_verlies": nl, "filter": filt}


def next_g1w3(now: datetime) -> dict:
    """Volgende G1-instap (vr 14:00 NY) en W3-instap (zo 18:31 NY) als NL-tijd + unix-tijd (voor aftellen)."""
    from zoneinfo import ZoneInfo
    ny = now.astimezone(ZoneInfo("America/New_York"))
    out = {}
    for key, wd, hh, mm in (("g1", 4, 14, 0), ("w3", 6, 18, 31)):
        d = ny.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=(wd - ny.weekday()) % 7)
        if d <= ny:
            d += timedelta(days=7)
        out[key] = {"nl": fmt_nl(d)[:16], "ts": int(d.timestamp())}
    return out


def leg_of(comment: str, is_bot: bool) -> str:
    """Poot uit het ordercommentaar CGB-<poot>-…; handmatige trades = 'handmatig'."""
    if not is_bot:
        return "handmatig"
    parts = (comment or "").split("-")
    return parts[1] if len(parts) >= 3 and parts[1] in ("G1", "W3", "R", "AI", "AIB", "DAG", "AIDAG", "TL") else "bot"


def ai_info(c) -> dict:
    """AI-poot voor dashboard/telefoon: laatste besluit + gemeten leerlus (alleen lezen)."""
    if not _has(c, "ai_decisions"):
        return {}
    out = {}
    cols = {r[1] for r in c.execute("PRAGMA table_info(ai_decisions)")}
    row = c.execute("SELECT ts_utc, actie, vertrouwen, status, reden FROM ai_decisions ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        out["laatste"] = {"tijd": fmt_nl(parse_utc(row[0]))[:16], "actie": row[1], "vertrouwen": row[2],
                          "status": row[3], "reden": (row[4] or "")[:160]}
    if "schaduw_r" in cols:
        rs = [r[0] for r in c.execute("SELECT schaduw_r FROM ai_decisions WHERE schaduw_r IS NOT NULL")]
        out["metingen"] = {"n": len(rs), "gem_r": round(sum(rs) / len(rs), 2) if rs else None,
                           "winst_pct": round(100 * sum(x > 0 for x in rs) / len(rs)) if rs else None}
    if _has(c, "ai_werkboek"):
        wb = c.execute("SELECT versie, regels FROM ai_werkboek WHERE status='actief' ORDER BY versie DESC LIMIT 1").fetchone()
        out["werkboek"] = {"versie": wb[0], "regels": len(json.loads(wb[1]))} if wb else None
    if _has(c, "ai_lessen"):
        les = c.execute("SELECT les, r, soort FROM ai_lessen ORDER BY id DESC LIMIT 1").fetchone()
        out["les"] = {"tekst": les[0], "r": les[1], "bron": "Claude" if (les[2] or "").startswith("claude") else "lokaal"} if les else None
    return out


def dag_info(root: Path, c, section: str = "daghandel", prefix: str = "dag") -> dict:
    """DAG- of AIDAG-poot voor dashboard/telefoon (alleen lezen): aan/uit, instapvariant, geblokkeerd, netto sinds
    vrijgave. AIDAG: section 'ai_daghandel', prefix 'aidag'."""
    cfg = json.loads((root / "config" / "settings.json").read_text(encoding="utf-8")).get(section) or {}
    out = {"aan": bool(cfg.get("enabled")), "instap": cfg.get("instap"), "geblokkeerd": False, "sinds_vrijgave_eur": 0.0}
    if not _has(c, "state"):
        return out
    def get(k, d=None):
        r = c.execute("SELECT value FROM state WHERE key=?", (k,)).fetchone()
        return json.loads(r[0]) if r else d
    rel, led = get(f"{prefix}_vrijgegeven_utc"), get(f"{prefix}_resultaten", {}) or {}
    out["geblokkeerd"] = bool(get(f"{prefix}_blokkade", False))
    out["sinds_vrijgave_eur"] = round(sum(x[1] for x in led.values() if rel is None or x[-1] >= rel), 2)
    out["trades"] = len(led)
    return out


def bot_info(db_path: Path, c) -> dict:
    """Modus, auto aan/uit, strategie, online-status, waakhond en G1/W3-leerlus (alleen lezen)."""
    root = db_path.parent.parent
    info = {"modus": "onbekend", "auto": False, "strategie": "—", "online": False, "waakhond": "niet geïnstalleerd"}
    try:
        cfg = json.loads((root / "config" / "settings.json").read_text(encoding="utf-8"))
        mode, info["strategie"] = cfg.get("mode", "—"), cfg.get("strategy", {}).get("name", "—")
        row = c.execute("SELECT value FROM state WHERE key='mode_override'").fetchone() if _has(c, "state") else None
        ov = json.loads(row[0]) if row else None
        rank = {"READ_ONLY": 0, "SIGNAL_ONLY": 1, "AUTO_DEMO": 2}
        if ov and rank.get(ov, 9) < rank.get(mode, 9):
            mode = ov
        info["modus"], info["auto"] = mode, mode == "AUTO_DEMO"
    except Exception:
        pass
    last = c.execute("SELECT MAX(ts_utc) FROM events").fetchone()[0]
    kind = c.execute("SELECT kind FROM events WHERE kind IN ('START','STOP') ORDER BY id DESC LIMIT 1").fetchone()
    alive = root / "data" / "alive"
    if alive.exists():                       # levendigheidsbestand (elke 30 s): nauwkeuriger dan de uurlijkse heartbeat
        info["online"] = datetime.now(timezone.utc).timestamp() - alive.stat().st_mtime < 120
    else:
        info["online"] = bool(kind and kind[0] == "START" and last
                              and (datetime.now(timezone.utc) - parse_utc(last)).total_seconds() < 2 * 3600)
    wd = root / "data" / "watchdog_state.json"
    if wd.exists():
        age = (datetime.now(timezone.utc).timestamp() - wd.stat().st_mtime) / 60
        info["waakhond"] = "actief" if age < 3 else f"stil ({age:.0f} min)"
    if _has(c, "g1w3_shadow"):
        rows = c.execute("SELECT variant, COUNT(result_r), AVG(result_r), SUM(result_r) FROM g1w3_shadow "
                         "WHERE result_r IS NOT NULL GROUP BY variant").fetchall()
        info["leerlus"] = [{"variant": v, "n": n, "gem": round(a or 0, 3), "totaal": round(t or 0, 2)} for v, n, a, t in rows]
        if _has(c, "state"):
            info["regime"] = {}
        if _has(c, "state"):
            for tf in ("H1", "D1"):
                r = c.execute("SELECT value FROM state WHERE key=?", (f"regime_{tf}",)).fetchone()
                v = json.loads(r[0]) if r else {}
                info["regime"][tf] = {"stand": {1: "BULLISH", -1: "BEARISH"}.get(v.get("regime"), "onbekend"),
                                      "sinds": fmt_nl(parse_utc(v["sinds"]))[:16] if v.get("sinds") else "—"}
        info["rem"] = {leg: bool(json.loads(r[0])) if (r := c.execute("SELECT value FROM state WHERE key=?",
                                                                            (f"leren_rem_{leg}",)).fetchone()) else False
                           for leg in ("G1", "W3", "R", "AI", "AIB")}
    try:   # poot DAG (daghandel, eigenaar 16-12-2026): variant, blokkade, opgeteld sinds vrijgave
        info["dag"] = dag_info(root, c)
    except Exception:
        info["dag"] = {}
    try:   # poot AIDAG (eigen AI-daghandelpositie, eigenaar 16-12-2026 16:22)
        info["aidag"] = dag_info(root, c, "ai_daghandel", "aidag")
    except Exception:
        info["aidag"] = {}
    try:
        info["ai"] = ai_info(c)
    except Exception:
        info["ai"] = {}
    return info


def api_fabriek(root: Path) -> dict:
    """Tactiekfabriek (research/fabriek): laatste generatie + totaal; alleen lezen."""
    out = {"generatie": None}
    try:
        last = json.loads((root / "research" / "data" / "fabriek_laatste.json").read_text(encoding="utf-8"))
        out = {"generatie": last.get("generatie"), "regels": last.get("regels_getest_op_ontwikkeling"),
               "door_ontwikkeling": last.get("door_ontwikkeling"), "drempel": last.get("vereiste_t_val_test_samen"),
               "kandidaten": [r.get("beschrijving") for r in last.get("kandidaten", [])],
               "top": [{"regel": r.get("beschrijving"), "ontw_t": r.get("ontwikkeling_t"),
                        "val_t": r.get("validatie", {}).get("t"), "test_t": r.get("test", {}).get("t"),
                        "samen_t": r.get("val_test_samen", {}).get("t"), "ok": r.get("geslaagd")}
                       for r in last.get("resultaten", [])[:5]]}
        tel = json.loads((root / "research" / "fabriek" / "teller.json").read_text(encoding="utf-8"))
        out["generaties"] = len(tel.get("generaties", []))
        out["getoetst_totaal"] = tel.get("getoetst_op_ongeziene_data")
    except (OSError, ValueError):
        pass
    return out


def ai_notes(c, n: int = 8):
    """Laatste AI-aantekeningen (NL-tijd) + het plan van het laatste BUY/SELL-voorstel van het afgelopen uur."""
    try:
        cols = {r[1] for r in c.execute("PRAGMA table_info(ai_decisions)")}
        nsel = "notitie" if "notitie" in cols else "''"
        rows = c.execute(f"SELECT ts_utc, actie, status, vertrouwen, {nsel}, reden, prijs, voorstel, sl_v, tp_v "
                         "FROM ai_decisions ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    except Exception:
        return [], None
    notes, plan = [], None
    for ts, act, st, conf, note, why, px, vs, slv, tpv in rows:
        t = parse_utc(ts)
        notes.append({"tijd": to_nl(t).strftime("%H:%M") if t else "", "actie": act, "status": st,
                      "vertrouwen": conf, "notitie": note or "", "reden": (why or "")[:160]})
        if plan is None and vs in ("BUY", "SELL") and px and slv and tpv and t \
                and (datetime.now(timezone.utc) - t).total_seconds() <= 3600:
            sg = 1 if vs == "BUY" else -1
            plan = {"richting": vs, "instap": round(px, 2), "sl": round(px - sg * slv, 2), "tp": round(px + sg * tpv, 2),
                    "tijd": to_nl(t).strftime("%H:%M"), "status": st}
    return notes, plan


def handel_verzoek(data_dir: Path, req: dict) -> str | None:
    """Legt een handmatig orderverzoek neer voor de engine (data/handel/verzoek_<id>.json). Alleen geldige velden."""
    import secrets as _sec
    soort = req.get("soort")
    if soort == "open":
        if req.get("side") not in ("BUY", "SELL"):
            return None
        try:
            clean = {"soort": "open", "side": req["side"], "lot": float(req.get("lot")),
                     "sl_usd": float(req.get("sl_usd")), "tp_usd": float(req.get("tp_usd") or 0)}
        except (TypeError, ValueError):
            return None
    elif soort == "sluit":
        try:
            clean = {"soort": "sluit", "ticket": int(req.get("ticket"))}
        except (TypeError, ValueError):
            return None
    else:
        return None
    if req.get("kantoor") not in (None, "", "k1", "k2"):      # kantoor 3 (LIVE) is ALLEEN LEZEN: nooit een order
        return None
    clean["ts_utc"] = datetime.now(timezone.utc).isoformat()
    k2 = req.get("kantoor") == "k2"            # eigenaar 21-12 11:28: kiezen tussen K1 (Pepperstone) en K2 (FTMO)
    rid = ("k2" if k2 else "") + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + _sec.token_hex(3)
    d = data_dir / ("handel_k2" if k2 else "handel")
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"_{rid}.tmp"
    tmp.write_text(json.dumps(clean), encoding="utf-8")
    tmp.replace(d / f"verzoek_{rid}.json")
    if k2:
        start_k2_handel()
    return rid


def start_k2_handel() -> None:
    """Kantoor 2 voert uit in een APART proces (tools/kantoor2_handel.py) — dit dashboard blijft aan Pepperstone."""
    import subprocess
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "kantoor2_handel.py")],
                         cwd=str(Path(__file__).resolve().parent.parent), creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def handel_resultaat(data_dir: Path, rid: str) -> dict:
    if not rid.isalnum():
        return {"status": "fout", "detail": "ongeldig id"}
    f = data_dir / ("handel_k2" if rid.startswith("k2") else "handel") / f"resultaat_{rid}.json"
    if not f.exists():
        return {"status": "wacht"}
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "wacht"}
    return {"status": "ok" if r.get("ok") else "fout", **r}


def api_meldingen(c, now: datetime | None = None, hours: int = 6, venster_min: int = 15, n: int = 8) -> list[dict]:
    """Instapmeldingen voor de telefoon/dashboard (eigenaar 16-12 18:06): elke ECHT geopende bot-positie (alle tactieken)
    met richting, instapzone, SL, TP, geldigheidsvenster en de actuele trend. Alles demo en ONBEWEZEN."""
    now = now or datetime.now(timezone.utc)
    try:
        rows = c.execute("SELECT client_id, ts_utc, side, sl, tp, COALESCE(filled_price, price) FROM orders "
                         "WHERE status='FILLED' AND ts_utc>=? ORDER BY ts_utc DESC LIMIT ?",
                         ((now - timedelta(hours=hours)).isoformat(), n)).fetchall()
    except sqlite3.Error:
        return []
    tr = live_trend(c) or {}
    kort, mid = tr.get("kort") or "—", tr.get("middellang") or "—"
    out = []
    for cid, ts, side, sl, tp, px in rows:
        t = parse_utc(ts)
        if not t or not px or not sl:
            continue
        poot = (cid or "").split("-")[1] if (cid or "").count("-") >= 2 else "bot"
        stop = abs(px - sl)
        band = round(0.25 * stop, 2)
        lo, hi = (px - band, px) if side == "BUY" else (px, px + band)
        tot = t + timedelta(minutes=venster_min)
        tegen = (side == "BUY" and mid == "NEER") or (side == "SELL" and mid == "OP")
        out.append({"id": cid, "tijd": to_nl(t).strftime("%H:%M"), "geldig_tot": to_nl(tot).strftime("%H:%M"),
                    "geldig": now < tot, "richting": side, "poot": poot, "instap": round(px, 2),
                    "zone": [round(lo, 2), round(hi, 2)], "sl": round(sl, 2), "tp": round(tp, 2) if tp else None,
                    "rr": round(abs(tp - px) / stop, 1) if tp and stop else None, "trend_kort": kort,
                    "trend_middellang": mid, "tegen_trend": tegen, "label": "ONBEWEZEN · demo"})
    return out


def live_trend(c) -> dict | None:
    """Actuele trend uit de engine (elke tick, ms), met NL-tijd voor de laatste tick."""
    try:
        row = c.execute("SELECT value FROM state WHERE key='live_trend'").fetchone()
        if not row:
            return None
        lt = json.loads(row[0])
        t = parse_utc(lt.get("laatste_tick_utc"))
        lt["laatste_tick_nl"] = to_nl(t).strftime("%H:%M:%S.") + f"{t.microsecond // 1000:03d}"
        lt["leeftijd_s"] = round((datetime.now(timezone.utc) - t).total_seconds(), 1)
        return lt
    except Exception:
        return None


def api_kantoor2(root: Path) -> dict:
    """KANTOOR 2 (FTMO, eigenaar 21-12): laatste momentopname van tools/kantoor2_monitor.py (alleen lezen)."""
    f = root / "data" / "k2" / "snapshot.json"
    if not f.exists():
        return {"verbonden": False, "fout": "nog geen gegevens van de FTMO-terminal (meekijker start binnen 1 minuut)"}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"verbonden": False, "fout": f"momentopname onleesbaar: {e}"}
    d["leeftijd_s"] = int(datetime.now(timezone.utc).timestamp() - f.stat().st_mtime)
    for x in d.get("gesloten", []) + d.get("posities", []) + d.get("instappen", []):
        try:
            x["tijd"] = fmt_nl(parse_utc(x["tijd_utc"]))[:16]
            x["nl_ts"] = nl_ts(parse_utc(x["tijd_utc"]))
        except Exception:
            pass
    return d


def api_kantoor3(root: Path) -> dict:
    """KANTOOR 3 (LIVE Fusion Markets, eigenaar 21-12 12:20): ALLEEN LEZEN — momentopname van tools/kantoor3_lezer.py.
    Er bestaat GEEN handel-endpoint voor kantoor 3."""
    f = root / "data" / "k3" / "snapshot.json"
    if not f.exists():
        return {"verbonden": False, "alleen_lezen": True, "fout": "nog geen gegevens van de Fusion-terminal (lezer start binnen 1 minuut)"}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"verbonden": False, "alleen_lezen": True, "fout": f"momentopname onleesbaar: {e}"}
    d["leeftijd_s"] = int(datetime.now(timezone.utc).timestamp() - f.stat().st_mtime)
    for x in d.get("gesloten", []) + d.get("posities", []) + d.get("orders", []) + d.get("notities", []) + d.get("saldo_punten", []) + d.get("stortingen", []):
        try:
            x["tijd"] = fmt_nl(parse_utc(x["tijd_utc"]))[:16]
            x["nl_ts"] = nl_ts(parse_utc(x["tijd_utc"]))
        except Exception:
            pass
    return d


def api_nieuws(db_path: Path, n: int = 25) -> list[dict]:
    if not db_path.exists():
        return []
    c = _db(db_path)
    try:
        rows = c.execute("SELECT time_utc, source, title, link, score FROM news ORDER BY time_utc DESC LIMIT ?",
                         (n,)).fetchall()
    finally:
        c.close()
    return [{"tijd": fmt_nl(parse_utc(t))[:16], "bron": src, "titel": ti, "link": li, "score": sc}
            for t, src, ti, li, sc in rows]


def api_botlog(db_path: Path, n: int = 60) -> list[dict]:
    if not db_path.exists():
        return []
    c = _db(db_path)
    try:
        rows = c.execute("SELECT ts_utc, level, kind, message FROM events WHERE kind != 'HEARTBEAT' "
                         "ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    finally:
        c.close()
    return [{"tijd": fmt_nl(parse_utc(t))[:16], "niveau": lv, "soort": k, "bericht": (m or "")[:300]}
            for t, lv, k, m in rows]


TP_STATE = ROOT / "data" / "tp_meldingen.json"


def tp_check(src, root: Path = ROOT, state_path: Path | None = None, push=None) -> list[dict]:
    """Nieuwe TP-treffers van beide kantoren → pushmelding + lijst voor de app. Eerste keer: bestaande alleen
    als 'gezien' markeren (geen stortvloed). Geeft de nieuwe treffers terug."""
    sp = state_path or TP_STATE
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = None
    hits = []
    try:
        hits += src.tp_deals() if hasattr(src, "tp_deals") else []
    except Exception:
        pass
    k2 = api_kantoor2(root)
    for x in k2.get("gesloten", []):
        if x.get("reden") == "TP":
            hits.append({"id": f"K2-{x.get('deal', x.get('ticket'))}", "kantoor": "K2", "side": x.get("side"),
                         "volume": x.get("volume"), "prijs": x.get("prijs"), "winst": x.get("winst"),
                         "tijd": (x.get("tijd") or "")[11:16]})
    if st is None:
        st = {"gezien": [h["id"] for h in hits], "lijst": []}
        sp.write_text(json.dumps(st), encoding="utf-8")
        return []
    seen = set(st.get("gezien", []))
    new = [h for h in hits if h["id"] not in seen]
    if not new:
        return []
    for h in new:
        h["valuta"] = "USD" if h["kantoor"] == "K2" else ""
        msg = {"title": f"💰 TP geraakt — kantoor {h['kantoor'][1]}",
               "body": f"{h['side']} {h['volume']} XAUUSD gesloten op het winstdoel {h['prijs']:.2f} · "
                       f"{h['winst']:+.2f} {h['valuta']}".strip(), "tag": h["id"], "url": "/m"}
        try:
            (push or __import__("core.webpush", fromlist=["send_async"]).send_async)(msg)
        except Exception:
            pass
    st["gezien"] = (st.get("gezien", []) + [h["id"] for h in new])[-500:]
    st["lijst"] = (st.get("lijst", []) + new)[-20:]
    sp.write_text(json.dumps(st), encoding="utf-8")
    return new


def tp_lijst(state_path: Path | None = None) -> list[dict]:
    try:
        return json.loads((state_path or TP_STATE).read_text(encoding="utf-8")).get("lijst", [])
    except (OSError, ValueError):
        return []


def _tp_loop(src, interval: float = 15.0):
    import time as _t
    while True:
        try:
            tp_check(src)
        except Exception:
            pass
        _t.sleep(interval)


def api_status(db_path: Path, src) -> dict:
    st = {"tijd": fmt_nl(datetime.now(timezone.utc)), "auto_trade": {"beschikbaar": False,
          "reden": "Aan/uit via Telegram (/auto). Handmatig handelen via de knoppen alleen op demo (engine controleert). AUTO_LIVE blijft technisch geblokkeerd."}}
    if db_path.exists():
        c = _db(db_path)
        try:
            row = c.execute("SELECT ts_utc, message FROM events WHERE kind='STATUS' ORDER BY id DESC LIMIT 1").fetchone()
            st["marktstatus"] = row[1].split("->")[-1] if row else "onbekend"
            hb = c.execute("SELECT MAX(ts_utc) FROM events").fetchone()[0]
            st["laatste_activiteit"] = fmt_nl(parse_utc(hb)) if hb else "—"
            rows = c.execute("SELECT ts_utc, action, reason, entry_ref, sl, tp FROM signals WHERE action IN "
                             "('BUY','SELL') ORDER BY ts_utc DESC LIMIT 10").fetchall()
            try:
                m15 = src.candles("M15", 2000)
            except Exception:
                m15 = []
            st["signalen"] = []
            for t, a, r, e, s_, p in rows:
                d = parse_utc(t)
                after = [x for x in m15 if x[0] >= d - timedelta(minutes=14)]
                st["signalen"].append({"tijd": fmt_nl(d), "nl_ts": nl_ts(d), "actie": a, "reden": r, "instap": e,
                                       "sl": s_, "tp": p, "afloop": signal_outcome(a, e, s_, p, after)})
            if _has(c, "s1_obs"):
                rs = [r[0] for r in c.execute("SELECT result_r FROM s1_obs WHERE result_r IS NOT NULL")]
                st["s1"] = (f"{len(rs)} meting{'en' if len(rs) != 1 else ''}, gem {sum(rs) / len(rs):+.3f} R"
                            if rs else "nog geen metingen")
            st["bot"] = bot_info(db_path, c)
            st["live_trend"] = live_trend(c)
            st["ai_notities"], st["ai_plan"] = ai_notes(c)
            st["meldingen"] = api_meldingen(c)
            try:
                row = c.execute("SELECT value FROM state WHERE key='arena_status'").fetchone()
                st["arena"] = json.loads(row[0]) if row else None
            except Exception:
                st["arena"] = None
            if _has(c, "g1_obs"):
                rs = [r[0] for r in c.execute("SELECT result_pct FROM g1_obs WHERE result_pct IS NOT NULL")]
                st["g1"] = (f"{len(rs)} weekend{'en' if len(rs) != 1 else ''}, gem {sum(rs) / len(rs):+.3f}%"
                            if rs else "nog geen metingen")
        finally:
            c.close()
    st["volgende"] = next_moments(datetime.now(timezone.utc))
    st["g1w3"] = next_g1w3(datetime.now(timezone.utc))
    try:
        st["dag"] = api_day(src)
        st["equity_curve"] = api_equity(src)
    except Exception:
        st["dag"], st["equity_curve"] = {}, []
    try:
        st["niveaus"] = api_levels(src)
    except Exception:
        st["niveaus"] = {}
    try:
        st["account"] = src.account()
        st["posities"] = src.positions()
        st["vandaag"] = src.today_result() if hasattr(src, "today_result") else None
    except Exception as e:  # MT5 even weg: dashboard blijft werken
        st["fout"] = f"MT5 niet bereikbaar: {e}"
    return st


# ---------------------------------------------------------------------------------------------- webserver
ONDERHOUD_MAX_UUR = 3          # vergeten vlag vervalt vanzelf
ONDERHOUD_HTML = """<!doctype html><html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="30">
<title>Claude Gold Bot — onderhoud</title><style>body{background:#0f1216;color:#e6e8eb;font-family:system-ui,sans-serif;
display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}div{max-width:420px;padding:28px;
text-align:center}h1{color:#d6a836;font-size:22px}p{color:#8b929c;line-height:1.5}</style></head><body><div>
<h1>🔧 Onderhoud</h1><p>De app wordt op dit moment bijgewerkt. Inloggen is tijdelijk niet mogelijk.</p>
<p>{reden}</p><p>Deze pagina ververst zichzelf; probeer het over een paar minuten opnieuw.</p></div></body></html>"""


def maintenance(data_dir: Path) -> dict | None:
    """Onderhoudsmodus (eigenaar 16-12-2026): bestand data/ONDERHOUD bestaat → app en inloggen geblokkeerd.
    Een vlag ouder dan ONDERHOUD_MAX_UUR telt niet meer (zodat een vergeten vlag de app niet blijvend blokkeert)."""
    f = data_dir / "ONDERHOUD"
    try:
        st = f.stat()
    except OSError:
        return None
    if datetime.now(timezone.utc).timestamp() - st.st_mtime > ONDERHOUD_MAX_UUR * 3600:
        return None
    try:
        info = json.loads(f.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        info = {}
    if not isinstance(info, dict) or info.get("aan") is False:     # {"aan": false} = onderhoud voorbij
        return None
    return info


def make_handler(src, db_path: Path, auth=None, owner_check=None):
    from tools.dashboard_auth import LOGIN_HTML, allowed_client
    html = (Path(__file__).with_name("dashboard.html")).read_text(encoding="utf-8")
    mobile = (Path(__file__).with_name("mobile.html")).read_text(encoding="utf-8")
    manifest = json.dumps({"name": "Claude Gold Bot", "short_name": "Gold Bot", "start_url": "/m", "display": "standalone",
                           "background_color": "#111317", "theme_color": "#111317",
                           "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]})
    icon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="110" '
            'fill="#111317"/><path d="M110 360 L200 250 L270 300 L400 150" stroke="#d4a72c" stroke-width="44" fill="none" '
            'stroke-linecap="round" stroke-linejoin="round"/><circle cx="400" cy="150" r="30" fill="#0aac23"/></svg>')
    feed = TickFeed(src) if hasattr(src, "tick") else None
    csp = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; style-src 'self' 'unsafe-inline'; "
           "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # stil
            pass

        def _headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", csp)

        def _send(self, code, body, ctype, extra=None):
            b = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self._headers()
            self.end_headers()
            self.wfile.write(b)

        def _stream_ticks(self, q):
            """Server-Sent Events: elke nieuwe koers direct naar de browser (eigenaar 15-12: 'elke tick').
            Na max. 5 minuten sluiten; de browser verbindt vanzelf opnieuw."""
            import time
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("X-Accel-Buffering", "no")
            self._headers()
            self.end_headers()
            seen, end = -1, time.time() + float(q.get("max_s", 300))
            try:
                self.wfile.write(b"retry: 1000\n\n")
                while time.time() < end:
                    seq, last = feed.wait(seen, 10.0)
                    if seq != seen and last:
                        seen = seq
                        self.wfile.write(f"data: {json.dumps(last)}\n\n".encode())
                    else:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            return None

        def _ip(self) -> str:
            """Echt adres van de bezoeker. Via Tailscale Serve (https) komt elk verzoek binnen vanaf 127.0.0.1 met
            X-Forwarded-For = het Tailscale-adres van het apparaat → dat adres telt (inloggen + alleen eigen apparaten)."""
            ip = self.client_address[0]
            if ip in ("127.0.0.1", "::1"):
                fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if fwd:
                    return fwd
                if self.headers.get("Tailscale-User-Login"):
                    return "0.0.0.0"                  # via de proxy maar zonder adres: nooit als 'deze pc' behandelen
            return ip

        def _cookie(self):
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "cgb_sessie":
                    return v
            return None

        def _maintenance(self, path, q) -> bool:
            """True = onderhoud: antwoord is al gestuurd. Alleen de pc zelf (127.0.0.1) mag met ?beheer=1 door."""
            info = maintenance(db_path.parent)
            if info is None:
                return False
            if self._ip() in ("127.0.0.1", "::1") and (q.get("beheer") == "1"
                                                                   or "beheer=1" in (self.headers.get("Referer") or "")):
                return False
            if path.startswith("/api/") or path == "/login":
                self._send(503, json.dumps({"onderhoud": True, "reden": info.get("reden", "")}), "application/json")
            else:
                reden = str(info.get("reden", "")).replace("<", "&lt;")[:200]
                self._send(503, ONDERHOUD_HTML.replace("{reden}", reden), "text/html; charset=utf-8")
            return True

        def _gate(self, path) -> bool:
            """True = doorgaan. Anders is er al een antwoord gestuurd."""
            ip = self._ip()
            if not allowed_client(ip, owner_check):
                self._send(403, "geen toegang", "text/plain")
                return False
            if auth is None or not auth.needs_login(ip) or auth.session_ok(self._cookie()) \
                    or path in ("/manifest.json", "/icon.svg", "/sw.js"):
                return True
            if path in ("/", "/m"):
                self._send(200, LOGIN_HTML.replace("{msg}", ""), "text/html; charset=utf-8")
            else:
                self._send(401, "inloggen vereist", "text/plain")
            return False

        def do_POST(self):
            u = urlparse(self.path)
            ip = self._ip()
            if self._maintenance(u.path, {}):
                return None
            if u.path == "/api/handel":
                # Handmatig handelen (eigenaar 16-12-2026 18:31). Alleen ingelogd + eigen apparaat + eigen kopregel
                # X-CGB (een andere website kan die niet meesturen). Het dashboard voert NIETS uit: het legt een verzoek
                # neer dat de engine met vaste controles (alleen demo, lot-plafond, verplichte SL) wel of niet uitvoert.
                if not allowed_client(ip, owner_check) or not (auth is None or not auth.needs_login(ip)
                                                               or auth.session_ok(self._cookie())):
                    return self._send(401, "inloggen vereist", "text/plain")
                if self.headers.get("X-CGB") != "1":
                    return self._send(403, "ontbrekende kopregel", "text/plain")
                n = min(int(self.headers.get("Content-Length") or 0), 2048)
                try:
                    req = json.loads(self.rfile.read(n).decode("utf-8", "ignore") or "{}")
                except ValueError:
                    req = {}
                rid = handel_verzoek(db_path.parent, req)
                if not rid:
                    return self._send(400, json.dumps({"ok": False, "fout": "ongeldig verzoek"}), "application/json")
                return self._send(200, json.dumps({"ok": True, "id": rid}), "application/json")
            if u.path in ("/api/push/abonneer", "/api/push/test"):
                # Enige 'schrijf'-actie: een telefoon meldt zich aan voor meldingen (geen handelsrechten).
                if not allowed_client(ip, owner_check) or not (auth is None or not auth.needs_login(ip)
                                                               or auth.session_ok(self._cookie())):
                    return self._send(401, "inloggen vereist", "text/plain")
                from core import webpush
                if not webpush.available():
                    return self._send(503, json.dumps({"ok": False, "fout": "pakket cryptography ontbreekt op de pc"}),
                                      "application/json")
                if u.path == "/api/push/test":
                    codes = webpush.send_all({"title": "🔔 Testmelding Claude Gold Bot",
                                              "body": "Meldingen op je vergrendelde scherm werken.", "url": "/m"})
                    return self._send(200, json.dumps({"ok": bool(codes) and all(200 <= c < 300 for c in codes),
                                                       "antwoorden": codes}), "application/json")
                n = min(int(self.headers.get("Content-Length") or 0), 4096)
                try:
                    sub = json.loads(self.rfile.read(n).decode("utf-8", "ignore") or "{}")
                except ValueError:
                    sub = {}
                ok = webpush.add_sub(sub)
                return self._send(200 if ok else 400, json.dumps({"ok": ok}), "application/json")
            if u.path != "/login" or auth is None or not allowed_client(ip, owner_check):
                return self._send(405, "alleen lezen", "text/plain")       # er bestaat GEEN schrijf-endpoint
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            pw = parse_qs(self.rfile.read(n).decode("utf-8", "ignore")).get("pw", [""])[0]
            tok = auth.login(ip, pw)
            if not tok:
                msg = "Te veel pogingen: 15 minuten geblokkeerd." if auth.locked(ip) else "Onjuist wachtwoord."
                return self._send(401, LOGIN_HTML.replace("{msg}", msg), "text/html; charset=utf-8")
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", f"cgb_sessie={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200")
            self.send_header("Content-Length", "0")
            self._headers()
            self.end_headers()

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            tf = q.get("tf", "M15") if q.get("tf") in TFS else "M15"
            if self._maintenance(u.path, q):
                return None
            if not self._gate(u.path):
                return None
            try:
                if u.path == "/logout":
                    if auth:
                        auth.sessions.pop(self._cookie() or "", None)
                    return self._send(303, "", "text/plain", {"Location": "/", "Set-Cookie": "cgb_sessie=; Max-Age=0; Path=/"})
                if u.path == "/manifest.json":
                    return self._send(200, manifest, "application/manifest+json")
                if u.path == "/sw.js":
                    return self._send(200, (Path(__file__).resolve().parent / "sw.js").read_text(encoding="utf-8"),
                                      "application/javascript", {"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})
                if u.path == "/api/handel/resultaat":
                    return self._send(200, json.dumps(handel_resultaat(db_path.parent, q.get("id", ""))), "application/json")
                if u.path == "/api/push/sleutel":
                    from core import webpush
                    ok = webpush.available()
                    return self._send(200, json.dumps({"beschikbaar": ok, "public": webpush.keys()["public"] if ok else None,
                                                       "abonnementen": len(webpush.load_subs())}), "application/json")
                if u.path == "/icon.svg":
                    return self._send(200, icon, "image/svg+xml")
                if u.path == "/m":
                    return self._send(200, mobile, "text/html; charset=utf-8")
                if u.path == "/":
                    ua = (self.headers.get("User-Agent") or "").lower()
                    # Eigenaar 21-12-2026: één app voor telefoon én pc (kantoor 1 + 2, 4 tabbladen); oude desktop via ?oud=1
                    phone = q.get("oud") != "1"
                    page = "mobile.html" if phone else "dashboard.html"   # per verzoek lezen: updates zonder herstart
                    try:
                        body = Path(__file__).with_name(page).read_text(encoding="utf-8")
                    except OSError:
                        body = mobile if phone else html
                    return self._send(200, body, "text/html; charset=utf-8")
                if u.path == "/api/candles":
                    cs = api_candles(src, tf, min(int(q.get("n", 400)), 2000))
                    return self._send(200, json.dumps({"candles": cs, "sessies": session_strip(cs)}),
                                      "application/json")
                if u.path == "/api/markers":
                    return self._send(200, json.dumps(api_markers(db_path, tf, None) + api_journal(db_path, tf)),
                                      "application/json")
                if u.path == "/static/handel.js":
                    return self._send(200, (Path(__file__).resolve().parent / "handel.js").read_text(encoding="utf-8"),
                                      "application/javascript")
                if u.path == "/static/meldingen.js":
                    return self._send(200, (Path(__file__).resolve().parent / "meldingen.js").read_text(encoding="utf-8"),
                                      "application/javascript")
                if u.path == "/static/lwc.js" and LWC_LOCAL.exists():
                    b = LWC_LOCAL.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript")
                    self.send_header("Content-Length", str(len(b)))
                    self._headers()
                    self.end_headers()
                    self.wfile.write(b)
                    return None
                if u.path == "/api/resultaat":
                    return self._send(200, json.dumps(api_resultaat(src, q.get("f", "alles"))), "application/json")
                if u.path == "/api/fabriek":
                    return self._send(200, json.dumps(api_fabriek(Path(__file__).resolve().parents[1])),
                                      "application/json")
                if u.path == "/api/ticks" and feed is not None:
                    return self._stream_ticks(q)
                if u.path == "/api/kantoor3":                     # LIVE · alleen lezen
                    return self._send(200, json.dumps(api_kantoor3(Path(__file__).resolve().parents[1]), default=str),
                                      "application/json")
                if u.path == "/api/kantoor2":
                    return self._send(200, json.dumps(api_kantoor2(Path(__file__).resolve().parents[1]), default=str),
                                      "application/json")
                if u.path == "/api/nieuws":
                    return self._send(200, json.dumps(api_nieuws(db_path)), "application/json")
                if u.path == "/api/versie":         # app herlaadt zichzelf na een update (eigenaar 21-12)
                    here = Path(__file__).resolve().parent
                    v = max((here / f).stat().st_mtime for f in ("mobile.html", "meldingen.js", "handel.js"))
                    return self._send(200, json.dumps({"versie": int(v)}), "application/json")
                if u.path == "/api/tp":
                    return self._send(200, json.dumps(tp_lijst()), "application/json")
                if u.path == "/api/botlog":
                    return self._send(200, json.dumps(api_botlog(db_path)), "application/json")
                if u.path == "/api/status":
                    return self._send(200, json.dumps(api_status(db_path, src), default=str), "application/json")
                return self._send(404, "niet gevonden", "text/plain")
            except Exception as e:
                return self._send(500, json.dumps({"fout": repr(e)}), "application/json")

    return H


def source_args(cfg: dict) -> tuple[str, int]:
    """Symbool + magic uit de instellingen (staan onder "broker"; fout 14-12: cfg["symbol"] → dashboard startte niet)."""
    b = cfg.get("broker", {})
    return b.get("symbol", cfg.get("symbol", "XAUUSD")), int(b.get("magic_number", cfg.get("magic_number", 0)))


def main() -> int:
    from core.config import load_config
    from tools.dashboard_auth import Auth
    cfg = load_config()
    dc = cfg.get("dashboard", {})
    port = int(dc.get("port", PORT))
    remote = bool(dc.get("remote", False))
    pw_hash = cfg["secrets"].get("DASHBOARD_PASSWORD_HASH")
    if remote and not pw_hash:
        print("Telefoontoegang staat aan, maar er is nog geen wachtwoord. Start eerst DASHBOARD_WACHTWOORD.bat.")
        remote = False
    # Eén dashboard tegelijk (fout 21-12: app + waakhond startten er 6 tegelijk → MT5-koppeling liep vast,
    # en Windows liet ze allemaal op dezelfde poort luisteren).
    from core.lock import SingleInstance
    guard = SingleInstance(ROOT / "data" / "dashboard.lock")
    if not guard.acquire():
        print("Dashboard draait al (ander proces) — deze start stopt.", flush=True)
        return 0
    ensure_library()
    print("MT5 koppelen (kantoor 1, Pepperstone)…", flush=True)
    src = MT5Source(*source_args(cfg), terminal_path=cfg.get("broker", {}).get("terminal_path"))
    print("MT5 gekoppeld.", flush=True)
    auth = Auth(pw_hash) if pw_hash else None
    bind = "0.0.0.0" if remote else HOST
    owner = None
    if remote and dc.get("alleen_eigen_account", True):
        from tools.dashboard_auth import TailscaleOwner
        owner = TailscaleOwner()          # deelnemers (gedeelde pc voor de hub) komen niet in het dashboard
    class Srv(ThreadingHTTPServer):
        allow_reuse_address = False          # Windows: anders kunnen meerdere processen op dezelfde poort luisteren
        daemon_threads = True
    srv = Srv((bind, port), make_handler(src, ROOT / "data" / "bot.sqlite", auth, owner))
    url = f"http://{HOST}:{port}"
    print(f"Dashboard draait op {url} (alleen lezen). Sluit dit venster om te stoppen.", flush=True)
    if remote:
        print(f"Telefoon: via Tailscale op http://<Tailscale-naam-van-deze-pc>:{port} (wachtwoord vereist). "
              "Andere adressen worden geweigerd.")
    if "--geen-browser" not in sys.argv:       # de starter (Claude Gold Bot.exe) opent zelf de browser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    threading.Thread(target=_reload_on_change, args=(srv,), daemon=True).start()
    threading.Thread(target=_tp_loop, args=(src,), daemon=True).start()     # 💰 TP-meldingen (eigenaar 21-12)
    srv.serve_forever()
    return 0


def _reload_on_change(srv, interval: float = 10.0, sleep=None) -> bool:
    """Code van het dashboard bijgewerkt (uitrol)? Netjes stoppen; de app (binnen 10 s) of de waakhond (binnen 1 min)
    start het opnieuw met de nieuwe code. Zo is na een update geen handwerk nodig."""
    import time as _t
    sleep = sleep or _t.sleep
    watch = [Path(__file__), Path(__file__).with_name("dashboard_auth.py"), ROOT / "core" / "timeutil.py"]
    def stamp():
        return [p.stat().st_mtime if p.exists() else 0 for p in watch]
    start = stamp()
    while True:
        sleep(interval)
        if stamp() != start:
            print("Dashboardcode bijgewerkt — herstart.", flush=True)
            srv.shutdown()
            return True


if __name__ == "__main__":
    sys.exit(main())
