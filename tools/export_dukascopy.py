"""Download gratis minuutdata (M1, bid) van de openbare Dukascopy-datafeed naar data/dukascopy_<SYMBOOL>_M1_<jaar>.csv.

Geen account, geen sleutels, geen broker, geen orders. Raakt de bot niet aan. Start: EXPORT_DUKASCOPY.bat
(of: python tools\\export_dukascopy.py XAUUSD XAGUSD --van 2004 --tot 2026)

Werking: per handelsdag één bestand BID_candles_min_1.bi5 (LZMA), records van 24 bytes:
tijd (s sinds 00:00 UTC), open, close, low, high (uint32, × 1/deler), volume (float32), big-endian.
Kan onderbroken en opnieuw gestart worden: jaren die al compleet zijn worden overgeslagen,
het lopende jaar wordt hervat vanaf de laatste opgeslagen dag. Kolommen zoals onze MT5-export:
open_utc,open,high,low,close,tick_volume (tijd in UTC).
"""
from __future__ import annotations

import argparse
import csv
import lzma
import struct
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

URL = "https://datafeed.dukascopy.com/datafeed/{sym}/{y:04d}/{m:02d}/{d:02d}/BID_candles_min_1.bi5"
DIVISOR = {"XAUUSD": 1000.0, "XAGUSD": 1000.0}
PLAUSIBLE = {"XAUUSD": (200.0, 20000.0), "XAGUSD": (2.0, 500.0)}
REC = struct.Struct(">IIIIIf")


def url_for(sym: str, day: date) -> str:
    return URL.format(sym=sym, y=day.year, m=day.month - 1, d=day.day)   # maand is 0-gebaseerd bij Dukascopy


def parse(raw: bytes, day: date, divisor: float) -> list[tuple]:
    """Ontleedt een (gedecomprimeerd of LZMA) dagbestand → [(utc_iso, o, h, l, c, vol)]."""
    if not raw:
        return []
    try:
        data = lzma.decompress(raw)
    except lzma.LZMAError:
        data = raw
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    out = []
    for i in range(len(data) // REC.size):
        t, o, c, lo, hi, v = REC.unpack_from(data, i * REC.size)
        if v <= 0:            # Dukascopy vult niet-handelsminuten met volume 0 → overslaan
            continue
        ts = (start + timedelta(seconds=t)).isoformat()
        out.append((ts, o / divisor, hi / divisor, lo / divisor, c / divisor, round(v, 4)))
    return out


def fetch(url: str, tries: int = 4) -> bytes:
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (claude-gold-bot research)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            time.sleep(2 * (k + 1))
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(2 * (k + 1))
    raise RuntimeError(f"download mislukt na {tries} pogingen: {url}")


def days(y: int, until: date):
    d = date(y, 1, 1)
    while d.year == y and d <= until:
        if d.weekday() != 5:          # zaterdag is altijd leeg
            yield d
        d += timedelta(days=1)


def export_year(sym: str, y: int, folder: Path, until: date, fetcher=fetch, pause: float = 0.05) -> Path:
    path = folder / f"dukascopy_{sym}_M1_{y}.csv"
    done = folder / f".dukascopy_{sym}_{y}.klaar"
    if done.exists():
        print(f"{sym} {y}: al compleet, overgeslagen")
        return path
    last = None
    if path.exists():
        with path.open(encoding="utf-8") as f:
            rows = f.read().strip().splitlines()
        if len(rows) > 1:
            last = date.fromisoformat(rows[-1][:10])
    lo, hi = PLAUSIBLE[sym]
    new = not path.exists()
    n = bad = 0
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["open_utc", "open", "high", "low", "close", "tick_volume"])
        for d in days(y, until):
            if last and d <= last:
                continue
            rows = parse(fetcher(url_for(sym, d)), d, DIVISOR[sym])
            if rows and not (lo <= rows[0][4] <= hi):
                bad += 1
                print(f"  LET OP {sym} {d}: prijs {rows[0][4]} buiten verwacht bereik, dag overgeslagen")
                continue
            w.writerows(rows)
            n += len(rows)
            if d.day == 1:
                print(f"  {sym} {d:%Y-%m}: bezig…", flush=True)
            time.sleep(pause)
    if until >= date(y, 12, 31):
        done.write_text(datetime.now(timezone.utc).isoformat())
    print(f"{sym} {y}: {n} minuten toegevoegd{f', {bad} dagen afgekeurd' if bad else ''} → {path.name}")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("symbolen", nargs="*", default=["XAUUSD", "XAGUSD"])
    ap.add_argument("--van", type=int, default=2004)
    ap.add_argument("--tot", type=int, default=datetime.now(timezone.utc).year)
    a = ap.parse_args(argv)
    folder = Path(__file__).resolve().parent.parent / "data"
    folder.mkdir(exist_ok=True)
    until = datetime.now(timezone.utc).date() - timedelta(days=1)
    for sym in a.symbolen:
        if sym not in DIVISOR:
            print(f"onbekend symbool {sym}; bekend: {', '.join(DIVISOR)}")
            continue
        for y in range(a.van, a.tot + 1):
            export_year(sym, y, folder, until)
    print("Klaar. Laat het Claude weten; de bestanden staan in de map data.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
