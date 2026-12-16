"""EURUSD-minuutdata via HistData.com (gratis, geen account) — tweede bron naast Dukascopy (eigenaar 16-12-2026:
"vind andere wegen om aan de missende informatie te komen"). Dukascopy leverde in een dag maar één jaar.

HistData levert per afgelopen jaar één zip (Generic ASCII M1, ';'-gescheiden, tijd in New Yorkse tijd). Let op: de
site noemt het 'EST zonder zomertijd', maar de controle tegen goud (16-12-2026: winter lag 0, zomer +60 min) laat zien
dat de tijden WEL zomertijd volgen → omzetten via de tijdzone America/New_York.
Dit script zet dat om naar data/histdata_EURUSD_M1_<jaar>.csv met kolommen open_utc,open,high,low,close,tick_volume
(zelfde vorm als de Dukascopy-bestanden). Gaat verder waar het was (bestaande jaren worden overgeslagen).
Gebruik (pc, via waakhondvlag data/EXPORT_HISTDATA): python tools/export_histdata.py [--van 2003] [--tot 2024]
Resultaat: data/HISTDATA_KLAAR.
"""
from __future__ import annotations

import http.cookiejar
import io
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PAGE = "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/{pair}/{year}"
GET = "https://www.histdata.com/get.php"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) claude-gold-bot research"
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")  # HistData-tijden volgen New York incl. zomertijd (gecontroleerd tegen goud)


def opener():
    try:
        from core.webpush import ssl_context
        https = urllib.request.HTTPSHandler(context=ssl_context())
    except Exception:
        https = urllib.request.HTTPSHandler()
    return urllib.request.build_opener(https, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def token(html: str) -> str | None:
    for tag in re.findall(r"<input[^>]*>", html, re.I):
        if re.search(r'id\s*=\s*["\']tk["\']', tag, re.I):
            m = re.search(r'value\s*=\s*["\']([^"\']+)["\']', tag, re.I)
            if m:
                return m.group(1)
    return None


def convert(raw_csv: str) -> list[str]:
    """'20150101 170000;1.21;1.22;1.20;1.21;0' (New York) → 'YYYY-mm-dd HH:MM:00+00:00,o,h,l,c,v' (UTC)."""
    out = []
    for line in raw_csv.splitlines():
        p = line.strip().split(";")
        if len(p) < 5:
            continue
        try:
            t = datetime.strptime(p[0], "%Y%m%d %H%M%S").replace(tzinfo=NY).astimezone(timezone.utc)
            o, h, l, c = (float(x) for x in p[1:5])
        except ValueError:
            continue
        v = p[5] if len(p) > 5 and p[5].strip() else "0"
        out.append(f"{t.strftime('%Y-%m-%d %H:%M:%S')}+00:00,{o},{h},{l},{c},{v}")
    return out


def download_year(op, pair: str, year: int) -> bytes:
    ref = PAGE.format(pair=pair.lower(), year=year)
    with op.open(urllib.request.Request(ref, headers={"User-Agent": UA}), timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    tk = token(html)
    if not tk:
        raise RuntimeError("geen downloadsleutel (tk) op de pagina")
    form = urllib.parse.urlencode({"tk": tk, "date": str(year), "datemonth": str(year), "platform": "ASCII",
                                   "timeframe": "M1", "fxpair": pair.upper()}).encode()
    req = urllib.request.Request(GET, data=form, headers={
        "User-Agent": UA, "Referer": ref, "Origin": "https://www.histdata.com",
        "Content-Type": "application/x-www-form-urlencoded"})
    with op.open(req, timeout=180) as r:
        return r.read()


def save_year(zbytes: bytes, path: Path) -> int:
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        name = next((n for n in z.namelist() if n.lower().endswith(".csv")), None)
        if not name:
            raise RuntimeError("geen csv in de zip")
        rows = convert(z.read(name).decode("utf-8", "replace"))
    if len(rows) < 1000:
        raise RuntimeError(f"te weinig regels ({len(rows)})")
    tmp = path.with_suffix(".tmp")
    tmp.write_text("open_utc,open,high,low,close,tick_volume\n" + "\n".join(rows) + "\n", encoding="utf-8")
    tmp.replace(path)
    return len(rows)


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:])
    van = int(a[a.index("--van") + 1]) if "--van" in a else 2003
    tot = int(a[a.index("--tot") + 1]) if "--tot" in a else 2024
    pair = "EURUSD"
    folder = ROOT / "data"
    op = opener()
    done, fout = [], []
    marker = folder / "histdata_tijdzone.txt"            # oude bestanden (vaste EST, 16-12) opnieuw ophalen
    fresh = marker.exists() and marker.read_text(encoding="utf-8").strip() == "America/New_York"
    for y in range(van, tot + 1):
        path = folder / f"histdata_{pair}_M1_{y}.csv"
        if path.exists() and fresh:
            done.append(f"{y} (al aanwezig)")
            continue
        for poging in range(3):
            try:
                n = save_year(download_year(op, pair, y), path)
                done.append(f"{y} ({n} min)")
                break
            except Exception as e:
                err = f"{y}: {type(e).__name__} {e}"[:200]
                time.sleep(10 * (poging + 1))
        else:
            fout.append(err)
        time.sleep(3)                     # rustig aan voor de gratis site
    if not fout:
        marker.write_text("America/New_York", encoding="utf-8")
    status = "OK" if not fout else "DEELS"
    (folder / "HISTDATA_KLAAR").write_text(f"{status} | binnen: {', '.join(done)} | mislukt: {'; '.join(fout) or '-'}",
                                           encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
