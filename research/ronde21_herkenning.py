"""Ronde 21 — herkenningsmechanismen (vooraf vastgelegd: research/prereg_ronde21_herkenning.md).

H21A grafiekvormen (Lo-Mamaysky-Wang 2000), H21B naaste buren / analoge voorspelling, H21C beeldlezer licht.
Gebruik: python -m research.ronde21_herkenning <goud_M1.csv> <zilver_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from research import teller
from research.edge_scan6 import summ
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde16 import verdict
from research.ronde19 import COST_F, SWAP, bars, nights_vec

HOLD = 8
TFS = {"H1": "1h", "H4": "4h"}
VORMEN = ("HS", "IHS", "BTOP", "BBOT", "TTOP", "TBOT", "RTOP", "RBOT")
RICHTING = {"HS": -1, "BTOP": -1, "TTOP": -1, "RTOP": -1, "IHS": 1, "BBOT": 1, "TBOT": 1, "RBOT": 1}
WIN, LAG, BW, TOL = 35, 3, 1.5, 0.15


def trades(b, idx, side, costs=True):
    """Signaal op slot van candle idx → instap open idx+1, uit open idx+1+HOLD. Rendement in %."""
    O = b["open"].to_numpy()
    ok = idx + 1 + HOLD < len(O)
    idx, side = idx[ok], side[ok]
    e, x = O[idx + 1], O[idx + 1 + HOLD]
    r = side * (x / e - 1)
    if costs:
        nt = nights_vec(b.index[idx + 1], b.index[idx + 1 + HOLD])
        r = r - COST_F + nt * np.where(side > 0, SWAP[1], SWAP[-1])
    return pd.Series(r * 100, index=b.index[idx + 1])


def no_overlap(idx):
    out, last = [], -10**9
    for i in sorted(idx):
        if i - last >= HOLD:
            out.append(i)
            last = i
    return np.array(out, int)


def splits(r):
    y = r.index.year
    return {"ontwikkeling": summ(r[y <= 2014]), "validatie": summ(r[(y >= 2015) & (y <= 2019)]),
            "test": summ(r[y >= 2020])}


# ---------- H21A: Lo-Mamaysky-Wang ----------
def _kernel():
    i = np.arange(WIN)
    k = np.exp(-0.5 * ((i[:, None] - i[None, :]) / BW) ** 2)
    return k / k.sum(1, keepdims=True)


def _classify(E, kinds, tol):
    """E = 5 extreme waarden, kinds[0] = +1 (top) of -1 (bodem)."""
    e1, e2, e3, e4, e5 = E
    near = lambda a, b, t: abs(a - (a + b) / 2) <= t
    if kinds[0] > 0:
        if e3 > e1 and e3 > e5 and near(e1, e5, tol) and near(e2, e4, tol):
            return "HS"
        if e1 < e3 < e5 and e2 > e4:
            return "BTOP"
        if e1 > e3 > e5 and e2 < e4:
            return "TTOP"
        tops, bots = (e1, e3, e5), (e2, e4)
        if (max(abs(v - np.mean(tops)) for v in tops) <= tol / 2 and max(abs(v - np.mean(bots)) for v in bots) <= tol / 2
                and min(tops) > max(bots)):
            return "RTOP"
    else:
        if e3 < e1 and e3 < e5 and near(e1, e5, tol) and near(e2, e4, tol):
            return "IHS"
        if e1 > e3 > e5 and e2 < e4:
            return "BBOT"
        if e1 < e3 < e5 and e2 > e4:
            return "TBOT"
        bots, tops = (e1, e3, e5), (e2, e4)
        if (max(abs(v - np.mean(bots)) for v in bots) <= tol / 2 and max(abs(v - np.mean(tops)) for v in tops) <= tol / 2
                and min(tops) > max(bots)):
            return "RBOT"
    return None


def lmw_signals(b):
    C, H, L = (b[k].to_numpy() for k in ("close", "high", "low"))
    n = len(C)
    W = _kernel()
    win = sliding_window_view(C, WIN)          # rij j = candles j .. j+34
    S = win @ W.T
    Hw, Lw = sliding_window_view(H, WIN), sliding_window_view(L, WIN)
    d = np.sign(np.diff(S, axis=1))
    seen, sig = set(), {v: [] for v in VORMEN}
    for j in range(len(S)):
        t = j + WIN - 1 + LAG                  # candle waarop we beslissen
        if t >= n:
            break
        dj = d[j]
        ch = np.nonzero((dj[:-1] != dj[1:]) & (dj[:-1] != 0) & (dj[1:] != 0))[0] + 1
        if len(ch) < 5:
            continue
        ch = ch[-5:]
        kinds = [1 if dj[c - 1] > 0 else -1 for c in ch]
        E = []
        for c, k in zip(ch, kinds):
            lo_, hi_ = max(c - 1, 0), min(c + 2, WIN)
            E.append(Hw[j, lo_:hi_].max() if k > 0 else Lw[j, lo_:hi_].min())
        tol = TOL * (Hw[j].max() - Lw[j].min())
        v = _classify(E, kinds, tol)
        if v:
            key = (v, tuple(int(j + c) for c in ch))
            if key not in seen:
                seen.add(key)
                sig[v].append(t)
    return {v: no_overlap(np.array(ix, int)) for v, ix in sig.items()}


# ---------- H21B: naaste buren ----------
def _feat(b, n_ret=24):
    C, H, L = (b[k].to_numpy() for k in ("close", "high", "low"))
    pc = np.r_[np.nan, C[:-1]]
    tr = np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    dc = np.r_[np.nan, np.diff(C)]
    X = sliding_window_view(dc, n_ret)
    X = np.vstack([np.full((n_ret - 1, n_ret), np.nan), X]) / atr[:, None]
    return X


def knn_signals(b, k=50, agree=0.6):
    from sklearn.neighbors import NearestNeighbors
    O = b["open"].to_numpy()
    n = len(O)
    X = _feat(b)
    fwd = np.full(n, np.nan)
    fwd[: n - 1 - HOLD] = O[1 + HOLD:] / O[1: n - HOLD] - 1
    years = b.index.year.to_numpy()
    idx_all, side_all = [], []
    for Y in range(2005, 2025):
        tr_ok = (years < Y) & np.isfinite(X).all(1) & np.isfinite(fwd)
        tr_ok &= np.r_[np.arange(n) + 1 + HOLD < np.searchsorted(years, Y)]  # vervolg ligt vóór jaar Y
        q = np.nonzero((years == Y) & np.isfinite(X).all(1))[0]
        q = q[(q - q[0]) % HOLD == 0] if len(q) else q
        if tr_ok.sum() < 1000 or not len(q):
            continue
        nn = NearestNeighbors(n_neighbors=k).fit(X[tr_ok])
        _, nb = nn.kneighbors(X[q])
        f = fwd[tr_ok][nb]
        up = (f > 0).mean(1)
        side = np.where((f.mean(1) > 0) & (up >= agree), 1, np.where((f.mean(1) < 0) & (1 - up >= agree), -1, 0))
        idx_all.append(q[side != 0])
        side_all.append(side[side != 0])
    return np.concatenate(idx_all), np.concatenate(side_all)


# ---------- H21C: beeldlezer licht ----------
def _image(b, w=20):
    a = np.stack([b[k].to_numpy() for k in ("open", "high", "low", "close")], 1)
    Hw = sliding_window_view(b["high"].to_numpy(), w).max(1)
    Lw = sliding_window_view(b["low"].to_numpy(), w).min(1)
    A = sliding_window_view(a, w, axis=0)            # (n-w+1, 4, w)
    rng = np.where(Hw > Lw, Hw - Lw, np.nan)
    img = (A - Lw[:, None, None]) / rng[:, None, None]
    img = img.transpose(0, 2, 1).reshape(len(img), -1)
    return np.vstack([np.full((w - 1, 4 * w), np.nan), img])


def mlp_fit(b):
    from sklearn.neural_network import MLPClassifier
    O = b["open"].to_numpy()
    n = len(O)
    X = _image(b)
    fwd = np.full(n, np.nan)
    fwd[: n - 1 - HOLD] = O[1 + HOLD:] / O[1: n - HOLD] - 1
    y = b.index.year.to_numpy()
    tr = np.nonzero((y <= 2014) & np.isfinite(X).all(1) & np.isfinite(fwd))[0][::HOLD]
    m = MLPClassifier(hidden_layer_sizes=(32,), random_state=7, max_iter=300, early_stopping=True)
    m.fit(X[tr], (fwd[tr] > 0).astype(int))
    return m


def mlp_signals(m, b):
    X = _image(b)
    ok = np.isfinite(X).all(1)
    idx = np.nonzero(ok)[0]
    idx = idx[(idx - idx[0]) % HOLD == 0]
    p = m.predict_proba(X[idx])[:, 1]
    side = np.where(p > 0.55, 1, np.where(p < 0.45, -1, 0))
    return idx[side != 0], side[side != 0]


def main(gold, silver):
    req_t = teller.register("ronde21_herkenning", 20, "2026-12-15")
    g = load(gold, end="2024-12-01")
    s = clean(load(silver, end="2024-12-01"))
    res = {"vereiste_t": round(req_t, 2), "hypothesen": {}}
    for tf, rule in TFS.items():
        bg, bs = bars(g, rule), bars(s, rule)
        sg, ss = lmw_signals(bg), lmw_signals(bs)
        for v in VORMEN:
            ix = sg[v]
            r = trades(bg, ix, np.full(len(ix), RICHTING[v]))
            sp = splits(r)
            a, b_ = verdict(sp, req_t)
            zil = summ(trades(bs, ss[v], np.full(len(ss[v]), RICHTING[v]), costs=False))
            res["hypothesen"][f"H21A_{tf}_{v}"] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b_,
                                                   "geslaagd": bool((a or b_) and zil.get("gem_pct", -1) > 0)}
        ix, sd = knn_signals(bg)
        r = trades(bg, ix, sd)
        sp = splits(r)
        a, b_ = verdict(sp, req_t)
        ixs, sds = knn_signals(bs)
        zil = summ(trades(bs, ixs, sds, costs=False))
        res["hypothesen"][f"H21B_{tf}_buren"] = {**sp, "zilver_bruto": zil, "route_A": a, "route_B": b_,
                                                 "geslaagd": bool((a or b_) and zil.get("gem_pct", -1) > 0)}
        m = mlp_fit(bg)
        ix, sd = mlp_signals(m, bg)
        r = trades(bg, ix, sd)
        sp = splits(r)
        oos = summ(r[r.index.year >= 2015])
        ixs, sds = mlp_signals(m, bs)
        rs = trades(bs, ixs, sds, costs=False)
        zil = summ(rs[rs.index.year >= 2015])
        ok = bool(sp["validatie"].get("t", 0) >= 1.65 and sp["test"].get("t", 0) >= 1.65
                  and oos.get("t", 0) >= req_t and zil.get("gem_pct", -1) > 0)
        res["hypothesen"][f"H21C_{tf}_beeld"] = {**sp, "val_test_samen": oos, "zilver_bruto_oos": zil,
                                                 "geslaagd": ok}
        print(tf, "klaar", flush=True)
    res["geslaagd"] = [k for k, v in res["hypothesen"].items() if v["geslaagd"]]
    out = Path(__file__).with_name("data") / "ronde21_uitslag.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: {kk: (vv.get("t"), vv.get("n"), vv.get("gem_pct")) for kk, vv in v.items()
                          if isinstance(vv, dict)} for k, v in res["hypothesen"].items()}, indent=0))
    print("vereiste t", round(req_t, 2), "geslaagd:", res["geslaagd"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
