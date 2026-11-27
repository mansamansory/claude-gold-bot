"""Exporteert de spread per M1-candle (zoals MT5 die bij de candle bewaart) voor kostenonderzoek. Alleen lezen.

Start:  EXPORT_SPREAD.bat   (of: python tools\\export_spread.py 180 XAUUSD)
Uitvoer: data/spread_<symbool>_M1.csv met server_time (zoals de broker die geeft), spread_points.
Let op: MT5 bewaart per candle één spreadwaarde (doorgaans de laagste in die minuut) → indicatief, eerder te laag.
"""
from __future__ import annotations

import csv
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import from_unix, ny_close_offset, utc_now  # noqa: E402
from mt5.mt5_adapter import MT5Adapter  # noqa: E402


def main() -> int:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 180
    cfg = load_config()
    if len(sys.argv) > 2:
        cfg["broker"] = {**cfg["broker"], "symbol": sys.argv[2]}
    sym = cfg["broker"]["symbol"]
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        print(f"Geen MT5-verbinding: {b.last_error}")
        return 1
    seen, end = {}, utc_now()
    stop = end - timedelta(days=days)
    while end > stop:
        start = max(stop, end - timedelta(days=7))
        a = from_unix(start.timestamp() + ny_close_offset(start))
        z = from_unix(end.timestamp() + ny_close_offset(end))
        rates = b.mt5.copy_rates_range(b.symbol, b.mt5.TIMEFRAME_M1, a, z)
        n = 0 if rates is None else len(rates)
        print(f"{start.date()} t/m {end.date()}: {n} candles")
        for r in (rates if rates is not None else []):
            seen[int(r["time"])] = int(r["spread"])
        end = start
    b.shutdown()
    if not seen:
        print("Geen data ontvangen.")
        return 1
    path = ROOT / "data" / f"spread_{sym}_M1.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["server_epoch", "spread_points"])
        for k in sorted(seen):
            w.writerow([k, seen[k]])
    print(f"{len(seen)} minuten -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
