"""Zet een Forex Tester-bestand (<TICKER>,<DTYYYYMMDD>,<TIME>,OHLC,<VOL>; bid, GMT zonder zomertijd = UTC)
om naar ons formaat open_utc,open,high,low,close,tick_volume. Alleen voor onderzoek.
Gebruik: python tools/convert_forextester.py <XAUUSD.txt> <uit.csv|uit.parquet>"""
from __future__ import annotations

import sys

import pandas as pd


def convert(src: str) -> pd.DataFrame:
    d = pd.read_csv(src, dtype={"<DTYYYYMMDD>": str, "<TIME>": str}, on_bad_lines="warn")  # 1 aan elkaar geplakte regel in XAUUSD
    d.columns = [c.strip("<>").lower() for c in d.columns]
    t = pd.to_datetime(d.dtyyyymmdd + d.time.str.zfill(6), format="%Y%m%d%H%M%S", utc=True)
    out = pd.DataFrame({"open_utc": t, "open": d.open, "high": d.high, "low": d.low, "close": d.close,
                        "tick_volume": d.vol})
    return out.drop_duplicates("open_utc", keep="last").sort_values("open_utc").reset_index(drop=True)


if __name__ == "__main__":
    df = convert(sys.argv[1])
    dst = sys.argv[2]
    (df.to_parquet(dst, index=False) if dst.endswith(".parquet") else df.to_csv(dst, index=False))
    print(len(df), df.open_utc.iloc[0], df.open_utc.iloc[-1])
