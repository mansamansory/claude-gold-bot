"""Exporteert openbare BTC-EUR-historie van Bitvavo naar data/crypto_BTC-EUR_<interval>.csv (UTC).

Geen broker, geen account, geen sleutels, geen orders. Start: EXPORT_BTC.bat
(of: python tools\\export_crypto.py BTC-EUR 1d 1h 4h)
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT  # noqa: E402
from crypto.bitvavo import history  # noqa: E402


def main() -> int:
    market = sys.argv[1] if len(sys.argv) > 1 else "BTC-EUR"
    intervals = sys.argv[2:] or ["1d", "4h", "1h"]
    since = datetime(2015, 1, 1, tzinfo=timezone.utc)
    for iv in intervals:
        rows = history(market, iv, since)
        if not rows:
            print(f"{iv}: geen data ontvangen")
            continue
        path = ROOT / "data" / f"crypto_{market}_{iv}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["open_utc", "open", "high", "low", "close", "volume"])
            for ts, o, h, l, c, v in rows:
                w.writerow([datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat(), o, h, l, c, v])
        print(f"{iv}: {len(rows)} candles {datetime.fromtimestamp(rows[0][0] / 1000, timezone.utc):%Y-%m-%d} t/m "
              f"{datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc):%Y-%m-%d} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
