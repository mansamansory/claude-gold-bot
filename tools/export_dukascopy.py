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
DIVISOR = {"XAUUSD": 1000.0, "XAGUSD": 1000.0, "EURUSD": 100000.0}   # EURUSD: 5 decimalen (dollar-onderzoek 15-12)
PLAUSIBLE = {"XAUUSD": (200.0, 20000.0), "XAGUSD": (2.0, 500.0), "EURUSD": (0.5, 2.5)}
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


class FetchError(RuntimeError):
    pass


def fetch(url: str, tries: int = 2) -> bytes:
    reason = "?"
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (claude-gold-bot research)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            reason = f"HTTP {e.code} {e.reason}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            reason = f"{type(e).__name__}: {getattr(e, 'reason', e)}"
        time.sleep(2 * (k + 1))
    raise FetchError(reason)


MAX_CONSEC_FAIL = 3      # daarna afkoelpauze
COOLDOWN_S = 300
MAX_COOLDOWNS = 6        # 6 × 5 min zonder succes → stoppen


def days(y: int, until: date):
    d = date(y, 1, 1)
    while d.year == y and d <= until:
        if d.weekday() != 5:          # zaterdag is altijd leeg
            yield d
        d += timedelta(days=1)


def export_year(sym: str, y: int, folder: Path, until: date, fetcher=fetch, pause: float = 0.7,
                cooldown: float = COOLDOWN_S, sleep=time.sleep) -> Path:
    path = folder / f"dukascopy_{sym}_M1_{y}.csv"
    done = folder / f".dukascopy_{sym}_{y}.klaar"
    failed_file = folder / f"dukascopy_{sym}_{y}_mislukt.txt"
    retry = [date.fromisoformat(x) for x in failed_file.read_text().split()] if failed_file.exists() else []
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
    n = bad = consec = 0
    fails: list[date] = []
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["open_utc", "open", "high", "low", "close", "tick_volume"])
        todo = [d for d in days(y, until) if not (last and d <= last)]
        if retry:
            print(f"  {sym} {y}: {len(retry)} eerder mislukte dagen opnieuw proberen")
        queue = retry + [d for d in todo if d not in retry]
        cooldowns = 0
        streak: list[date] = []
        while queue:
            d = queue.pop(0)
            try:
                rows = parse(fetcher(url_for(sym, d)), d, DIVISOR[sym])
                consec = cooldowns = 0
                streak = []
            except FetchError as e:
                consec += 1
                streak.append(d)
                print(f"  {sym} {d}: download mislukt ({e})")
                if consec >= MAX_CONSEC_FAIL:
                    cooldowns += 1
                    if cooldowns > MAX_COOLDOWNS:
                        fails.extend(x for x in streak + queue if x not in fails)
                        failed_file.write_text("\n".join(map(str, fails)))
                        raise FetchError(f"server blijft weigeren na {MAX_COOLDOWNS} pauzes; laatste reden: {e}")
                    print(f"  Server remt ons af: {int(cooldown // 60)} minuten pauze, daarna verder "
                          f"(pauze {cooldowns}/{MAX_COOLDOWNS})", flush=True)
                    sleep(cooldown)
                    consec = 0
                    for x in streak:            # de hele reeks mislukte dagen opnieuw
                        if x in fails:
                            fails.remove(x)
                    queue = streak + queue
                    streak = []
                else:
                    fails.append(d)
                    sleep(5)
                continue
            if d in fails:
                fails.remove(d)
            if rows and not (lo <= rows[0][4] <= hi):
                bad += 1
                print(f"  LET OP {sym} {d}: prijs {rows[0][4]} buiten verwacht bereik, dag overgeslagen")
                continue
            w.writerows(rows)
            n += len(rows)
            if d.day == 1:
                print(f"  {sym} {d:%Y-%m}: bezig…", flush=True)
            sleep(pause)
    if fails:
        failed_file.write_text("\n".join(map(str, fails)))
    elif failed_file.exists():
        failed_file.unlink()
    if until >= date(y, 12, 31) and not fails:
        done.write_text(datetime.now(timezone.utc).isoformat())
    print(f"{sym} {y}: {n} minuten toegevoegd{f', {bad} dagen afgekeurd' if bad else ''} → {path.name}")
    return path


def preflight(fetcher=None, cooldown: float = COOLDOWN_S, sleep=time.sleep) -> bool:
    """Test één bekende handelsdag, zodat een verbindingsprobleem meteen duidelijk is."""
    fetcher = fetcher or (lambda u: fetch(u, tries=2))
    d = date(2025, 1, 7)
    u = url_for("XAUUSD", d)
    print(f"Verbindingstest: {u}")
    for attempt in range(MAX_COOLDOWNS + 1):
        try:
            rows = parse(fetcher(u), d, DIVISOR["XAUUSD"])
            break
        except FetchError as e:
            err = e
            if attempt < MAX_COOLDOWNS and ("503" in str(e) or "10060" in str(e) or "imed out" in str(e)):
                print(f"Server weigert nog ({e}). {int(cooldown // 60)} minuten wachten en opnieuw "
                      f"({attempt + 1}/{MAX_COOLDOWNS}). Laat dit venster gewoon openstaan.", flush=True)
                sleep(cooldown)
                continue
            rows = None
            break
    if rows is None:
        e = err
        print(f"Verbindingstest MISLUKT: {e}")
        if "CERTIFICATE" in str(e).upper() or "SSL" in str(e).upper():
            print("Oorzaak lijkt een certificaatprobleem van Python/Windows (geen fout in de bot).")
        print("Stuur Claude een foto van dit venster.")
        return False
    if not rows:
        print("Verbindingstest: server gaf geen gegevens terug. Stuur Claude een foto van dit venster.")
        return False
    print(f"Verbindingstest OK: {len(rows)} minuten, eerste: {rows[0]}")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("symbolen", nargs="*", default=["XAUUSD", "XAGUSD"])
    ap.add_argument("--van", type=int, default=2004)
    ap.add_argument("--tot", type=int, default=datetime.now(timezone.utc).year)
    ap.add_argument("--klaarbestand", default="", help="schrijf OK/FOUT naar dit bestand in data/ (voor de waakhond)")
    a = ap.parse_args(argv)
    if a.klaarbestand:
        rc = _run(a)
        (Path(__file__).resolve().parent.parent / "data" / a.klaarbestand).write_text(
            "OK" if rc == 0 else f"FOUT code {rc}", encoding="utf-8")
        return rc
    return _run(a)


def _run(a) -> int:
    folder = Path(__file__).resolve().parent.parent / "data"
    folder.mkdir(exist_ok=True)
    until = datetime.now(timezone.utc).date() - timedelta(days=1)
    if not preflight():
        return 1
    for sym in a.symbolen:
        if sym not in DIVISOR:
            print(f"onbekend symbool {sym}; bekend: {', '.join(DIVISOR)}")
            continue
        for y in range(a.tot, a.van - 1, -1):          # nieuwste jaren eerst (belangrijkst)
            try:
                export_year(sym, y, folder, until)
            except FetchError as e:
                print(f"GESTOPT bij {sym} {y}: {e}")
                print("Start later opnieuw; wat al binnen is blijft bewaard. Stuur Claude een foto van dit venster.")
                return 1
    print("Klaar. Laat het Claude weten; de bestanden staan in de map data.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
