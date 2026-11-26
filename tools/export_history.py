"""Exporteert echte XAUUSD M1-historie uit MT5 naar data/history_XAUUSD_M1.csv (UTC).

Die CSV kan naar GitHub of in de Claude-chat worden geüpload voor backtests (fase 4).
Start:  python tools\\export_history.py [aantal_candles]
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from core.timeutil import iso  # noqa: E402
from mt5.mt5_adapter import MT5Adapter  # noqa: E402


def main() -> int:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        print("Geen MT5-verbinding")
        return 1
    t0 = time.time()
    while not b.clock.verified and time.time() - t0 < 60:
        b.tick()
        time.sleep(0.5)
    if not b.clock.verified:
        print("Klok niet geverifieerd (markt gesloten?). Export geweigerd om tijdfouten te voorkomen.")
        return 1
    cs = b.candles("M1", count)
    path = ROOT / "data" / f"history_{cfg['broker']['symbol']}_M1.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["open_utc", "open", "high", "low", "close", "tick_volume"])
        for c in cs:
            w.writerow([iso(c.open_utc), c.open, c.high, c.low, c.close, c.tick_volume])
    print(f"{len(cs)} candles geschreven naar {path} (offset {b.clock.offset_seconds}s gemeten)")
    b.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
