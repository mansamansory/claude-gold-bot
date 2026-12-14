"""Beschrijvend (GEEN nieuwe toets): pakket kleine effecten G1 + W3 + kerst (S1) + januari (S2) samen.

LET OP: deze vier zijn al eerder op dezelfde data gekozen/bekeken. De uitkomst is dus NIET onafhankelijk en telt
niet als bewijs; hij laat zien hoe het pakket zich historisch gedroeg (spreiding, slechtste jaar, samenhang).
G1 en W3 exact volgens de live regels (NY-tijd): G1 long vr 14:00 → zo 18:30; W3 short zo 18:31 → ma 16:50.
Eenheid R = resultaat / ATR20 (dag). Kosten 0,32/3650 × prijs; swap volgens nights().
    python -m research.portfolio_watchlist <goud_M1.csv>
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from research.edge_scan_s import COST_F, SWL, SWS, daily, nights, seasonal, st

NY = "America/New_York"


def at(m, t):
    i = m.index.searchsorted(t.tz_convert("UTC"))
    return (i, m.index[i]) if i < len(m) and m.index[i] - t.tz_convert("UTC") <= pd.Timedelta(minutes=30) else (None, None)


def weekly(m, d):
    O = m.open.values
    g1, w3 = [], []
    fridays = pd.date_range(m.index[0].tz_convert(NY).normalize(), m.index[-1].tz_convert(NY).normalize(), freq="W-FRI")
    for f in fridays:
        f = f.tz_localize(None).tz_localize(NY) if f.tzinfo is None else f
        sun = f + pd.Timedelta(days=2)
        a = d.atr.shift(1).asof(pd.Timestamp(f.date(), tz="UTC"))
        if not a or a != a:
            continue
        i, t0 = at(m, f + pd.Timedelta(hours=14))
        j, t1 = at(m, sun + pd.Timedelta(hours=18, minutes=30))
        if i is not None and j is not None:
            e, x = O[i], O[j]
            g1.append((t0, 1, (x - e - COST_F * e + SWL * e * nights(t0, t1)) / a))
        k, t2 = at(m, sun + pd.Timedelta(hours=18, minutes=31))
        l, t3 = at(m, sun + pd.Timedelta(days=1, hours=16, minutes=50))
        if k is not None and l is not None:
            e, x = O[k], O[l]
            w3.append((t2, -1, (-(x - e) - COST_F * e + SWS * e * nights(t2, t3)) / a))
    return g1, w3


def run(gold):
    m = pd.read_csv(gold, index_col=0, parse_dates=True).sort_index()
    d = daily(m)
    g1, w3 = weekly(m, d)
    legs = {"G1": g1, "W3": w3, "S1_kerst": seasonal(d, "S1"), "S2_januari": seasonal(d, "S2")}
    allt = sorted([(t, k, r) for k, v in legs.items() for t, _, r in v], key=lambda x: x[0])
    per = lambda rs, a, b: [r for t, _, r in rs if a <= t.year <= b]
    out = {"LET_OP": "beschrijvend, niet onafhankelijk (effecten eerder op dezelfde data gekozen)"}
    for k, v in legs.items():
        out[k] = {p: st(per(v, a, b)) for p, (a, b) in
                  {"2003-14": (2003, 2014), "2015-19": (2015, 2019), "2020-24": (2020, 2024), "2025-26": (2025, 2026)}.items()}
    out["PAKKET"] = {p: st([r for t, _, r in allt if a <= t.year <= b]) for p, (a, b) in
                     {"2003-14": (2003, 2014), "2015-19": (2015, 2019), "2020-24": (2020, 2024), "2025-26": (2025, 2026)}.items()}
    yr = pd.Series({y: sum(r for t, _, r in allt if t.year == y) for y in range(2003, 2027)})
    out["pakket_per_jaar_R"] = {int(k): round(v, 1) for k, v in yr.items()}
    out["positieve_jaren"] = f"{int((yr > 0).sum())} van {len(yr)}"
    cum = np.cumsum([r for _, _, r in allt])
    out["diepste_daling_R"] = round(float((np.maximum.accumulate(cum) - cum).max()), 1)
    wk = pd.DataFrame({"G1": pd.Series({t.isocalendar()[:2]: r for t, _, r in g1}),
                       "W3": pd.Series({t.isocalendar()[:2]: r for t, _, r in w3})}).dropna()
    out["samenhang_G1_W3_zelfde_week"] = round(float(wk.corr().iloc[0, 1]), 2)
    return out


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), indent=1, default=str, ensure_ascii=False))
