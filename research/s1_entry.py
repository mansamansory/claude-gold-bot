"""S1-kandidaat: kan de instap goedkoper? (verkennend, M1 dec-2024 t/m nov-2026, binnen validatie/test-periode).

Vooraf vastgelegde varianten, allemaal LONG, uit om 03:59 servertijd, stop 1,5×ATR(14) H1 vanaf de instapprijs:
 M130  marktorder 01:30 server (referentie)
 M200  marktorder 02:00 server
 L10   kooplimiet om 01:30 op prijs − 0,10×ATR, geldig tot 02:30; niet gevuld = geen trade
 L25   kooplimiet om 01:30 op prijs − 0,25×ATR, geldig tot 02:30
Kosten: markt 0,32 USD/oz (spread 0,20 + slippage 0,05 + commissie 0,07); limiet 0,27 (geen slippage).
Vulling limiet pas als de bied-low de limiet raakt (koop op ask = bied + spread, zit in de kosten).
Conservatief: in de vulminuut telt een stop-raak al mee. Gevoeligheid: extra spread 0 / 0,30 / 0,60 USD/oz.
Gebruik: python -m research.s1_entry <XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
VARIANTS = {"M130": ("markt", 90, 0.0), "M200": ("markt", 120, 0.0), "L10": ("limiet", 90, 0.10), "L25": ("limiet", 90, 0.25)}


def _stats(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    eq = np.cumsum(r)
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 3), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2),
            "PF": round(float(r[r > 0].sum() / -r[r <= 0].sum()), 2) if (r <= 0).any() else None,
            "totaal_R": round(float(r.sum()), 1), "maxDD_R": round(float((np.maximum.accumulate(eq) - eq).max()), 1)}


def simulate(m: pd.DataFrame) -> dict:
    sv = m.index.tz_convert(NY) + pd.Timedelta(hours=7)
    m = m.assign(day=sv.date, mins=sv.hour * 60 + sv.minute)
    h1 = m[["open", "high", "low", "close"]].resample("1h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1.close.shift(1)
    tr = pd.concat([h1.high - h1.low, (h1.high - pc).abs(), (h1.low - pc).abs()], axis=1).max(axis=1)
    a = tr.rolling(14).mean()
    raw = {k: [] for k in VARIANTS}  # (bruto USD/oz, R, kosten)
    days = 0
    for _, g in m.groupby("day"):
        g = g[(g.mins >= 90) & (g.mins < 240)]
        if len(g) < 60:
            continue
        av = a[a.index < g.index[0]]
        if av.empty or np.isnan(av.iloc[-1]):
            continue
        days += 1
        atr = av.iloc[-1]
        R = 1.5 * atr
        ref = g.open.iloc[0]
        for k, (kind, t0, off) in VARIANTS.items():
            if kind == "markt":
                w = g[g.mins >= t0]
                if w.empty:
                    continue
                e, path, cost = w.open.iloc[0], w, 0.32
            else:
                lim = ref - off * atr
                win = g[g.mins < 150]
                hit = win[win.low <= lim]
                if hit.empty:
                    continue
                e, path, cost = lim, g[g.index >= hit.index[0]], 0.27
            sl = e - R
            x = sl if (path.low <= sl).any() else path.close.iloc[-1]
            raw[k].append((x - e, R, cost))
    out = {"dagen": days}
    for k, rows in raw.items():
        out[k] = {"vulgraad_pct": round(100 * len(rows) / days, 1)}
        for extra in (0.0, 0.30, 0.60):
            out[k][f"extra_{extra:.2f}"] = _stats([(p - c - extra) / R for p, R, c in rows])
    return out


def main():
    m = pd.read_csv(sys.argv[1], parse_dates=["open_utc"]).set_index("open_utc")
    out = simulate(m)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/s1_entry.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
