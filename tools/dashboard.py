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

    def __init__(self, symbol: str, magic: int):
        import MetaTrader5 as mt5  # alleen op de pc beschikbaar
        self.mt5, self.symbol, self.magic = mt5, symbol, magic
        self.lock = threading.Lock()
        if not mt5.initialize():
            raise RuntimeError(f"MT5 niet bereikbaar: {mt5.last_error()}")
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

    def positions(self):
        with self.lock:
            ps = self.mt5.positions_get(symbol=self.symbol) or []
        return [{"ticket": p.ticket, "side": "BUY" if p.type == 0 else "SELL", "volume": p.volume,
                 "open": p.price_open, "sl": p.sl, "tp": p.tp, "profit": p.profit,
                 "bot": p.magic == self.magic} for p in ps]

    def account(self):
        with self.lock:
            a = self.mt5.account_info()
            t = self.mt5.symbol_info_tick(self.symbol)
        acc = {"equity": a.equity, "balance": a.balance, "currency": a.currency,
               "demo": a.trade_mode == 0} if a else {}
        if t:
            acc.update({"bid": t.bid, "ask": t.ask})
        return acc


class StaticSource:
    """Voor tests/droogdraai: vaste candles (UTC) en geen posities."""

    def __init__(self, candles_by_tf: dict, positions=None, account=None):
        self.c, self.p, self.a = candles_by_tf, positions or [], account or {}

    def candles(self, tf, n):
        return self.c.get(tf, [])[-n:]

    def positions(self):
        return self.p

    def account(self):
        return self.a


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
        if _has(c, "orders"):
            for ts, side, price, status in c.execute(
                    "SELECT ts_utc, side, price, status FROM orders WHERE ts_utc>=?", (since,)):
                add(ts, "order", f"ORDER {side} {price or 0:.2f} ({status})", "belowBar" if side == "BUY" else "aboveBar",
                    "arrowUp" if side == "BUY" else "arrowDown", "#f2a600")
    finally:
        c.close()
    out.sort(key=lambda m: m["time"])
    return out


def api_status(db_path: Path, src) -> dict:
    st = {"tijd": fmt_nl(datetime.now(timezone.utc)), "auto_trade": {"beschikbaar": False,
          "reden": "Geblokkeerd: nog geen strategie met aangetoonde voorsprong. Wordt alleen vrijgegeven na bewijs + akkoord "
                   "eigenaar (AUTO_DEMO); AUTO_LIVE blijft technisch geblokkeerd."}}
    if db_path.exists():
        c = _db(db_path)
        try:
            row = c.execute("SELECT ts_utc, message FROM events WHERE kind='STATUS' ORDER BY id DESC LIMIT 1").fetchone()
            st["marktstatus"] = row[1].split("->")[-1] if row else "onbekend"
            hb = c.execute("SELECT MAX(ts_utc) FROM events").fetchone()[0]
            st["laatste_activiteit"] = fmt_nl(parse_utc(hb)) if hb else "—"
            st["signalen"] = [{"tijd": fmt_nl(parse_utc(t)), "actie": a, "reden": r, "instap": e, "sl": s, "tp": p}
                              for t, a, r, e, s, p in c.execute(
                                  "SELECT ts_utc, action, reason, entry_ref, sl, tp FROM signals WHERE action IN "
                                  "('BUY','SELL') ORDER BY ts_utc DESC LIMIT 10")]
            if _has(c, "s1_obs"):
                rs = [r[0] for r in c.execute("SELECT result_r FROM s1_obs WHERE result_r IS NOT NULL")]
                st["s1"] = f"{len(rs)} metingen, gem {sum(rs) / len(rs):+.3f} R" if rs else "nog geen metingen"
            if _has(c, "g1_obs"):
                rs = [r[0] for r in c.execute("SELECT result_pct FROM g1_obs WHERE result_pct IS NOT NULL")]
                st["g1"] = f"{len(rs)} weekenden, gem {sum(rs) / len(rs):+.3f}%" if rs else "nog geen metingen"
        finally:
            c.close()
    try:
        st["account"] = src.account()
        st["posities"] = src.positions()
    except Exception as e:  # MT5 even weg: dashboard blijft werken
        st["fout"] = f"MT5 niet bereikbaar: {e}"
    return st


# ---------------------------------------------------------------------------------------------- webserver
def make_handler(src, db_path: Path):
    html = (Path(__file__).with_name("dashboard.html")).read_text(encoding="utf-8")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # stil
            pass

        def _send(self, code, body, ctype):
            b = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            tf = q.get("tf", "M15") if q.get("tf") in TFS else "M15"
            try:
                if u.path == "/":
                    return self._send(200, html, "text/html; charset=utf-8")
                if u.path == "/api/candles":
                    return self._send(200, json.dumps(api_candles(src, tf, min(int(q.get("n", 400)), 2000))),
                                      "application/json")
                if u.path == "/api/markers":
                    return self._send(200, json.dumps(api_markers(db_path, tf, None)), "application/json")
                if u.path == "/api/status":
                    return self._send(200, json.dumps(api_status(db_path, src), default=str), "application/json")
                return self._send(404, "niet gevonden", "text/plain")
            except Exception as e:
                return self._send(500, json.dumps({"fout": repr(e)}), "application/json")

        def do_POST(self):  # er bestaat bewust GEEN schrijf-endpoint
            self._send(405, "alleen lezen", "text/plain")

    return H


def main() -> int:
    from core.config import load_config
    cfg = load_config()
    src = MT5Source(cfg["symbol"], cfg["magic_number"])
    srv = ThreadingHTTPServer((HOST, PORT), make_handler(src, ROOT / "data" / "bot.sqlite"))
    url = f"http://{HOST}:{PORT}"
    print(f"Dashboard draait op {url} (alleen lezen). Sluit dit venster om te stoppen.")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
