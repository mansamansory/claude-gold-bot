"""Openbare BTC-EUR-koersdata van Bitvavo (Nederlandse beurs). GEEN account, GEEN sleutels, GEEN orders.

Endpoint (openbaar): GET https://api.bitvavo.com/v2/{markt}/candles?interval=..&limit=..&end=..
- max 1440 candles per aanvraag, nieuwste eerst; start/end in Unix-milliseconden.
- Openbare limiet: gewicht 1 per aanvraag; we wachten 0,25 s tussen aanvragen.
Alleen stdlib (urllib), zoals de rest van de bot.
"""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.bitvavo.com/v2"
INTERVAL_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


def parse(rows) -> list[tuple[int, float, float, float, float, float]]:
    """Accepteert zowel lijsten [ts,o,h,l,c,v] als objecten {timestamp,open,...}. Geeft oplopend gesorteerd terug."""
    out = []
    for r in rows:
        if isinstance(r, dict):
            ts, o, h, l, c, v = (r["timestamp"], r["open"], r["high"], r["low"], r["close"], r.get("volume", 0))
        else:
            ts, o, h, l, c, v = r[:6]
        out.append((int(ts), float(o), float(h), float(l), float(c), float(v)))
    return sorted(set(out))


def fetch(market: str, interval: str, end_ms: int | None = None, limit: int = 1440, opener=urllib.request.urlopen):
    q = f"interval={interval}&limit={limit}" + (f"&end={end_ms}" if end_ms else "")
    req = urllib.request.Request(f"{BASE}/{market}/candles?{q}", headers={"User-Agent": "ClaudeGoldBot/1.0 (onderzoek)"})
    with opener(req, timeout=20) as r:
        data = json.loads(r.read().decode())
    if isinstance(data, dict) and "error" in data:
        raise RuntimeError(f"Bitvavo: {data}")
    return parse(data)


def history(market: str, interval: str, since: datetime, fetcher=fetch, pause: float = 0.25, verbose=True):
    """Pagineert terug in de tijd tot `since` of tot er geen data meer komt."""
    step = INTERVAL_MS[interval]
    since_ms = int(since.timestamp() * 1000)
    end = (int(time.time() * 1000) // step) * step
    found: dict[int, tuple] = {}
    while end > since_ms:
        rows = fetcher(market, interval, end)
        new = [r for r in rows if r[0] not in found]
        if not new:
            break
        for r in new:
            found[r[0]] = r
        oldest = min(r[0] for r in rows)
        if verbose:
            print(f"{interval}: tot {datetime.fromtimestamp(oldest / 1000, timezone.utc):%Y-%m-%d %H:%M} — {len(found)} candles")
        end = oldest  # end = begin van de oudste candle (= einde van de candle ervoor)
        if pause:
            time.sleep(pause)
    return [found[k] for k in sorted(found) if k >= since_ms]
