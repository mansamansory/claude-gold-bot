"""Backtest REGIME_SWITCH_R_V1 volgens research/prereg_regime_r.md (vastgelegd en gecommit vóór deze run).

Interpretatie 'weekend': zaterdag en zondag (NY-kalender). Gebruik:
    python -m research.regime_r /home/claude/data_in/ft_XAUUSD_M1.csv
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan_s import COST_F, SWL, SWS, evaluate, nights

NY = "America/New_York"


def h1_regime(m: pd.DataFrame) -> pd.DataFrame:
    h = m.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h["e50"] = h.close.ewm(span=50, adjust=False).mean()
    h["e200"] = h.close.ewm(span=200, adjust=False).mean()
    pc = h.close.shift(1)
    tr = pd.concat([h.high - h.low, (h.high - pc).abs(), (h.low - pc).abs()], axis=1).max(axis=1)
    h["atr"] = tr.rolling(14).mean()
    st, cur = [], None
    for c, a, b in zip(h.close.values, h.e50.values, h.e200.values):
        if a > b and c > a:
            cur = 1
        elif a < b and c < a:
            cur = -1
        st.append(cur)
    h["reg"] = st
    h["close_t"] = h.index + pd.Timedelta(hours=1)
    d = m.resample("1D").agg({"close": "last"}).dropna()
    d["e50"] = d.close.ewm(span=50, adjust=False).mean()
    d1 = (d.close > d.e50).astype(int) * 2 - 1           # +1 boven D1-EMA50, -1 eronder
    h["d1"] = d1.shift(1).reindex(h.index.normalize()).values  # alleen afgeronde dagen
    return h.iloc[200:]


def switches(h: pd.DataFrame):
    prev = h.reg.shift(1)
    sw = h[(h.reg.notna()) & (prev.notna()) & (h.reg != prev)]
    out = []
    for t, r in sw.iterrows():
        ny = r.close_t.tz_convert(NY)
        if 16 <= ny.hour < 18 or ny.weekday() >= 5 or (ny.weekday() == 4 and ny.hour >= 12):
            continue
        out.append((r.close_t, int(r.reg), float(r.atr), r.d1))
    return out


def run(path: str) -> dict:
    m = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    h = h1_regime(m)
    sw = switches(h)
    flips = list(h.close_t[(h.reg != h.reg.shift(1)) & h.reg.notna()])
    idx, O, H, L = m.index, m.open.values, m.high.values, m.low.values
    res = {"R_basis": [], "R_doel_1R": [], "R_met_D1": []}
    busy_until = None
    for t, side, atr, d1 in sw:
        if busy_until is not None and t < busy_until:
            continue                                         # max één R-positie tegelijk (basisregel)
        i = idx.searchsorted(t)
        if i >= len(idx):
            break
        e = O[i]
        dist = min(1.5 * atr, 0.006 * e)
        if not dist > 0:
            continue
        ny0 = idx[i].tz_convert(NY)
        fri = (ny0 + pd.Timedelta(days=(4 - ny0.weekday()) % 7)).normalize() + pd.Timedelta(hours=16, minutes=30)
        nxt = [f for f in flips if f > t]
        end = min(idx[i] + pd.Timedelta(hours=48), fri.tz_convert("UTC"), nxt[0] if nxt else idx[-1])
        j_end = min(idx.searchsorted(end), len(idx) - 1)
        out = {}
        for name, rr in (("R_basis", 2.0), ("R_doel_1R", 1.0)):
            sl, tp = e - side * dist, e + side * rr * dist
            x, j = O[j_end], j_end
            for k in range(i, j_end):
                if (side == 1 and L[k] <= sl) or (side == -1 and H[k] >= sl):
                    x, j = sl, k
                    break
                if (side == 1 and H[k] >= tp) or (side == -1 and L[k] <= tp):
                    x, j = tp, k
                    break
            sw_ = (SWL if side == 1 else SWS) * e * nights(idx[i], idx[j])
            out[name] = ((side * (x - e) - COST_F * e + sw_) / dist, idx[j])
        res["R_basis"].append((idx[i], side, out["R_basis"][0]))
        res["R_doel_1R"].append((idx[i], side, out["R_doel_1R"][0]))
        if d1 == side:
            res["R_met_D1"].append((idx[i], side, out["R_basis"][0]))
        busy_until = out["R_basis"][1]
    req = teller.register("regime_r_14-12", 1, "2026-12-14")
    rep = {k: evaluate(v, req) for k, v in res.items()}
    rep["vereiste_t"] = round(req, 2)
    rep["aantal_omslagen_na_filters"] = len(sw)
    for k, v in res.items():                                 # diepste daling en langste verliesreeks in R (alle jaren)
        r = np.array([x[2] for x in v]); cum = np.cumsum(r)
        streak = best = 0
        for x in r:
            streak = streak + 1 if x < 0 else 0
            best = max(best, streak)
        rep[k]["max_daling_R"] = round(float((np.maximum.accumulate(cum) - cum).max()), 1)
        rep[k]["langste_verliesreeks"] = best
    return rep


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), indent=1, default=str))
