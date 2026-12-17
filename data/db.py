"""SQLite-opslag. Alle tijden als ISO 8601 UTC-strings."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from core.timeutil import iso, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS events  (id INTEGER PRIMARY KEY, ts_utc TEXT, level TEXT, kind TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY, ts_utc TEXT, candle_utc TEXT, action TEXT,
    reason TEXT, entry_ref REAL, sl REAL, tp REAL, mode TEXT, meta TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS orders  (client_id TEXT PRIMARY KEY, ts_utc TEXT, side TEXT, volume REAL,
    sl REAL, tp REAL, status TEXT, ticket INTEGER, price REAL, retcode INTEGER, detail TEXT);
CREATE TABLE IF NOT EXISTS trades  (ticket INTEGER PRIMARY KEY, side TEXT, volume REAL, price_open REAL,
    price_close REAL, profit REAL, commission REAL, swap REAL, close_utc TEXT, close_reason TEXT);
CREATE TABLE IF NOT EXISTS news    (key TEXT PRIMARY KEY, time_utc TEXT, source TEXT, title TEXT, link TEXT, score REAL);
CREATE TABLE IF NOT EXISTS state   (key TEXT PRIMARY KEY, value TEXT);
"""

# Orderafhandeling meetbaar maken (migratie: kolommen toevoegen als ze ontbreken, bestaande rijen blijven staan).
# req_price = tick-koers bij versturen · filled_price/filled_volume = uitvoering volgens broker ·
# slippage_usd = filled - req in USD per eenheid (koerspunten), met teken tegen de trader (positief = slechter) ·
# order_ticket = orderticket uit het brokerantwoord (voor matching zonder comment) · category = DONE/PARTIAL/REQUOTE/...
ORDER_COLS = {"req_price": "REAL", "filled_price": "REAL", "filled_volume": "REAL", "slippage_usd": "REAL",
              "order_ticket": "INTEGER", "category": "TEXT"}


def ensure_order_cols(conn) -> None:
    have = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
    for col, typ in ORDER_COLS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE orders ADD COLUMN {col} {typ}")
    conn.commit()


class _Result:
    """Volledig opgehaald queryresultaat (cursor-achtig): veilig te lezen buiten het slot."""

    def __init__(self, rows, lastrowid, rowcount, description):
        self._rows, self._i = rows, 0
        self.lastrowid, self.rowcount, self.description = lastrowid, rowcount, description

    def fetchone(self):
        if self._i >= len(self._rows):
            return None
        self._i += 1
        return self._rows[self._i - 1]

    def fetchall(self):
        out, self._i = self._rows[self._i:], len(self._rows)
        return out

    def fetchmany(self, size=1):
        out = self._rows[self._i:self._i + size]
        self._i += len(out)
        return out

    def __iter__(self):
        return iter(self.fetchall())


class SafeConnection:
    """Eén SQLite-verbinding gedeeld door hoofdlus, AI-thread, Telegram en nieuws. sqlite3 hergebruikt voorbereide
    queries per verbinding: twee threads die TEGELIJK dezelfde query lezen kunnen elkaars resultaat verstoren (gezien op
    de pc 15-12 13:47Z: werkboekregels kwamen terug als None → AI-leerlus viel om). Daarom: elke query + het ophalen van
    de rijen gebeurt onder één slot, en het resultaat wordt volledig opgehaald teruggegeven."""

    def __init__(self, raw: sqlite3.Connection):
        self._raw, self.lock = raw, threading.RLock()

    def execute(self, sql, args=()):
        with self.lock:
            cur = self._raw.execute(sql, args)
            rows = cur.fetchall() if cur.description is not None else []
            return _Result(rows, cur.lastrowid, cur.rowcount, cur.description)

    def executemany(self, sql, seq):
        with self.lock:
            cur = self._raw.executemany(sql, seq)
            return _Result([], cur.lastrowid, cur.rowcount, None)

    def executescript(self, script):
        with self.lock:
            return self._raw.executescript(script)

    def commit(self):
        with self.lock:
            self._raw.commit()

    def close(self):
        with self.lock:
            self._raw.close()

    def backup(self, target, **kw):
        with self.lock:
            self._raw.backup(target, **kw)

    def cursor(self):
        return self._raw.cursor()            # alleen voor externe bibliotheken (pandas); niet in de bot gebruikt

    def __getattr__(self, name):
        return getattr(self._raw, name)


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = SafeConnection(sqlite3.connect(path, check_same_thread=False, timeout=15))
        try:   # WAL: bot, dashboard, app, waakhond en verzender lezen tegelijk zonder elkaar te blokkeren
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA busy_timeout=15000")
        except sqlite3.DatabaseError:
            pass
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        ensure_order_cols(self.conn)

    def _x(self, sql: str, args: tuple = ()):
        with self.conn.lock:                     # schrijven + vastleggen als één geheel
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def event(self, level: str, kind: str, message: str) -> None:
        self._x("INSERT INTO events(ts_utc,level,kind,message) VALUES(?,?,?,?)",
                (iso(utc_now()), level, kind, message))

    def signal(self, sig, mode: str, outcome: str) -> None:
        self._x("INSERT INTO signals(ts_utc,candle_utc,action,reason,entry_ref,sl,tp,mode,meta,outcome)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (iso(utc_now()), iso(sig.candle_utc) if sig.candle_utc else None, sig.action,
                 sig.reason, sig.entry_ref, sig.sl, sig.tp, mode, json.dumps(sig.meta), outcome))

    def order_intent(self, client_id: str, side: str, volume: float, sl: float, tp: float) -> None:
        self._x("INSERT INTO orders(client_id,ts_utc,side,volume,sl,tp,status) VALUES(?,?,?,?,?,?,'PENDING')",
                (client_id, iso(utc_now()), side, volume, sl, tp))

    def order_update(self, client_id: str, status: str, ticket=None, price=None, retcode=None,
                     detail: str = "", *, req_price=None, filled_price=None, filled_volume=None,
                     slippage_usd=None, order_ticket=None, category=None) -> None:
        """Meetkolommen worden alleen overschreven als er een nieuwe waarde is (COALESCE): een latere
        statuswijziging (bijv. verificatie na time-out) wist de gemeten uitvoering niet."""
        self._x("UPDATE orders SET status=?,ticket=?,price=?,retcode=?,detail=?,"
                "req_price=COALESCE(?,req_price),filled_price=COALESCE(?,filled_price),"
                "filled_volume=COALESCE(?,filled_volume),slippage_usd=COALESCE(?,slippage_usd),"
                "order_ticket=COALESCE(?,order_ticket),category=COALESCE(?,category) WHERE client_id=?",
                (status, ticket, price, retcode, detail, req_price, filled_price, filled_volume, slippage_usd,
                 order_ticket, category, client_id))

    def pending_orders_with_ts(self) -> list[tuple[str, str]]:
        return list(self._x("SELECT client_id, ts_utc FROM orders WHERE status IN ('PENDING','UNKNOWN')"))

    def pending_orders(self) -> list[tuple]:
        """(client_id, ts_utc, order_ticket, side, req_price) van orders met status PENDING/UNKNOWN."""
        return list(self._x("SELECT client_id, ts_utc, order_ticket, side, req_price FROM orders "
                            "WHERE status IN ('PENDING','UNKNOWN')"))

    def trade(self, t) -> None:
        self._x("INSERT OR REPLACE INTO trades VALUES(?,?,?,?,?,?,?,?,?,?)",
                (t.ticket, t.side, t.volume, t.price_open, t.price_close, t.profit, t.commission,
                 t.swap, iso(t.close_utc), t.close_reason))

    def trades(self) -> list[tuple]:
        return list(self._x("SELECT ticket,side,volume,profit,commission,swap,close_utc FROM trades ORDER BY close_utc"))

    def trades_on(self, day_prefix: str, exclude_ai: bool = False) -> int:
        q = "SELECT COUNT(*) FROM orders WHERE status='FILLED' AND ts_utc LIKE ?"
        if exclude_ai:
            q += " AND client_id NOT LIKE 'CGB-AI-%' AND client_id NOT LIKE 'CGB-AIB-%'"
        return self._x(q, (day_prefix + "%",)).fetchone()[0]

    def news(self, headlines) -> int:
        n = 0
        for h in headlines:
            cur = self._x("INSERT OR IGNORE INTO news VALUES(?,?,?,?,?,?)",
                          (h.title.lower()[:120], iso(h.time_utc), h.source, h.title, h.link, h.score))
            n += cur.rowcount
        return n

    def backup(self, dest: Path) -> None:
        """Consistente kopie via de SQLite-backup-API (veilig terwijl de bot draait)."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        out = sqlite3.connect(tmp)
        try:
            self.conn.backup(out)
        finally:
            out.close()
        tmp.replace(dest)

    def week_summary(self, since_iso: str) -> dict:
        """Tellingen sinds een UTC-tijdstip, voor het weekrapport."""
        q = lambda sql: list(self._x(sql, (since_iso,)))  # noqa: E731
        return {
            "events": dict(q("SELECT level, COUNT(*) FROM events WHERE ts_utc>=? GROUP BY level")),
            "kinds": dict(q("SELECT kind, COUNT(*) FROM events WHERE ts_utc>=? AND level IN ('ERROR','WARNING','CRITICAL') GROUP BY kind")),
            "signals": q("SELECT action, outcome FROM signals WHERE ts_utc>=?"),
            "trades": [r[0] for r in q("SELECT profit+commission+swap FROM trades WHERE close_utc>=?")],
            "news": q("SELECT COUNT(*) FROM news WHERE time_utc>=?")[0][0],
        }

    def get(self, key: str, default=None):
        row = self._x("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key: str, value) -> None:
        self._x("INSERT OR REPLACE INTO state(key,value) VALUES(?,?)", (key, json.dumps(value)))
