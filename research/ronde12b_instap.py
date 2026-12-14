"""Ronde 12B — instapmomenten. Regels: research/prereg_ronde12b_instap.md (gecommit vóór deze run).

    python -m research.ronde12b_instap <goud_M1.csv> <zilver_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan_s import COST_F, daily, evaluate, st

LON, NY = "Europe/London", "America/New_York"


def load(path):
    m = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    atr = daily(m)["atr"].shift(1)
    atr.index = atr.index.tz_localize(None) if atr.index.tz is not None else atr.index
    return m, atr


def window_trades(m, atr, tz, start, end, side):
    """Elke handelsdag: instap bij eerste M1 ≥ start, uit bij eerste M1 ≥ end (lokale tijd tz)."""
    idx, O = m.index, m.open.values
    days = pd.Series(idx.tz_convert(tz).normalize().unique())
    out = []
    sh, sm = map(int, start.split(":"))
    eh, em = map(int, end.split(":"))
    for d in days:
        if d.weekday() >= 5:
            continue
        t0 = (d + pd.Timedelta(hours=sh, minutes=sm)).tz_convert("UTC")
        t1 = (d + pd.Timedelta(hours=eh, minutes=em)).tz_convert("UTC")
        i, j = idx.searchsorted(t0), idx.searchsorted(t1)
        if j >= len(idx) or i >= j or idx[i] - t0 > pd.Timedelta(minutes=5) or idx[j] - t1 > pd.Timedelta(minutes=5):
            continue
        a = atr.asof(pd.Timestamp(d.date()))
        if not a or a != a:
            continue
        e, x = O[i], O[j]
        out.append((idx[i], side, (side * (x - e) - COST_F * e) / a))
    return out


def hour_of_week(m, atr):
    h = m.resample("1h").agg({"open": "first", "close": "last"}).dropna()
    nxt = h.open.shift(-1)
    gap_ok = (h.index.to_series().shift(-1) - h.index.to_series()) == pd.Timedelta(hours=1)
    h = h[gap_ok.values]
    nxt = nxt[gap_ok.values]
    ny = h.index.tz_convert(NY)
    key = ny.weekday * 24 + ny.hour
    a = atr.reindex(h.index.tz_localize(None).normalize(), method="ffill").values
    raw = (nxt.values - h.open.values) / a                     # bruto, in R
    cost = COST_F * h.open.values / a
    df = pd.DataFrame({"t": h.index, "key": key, "raw": raw, "cost": cost, "jaar": h.index.year}).dropna()
    return df[df.key < 5 * 24]


def run(gold, silver):
    req = teller.register("ronde12B_instap", 3, "2026-12-14")
    rep = {"vereiste_t": round(req, 2)}
    for name, path in (("goud", gold), ("zilver", silver)):
        m, atr = load(path)
        r = {"H1_pm_fix_short": evaluate(window_trades(m, atr, LON, "14:45", "15:15", -1), req),
             "H2_am_fix_short": evaluate(window_trades(m, atr, LON, "10:15", "10:45", -1), req)}
        how = hour_of_week(m, atr)
        dev = how[how.jaar <= 2014]
        g = dev.assign(net_long=dev.raw - dev.cost).groupby("key").net_long
        t = g.mean() / g.std(ddof=1) * np.sqrt(g.count())
        gs = dev.assign(net_short=-dev.raw - dev.cost).groupby("key").net_short
        ts = gs.mean() / gs.std(ddof=1) * np.sqrt(gs.count())
        longs, shorts = list(t.nlargest(5).index), list(ts.nlargest(5).index)
        if name == "goud":
            frozen = (longs, shorts)
        longs, shorts = frozen                                   # zilver: dezelfde (in goud gekozen) uren
        oos = how[(how.jaar >= 2015)]
        trades = [(row.t, 1, row.raw - row.cost) for row in oos[oos.key.isin(longs)].itertuples()] + \
                 [(row.t, -1, -row.raw - row.cost) for row in oos[oos.key.isin(shorts)].itertuples()]
        ev = evaluate(trades, req)
        both = [x[2] for x in trades if x[0].year <= 2024]
        ev["validatie+test"] = st(both)
        fmt = lambda k: f"{['ma', 'di', 'wo', 'do', 'vr'][k // 24]} {k % 24:02d}:00 NY"
        ev["gekozen_long"] = [fmt(k) for k in longs]
        ev["gekozen_short"] = [fmt(k) for k in shorts]
        ev["geslaagd_H3"] = bool(ev["validatie"].get("gem_R", -1) > 0 and ev["test"].get("gem_R", -1) > 0
                                 and ev["validatie+test"].get("t", 0) >= 2)
        r["H3_uur_van_de_week"] = ev
        if name == "goud":   # beschrijvende kaart (hele periode t/m 2024, na kosten, long)
            full = how[how.jaar <= 2024].assign(net=lambda d: d.raw - d.cost).groupby("key").net
            r["kaart_top10_long"] = {fmt(k): round(v, 3) for k, v in full.mean().nlargest(10).items()}
            r["kaart_top10_short"] = {fmt(k): round(-v, 3) for k, v in full.mean().nsmallest(10).items()}
            r["uren_bruto_groter_dan_kosten"] = int((how[how.jaar <= 2024].groupby("key").raw.mean().abs()
                                                     > how.cost.mean()).sum())
        rep[name] = r
    return rep


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1, default=str, ensure_ascii=False))
