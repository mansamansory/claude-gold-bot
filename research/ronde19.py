"""Ronde 19 — tijdframe-raster (vooraf vastgelegd: research/prereg_ronde19.md)."""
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

COST_F = 0.32 / 3650
SWAP = {1: -0.766 / 3650, -1: 0.251 / 3650}
TFS = {"M5": "5min", "M15": "15min", "M30": "30min", "H1": "1h", "H4": "4h", "D1": "1D"}


def bars(m, rule):
    b = m.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return b[b.index.weekday < 5] if rule == "1D" else b


def nights_vec(t0, t1):
    d0 = t0.normalize().to_numpy().astype("datetime64[D]")
    d1 = t1.normalize().to_numpy().astype("datetime64[D]")
    n = np.busday_count(d0 + 1, d1 + 1, weekmask="1111100") if len(d0) else np.array([])
    wed = np.busday_count(d0 + 1, d1 + 1, weekmask="0001000") if len(d0) else np.array([])
    return n + 2 * wed


def cell(b, fam, mode, costs=True):
    O, H, L, C = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    n = len(C)
    if fam == "MOM":
        prev = np.r_[np.full(12, np.nan), C[:-12]]
        sig = np.sign(C - prev)
    elif fam == "RANGE":
        hi = pd.Series(H).rolling(12).max().to_numpy()
        lo = pd.Series(L).rolling(12).min().to_numpy()
        p = (C - lo) / np.where(hi > lo, hi - lo, np.nan)
        sig = np.where(p > 0.9, 1, np.where(p < 0.1, -1, 0))
    else:
        pc = np.r_[np.nan, C[:-1]]
        tr = np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))
        atr = pd.Series(tr).rolling(14).mean().shift(1).to_numpy()
        body = C - O
        sig = np.where(np.abs(body) > 2 * atr, np.sign(body), 0)
    sig = np.nan_to_num(sig) * (1 if mode == "mee" else -1)
    idx = np.arange(0, n - 5, 4)
    idx = idx[sig[idx] != 0]
    side = sig[idx]
    e, x = O[idx + 1], O[idx + 5]
    r = side * (x / e - 1)
    if costs:
        t0, t1 = b.index[idx + 1], b.index[idx + 5]
        nt = nights_vec(t0, t1)
        r = r - COST_F + nt * np.where(side > 0, SWAP[1], SWAP[-1])
    return pd.Series(r * 100, index=b.index[idx + 1])


def main(gold, silver):
    req_t = teller.register("ronde19_tijdframe_raster", 36, "2026-12-15")
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    res = {"vereiste_t": round(req_t, 2), "cellen": {}}
    for tf, rule in TFS.items():
        bg, bs = bars(g, rule), bars(s, rule)
        for fam in ("MOM", "RANGE", "GROOT"):
            for mode in ("mee", "tegen"):
                r = cell(bg, fam, mode)
                y = r.index.year
                sp = {"ontwikkeling": summ(r[y <= 2014]), "validatie": summ(r[(y >= 2015) & (y <= 2019)]),
                      "test": summ(r[y >= 2020])}
                a, b_ = verdict(sp, req_t)
                zil = summ(cell(bs, fam, mode, costs=False))
                res["cellen"][f"{tf}_{fam}_{mode}"] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b_,
                                                       "geslaagd": bool((a or b_) and zil.get("gem_pct", -1) > 0)}
        print(tf, "klaar", flush=True)
    Path("research/data/ronde19_resultaat.json").write_text(json.dumps(res, indent=1, default=str))
    print("vereiste_t", res["vereiste_t"])
    for k, v in res["cellen"].items():
        print(f"{k:18s} ontw {v['ontwikkeling'].get('gem_pct',0):+.4f} t {v['ontwikkeling'].get('t',0):+.2f} | "
              f"val {v['validatie'].get('gem_pct',0):+.4f} t {v['validatie'].get('t',0):+.2f} | "
              f"test {v['test'].get('gem_pct',0):+.4f} t {v['test'].get('t',0):+.2f} | zil {v['zilver_bruto'].get('gem_pct',0):+.4f}"
              f" {'GESLAAGD' if v['geslaagd'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
