"""Exporteert lange historie op hoger tijdframe (H1/H4/D1) voor swing-onderzoek (route 2). Alleen lezen.

Start:  EXPORT_SWING.bat   (of: python tools\\export_tf.py D1 15 XAUUSD)
Tijden: UTC via de brokerregel NY+7. Bij D1 is de 'open' het begin van de New Yorkse handelsdag (17:00 NY).
"""
from __future__ import annotations

import csv
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import iso, utc_now  # noqa: E402
from mt5.mt5_adapter import MT5Adapter  # noqa: E402


def main() -> int:
    tf = sys.argv[1] if len(sys.argv) > 1 else "D1"
    years = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    cfg = load_config()
    if len(sys.argv) > 3:
        cfg["broker"] = {**cfg["broker"], "symbol": sys.argv[3]}
    sym = cfg["broker"]["symbol"]
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        print(f"Geen MT5-verbinding: {b.last_error}")
        return 1
    found, end = {}, utc_now()
    stop = end - timedelta(days=365 * years)
    step = timedelta(days=365)
    empty = 0
    while end > stop and empty < 2:
        start = max(stop, end - step)
        block = b.candles_range(tf, start, end)
        print(f"{start.date()} t/m {end.date()}: {len(block)} candles")
        empty = 0 if len(block) > 5 else empty + 1
        for c in block:
            found[c.open_utc] = c
        end = start
    b.shutdown()
    rows = [found[k] for k in sorted(found)]
    if not rows:
        print("Geen data ontvangen.")
        return 1
    path = ROOT / "data" / f"history_{sym}_{tf}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["open_utc", "open", "high", "low", "close", "tick_volume"])
        for c in rows:
            w.writerow([iso(c.open_utc), c.open, c.high, c.low, c.close, c.tick_volume])
    print(f"{len(rows)} candles {tf} van {iso(rows[0].open_utc)} tot {iso(rows[-1].open_utc)} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
