"""Zilverbestand opschonen (eigenaar 16-12-2026: 'schoon dat zilver bestand op').

Bevindingen ft_XAGUSD_M1.csv (Forex Tester): 2003–2010 zijn onbruikbaar — de mediane 1-minuut-range is 65–234
basispunten (2011–2025: 3–7 bp) en er zitten tienduizenden sprongen > 1 % per minuut in; dat zijn geen echte
zilverkoersen maar grove/brede quotes. Regels (vast):
1. alleen vanaf 2011-01-01;
2. candles weg waarvan open/high/low/close > 5 % afwijkt van de mediaan van de omliggende 24 uur (losse spikes);
3. candles weg met high < max(open, close), low > min(open, close) of prijs ≤ 0; dubbele tijden weg.
Gebruik: python -m research.zilver_schoon <in.csv> <uit.csv>  → schrijft ook <uit>.rapport.json
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

START = "2011-01-01"


def clean(d: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rep = {"rijen_in": int(len(d))}
    t = pd.to_datetime(d["open_utc"], utc=True)
    d = d.assign(_t=t).drop_duplicates("_t").sort_values("_t")
    rep["na_dubbel"] = int(len(d))
    d = d[d._t >= pd.Timestamp(START, tz="UTC")]
    rep["vanaf_2011"] = int(len(d))
    px = d[["open", "high", "low", "close"]]
    ok = (px > 0).all(axis=1) & (d.high >= px[["open", "close"]].max(axis=1)) & (d.low <= px[["open", "close"]].min(axis=1))
    d = d[ok]
    rep["na_onlogisch"] = int(len(d))
    med = d.close.rolling(1440, min_periods=60, center=True).median()
    dev = (d[["open", "high", "low", "close"]].div(med, axis=0) - 1).abs().max(axis=1)
    spikes = dev > 0.05
    rep["spikes_weg"] = int(spikes.sum())
    d = d[~spikes].drop(columns="_t")
    rep["rijen_uit"] = int(len(d))
    r = np.log(d.close).diff().abs()
    rep["sprongen_gt_1pct_na"] = int((r > 0.01).sum())
    return d, rep


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    out, rep = clean(pd.read_csv(src))
    out.to_csv(dst, index=False)
    with open(dst + ".rapport.json", "w") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))
