"""Ronde 25 — uur-sweep (vooraf vastgelegd: research/prereg_ronde25_uursweep.md).

Gebruik: python -m research.ronde25_uursweep <goud_M1.csv> <zilver_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde16 import verdict
from research.ronde19 import COST_F, SWAP, bars, nights_vec

MAX_BARS = 48 * 4


def setups(m: pd.DataFrame, variant: str) -> list[tuple]:
    """(index M15 van de instap, richting, stopafstand) — alleen gesloten informatie."""
    m15 = bars(m, "15min")
    h1 = bars(m, "1h")
    O, H, L, C = (m15[k].to_numpy() for k in ("open", "high", "low", "close"))
    tr = np.maximum(H - L, np.maximum(np.abs(H - np.r_[C[0], C[:-1]]), np.abs(L - np.r_[C[0], C[:-1]])))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    t15 = m15.index
    h_start = t15.floor("1h")
    hH, hL, hC = (h1[k] for k in ("high", "low", "close"))
    h_idx = {t: i for i, t in enumerate(h1.index)}
    hc = hC.to_numpy()
    down3 = np.r_[np.zeros(3, bool), (hc[3:] < hc[2:-1]) & (hc[2:-1] < hc[1:-2]) & (hc[1:-2] < hc[:-3])]
    up3 = np.r_[np.zeros(3, bool), (hc[3:] > hc[2:-1]) & (hc[2:-1] > hc[1:-2]) & (hc[1:-2] > hc[:-3])]
    out, used = [], set()
    for i in range(len(m15) - 1):
        hs = h_start[i]
        if hs in used or np.isnan(atr[i]):
            continue
        j = h_idx.get(hs - pd.Timedelta(hours=1))      # vorige (gesloten) uur
        if j is None:
            continue
        ph, pl = hH.iat[j], hL.iat[j]
        rng = H[i] - L[i]
        side = 0
        if L[i] < pl and C[i] > pl:
            side = 1
            wick = (min(O[i], C[i]) - L[i]) / rng if rng > 0 else 0
            ext = L[i]
        elif H[i] > ph and C[i] < ph:
            side = -1
            wick = (H[i] - max(O[i], C[i])) / rng if rng > 0 else 0
            ext = H[i]
        if not side:
            continue
        if variant == "B" and wick < 0.5:
            continue
        if variant == "C" and not (down3[j] if side > 0 else up3[j]):
            continue
        e = O[i + 1]
        stop = max(abs(e - (ext - side * 0.05 * atr[i])), 0.0015 * e)
        out.append((i + 1, side, stop))
        used.add(hs)
    return m15, out


def simulate(m15, setups_, costs=True) -> pd.Series:
    O, H, L, C = (m15[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = m15.index
    res, busy = {}, -1
    for i, side, d in setups_:
        if i <= busy:
            continue
        e = O[i]
        sl, tp, best = e - side * d, e + side * 2 * d, e
        x, k = None, i
        for k in range(i, min(i + MAX_BARS, len(O))):
            if side > 0:
                if L[k] <= sl:
                    x = min(O[k], sl) if k > i else sl
                    break
                if H[k] >= tp:
                    x = tp
                    break
                best = max(best, H[k])
                if best - e >= d:
                    sl = max(sl, best - d)
            else:
                if H[k] >= sl:
                    x = max(O[k], sl) if k > i else sl
                    break
                if L[k] <= tp:
                    x = tp
                    break
                best = min(best, L[k])
                if e - best >= d:
                    sl = min(sl, best + d)
        if x is None:
            x = C[k]
        r = side * (x / e - 1)
        if costs:
            r -= COST_F
            n = int(nights_vec(pd.DatetimeIndex([t[i]]), pd.DatetimeIndex([t[k]]))[0])
            r += n * SWAP[side]
        res[t[i]] = r / (d / e)
        busy = k
    return pd.Series(res, dtype=float)


def splits(r):
    y = r.index.year
    return {"ontwikkeling": summ(r[y <= 2014]), "validatie": summ(r[(y >= 2015) & (y <= 2019)]),
            "test": summ(r[y >= 2020])}


def main(gold, silver):
    req = teller.register("ronde25_uursweep", 3, "2026-12-16")
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    res = {"vereiste_t": round(req, 2), "hypothesen": {}}
    for v, name in (("A", "H25A_basis"), ("B", "H25B_staartje"), ("C", "H25C_uitputting")):
        m15, su = setups(g, v)
        r = simulate(m15, su)
        sp = splits(r)
        a, b = verdict(sp, req)
        m15s, sus = setups(s, v)
        zs = summ(simulate(m15s, sus, costs=False))
        res["hypothesen"][name] = {**sp, "zilver_bruto": zs, "route_A": a, "route_B": b,
                                   "geslaagd": bool((a or b) and zs.get("gem_pct", -1) > 0)}
        print(name, {k: (x.get("n"), x.get("t"), x.get("gem_pct")) for k, x in sp.items()}, "zilver", zs.get("gem_pct"),
              flush=True)
    res["geslaagd"] = [k for k, v in res["hypothesen"].items() if v["geslaagd"]]
    (Path(__file__).with_name("data") / "ronde25_uitslag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("vereiste t", round(req, 2), "geslaagd:", res["geslaagd"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
