"""Exporteert echte XAUUSD M1-historie uit MT5 naar data/history_XAUUSD_M1.csv (UTC).

Haalt de data in blokken van 7 dagen op (MT5 geeft grote aantallen in één keer niet altijd
terug) en gaat terug in de tijd tot het gevraagde aantal maanden of tot de broker geen data
meer heeft. Dubbele candles worden verwijderd.

Start:  EXPORT_HISTORY.bat   (of: python tools\\export_history.py [maanden], standaard 12)
"""
from __future__ import annotations

import csv
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import iso, utc_now  # noqa: E402
from mt5.mt5_adapter import MT5Adapter  # noqa: E402


def main() -> int:
    months = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        print(f"Geen MT5-verbinding: {b.last_error}")
        return 1
    t0 = time.time()
    while not b.clock.verified and time.time() - t0 < 60:
        b.tick()
        time.sleep(0.5)
    if not b.clock.verified:
        print("Klok niet geverifieerd (markt gesloten?). Export geweigerd om tijdfouten te voorkomen.")
        return 1

    end = utc_now()
    stop = end - timedelta(days=30 * months)
    found: dict = {}
    empty_blocks = 0
    while end > stop and empty_blocks < 3:
        start = max(stop, end - timedelta(days=7))
        block = b.candles_range("M1", start, end)
        if len(block) >= 100:  # een handelsweek heeft ±7000 M1-candles; 1 candle = randeffect
            empty_blocks = 0
            for c in block:
                found[c.open_utc] = c
        else:
            empty_blocks += 1  # 3 (vrijwel) lege weken achter elkaar = einde beschikbare historie
        print(f"{start.date()} t/m {end.date()}: {len(block)} candles  (totaal {len(found)})")
    if len(found) in range(99_000, 100_500):
        print("\nLET OP: ±100.000 candles = limiet 'Max staven in grafiek'. Zet die op Unlimited en herstart MT5.")
        end = start
    b.shutdown()

    if not found:
        print("Geen historische data ontvangen.")
        return 1
    rows = [found[k] for k in sorted(found)]
    path = ROOT / "data" / f"history_{cfg['broker']['symbol']}_M1.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["open_utc", "open", "high", "low", "close", "tick_volume"])
        for c in rows:
            w.writerow([iso(c.open_utc), c.open, c.high, c.low, c.close, c.tick_volume])
    print(f"\n{len(rows)} candles van {iso(rows[0].open_utc)} tot {iso(rows[-1].open_utc)}")
    print(f"Opgeslagen: {path}  (serverklok-offset gemeten: {b.clock.offset_seconds} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
