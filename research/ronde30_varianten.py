"""Ronde 30 — varianten op de trendlijn/support-methode (vooraf vastgelegd: research/prereg_ronde30_trendlijn_varianten.md).
Gebruik: python -m research.ronde30_varianten <goud_M1> <zilver_M1_schoon>"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde29_trendlijn import GOLD_COST, K, h1, pf


def prep(b):
    o, h, l, c = (b[k].to_numpy() for k in "ohlc")
    n = len(b)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    ph, pl = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(K, n - K):
        wh, wl = h[i - K:i + K + 1], l[i - K:i + K + 1]
        ph[i] = h[i] == wh.max() and (wh == h[i]).sum() == 1
        pl[i] = l[i] == wl.min() and (wl == l[i]).sum() == 1
    d1 = b.c.resample("1D").last().dropna()
    ema = d1.ewm(span=50, adjust=False).mean()
    up = (d1 > ema).astype(float)
    # vorige afgeronde dag: waarde van dag D geldt pas vanaf dag D+1
    up_prev = up.shift(1)
    day = b.index.normalize()
    trend = up_prev.reindex(day).to_numpy()            # 1 = boven EMA50, 0 = eronder, nan = onbekend
    rng = np.maximum(h - l, 1e-12)
    lower = (np.minimum(o, c) - l) / rng
    upper = (h - np.maximum(o, c)) / rng
    pos = (c - l) / rng
    return dict(t=b.index, o=o, h=h, l=l, c=c, atr=atr, ph=ph, pl=pl, trend=trend, lower=lower, upper=upper,
                pos=pos, hour=b.index.hour.to_numpy(), n=n)


def run(P, cost, T, W, R, S, D, buy_only):
    t, o, h, l, c, atr = P["t"], P["o"], P["h"], P["l"], P["c"], P["atr"]
    n = P["n"]
    out = []
    for side in ((1,) if buy_only else (1, -1)):
        lows, tops, setup, used, free = [], [], None, set(), 0
        for j in range(K, n - 1):
            p = j - K
            if side > 0:
                if P["pl"][p]:
                    lows.append((p, l[p]))
                if P["ph"][p]:
                    tops.append((p, h[p]))
            else:
                if P["ph"][p]:
                    lows.append((p, h[p]))
                if P["pl"][p]:
                    tops.append((p, l[p]))
            if len(lows) >= 2 and tops and (setup is None or setup[2] != lows[-1][0]):
                (p1, v1), (p2, v2) = lows[-2], lows[-1]
                tg = tops[-1][1]
                good = (side > 0 and v2 > v1 and tg > v2) or (side < 0 and v2 < v1 and tg < v2)
                if good and W:
                    good = (P["lower"][p2] if side > 0 else P["upper"][p2]) >= 0.5
                setup = (p1, v1, p2, v2) if good else None
            if setup is None or j < free or setup[2] in used or not np.isfinite(atr[j]):
                continue
            p1, v1, p2, v2 = setup
            if j <= p2 + K:
                continue
            line = v1 + (v2 - v1) * (j - p1) / (p2 - p1)
            tg = tops[-1][1]
            zone = v2 + 0.25 * (tg - v2)
            if side > 0:
                if c[j] < v2:
                    used.add(p2)
                    continue
                ok = l[j] <= max(zone, line) and c[j] > line and c[j] > v2
            else:
                if c[j] > v2:
                    used.add(p2)
                    continue
                ok = h[j] >= min(zone, line) and c[j] < line and c[j] < v2
            if not ok:
                continue
            if T:
                tr = P["trend"][j]
                if not np.isfinite(tr) or (side > 0 and tr != 1) or (side < 0 and tr != 0):
                    continue
            if R:
                if side > 0 and not (P["pos"][j] >= 2 / 3 and P["lower"][j] >= 0.4):
                    continue
                if side < 0 and not (P["pos"][j] <= 1 / 3 and P["upper"][j] >= 0.4):
                    continue
            if S and not 7 <= P["hour"][j] < 17:
                continue
            e = j + 1
            px = o[e]
            stop = v2 - side * 0.1 * atr[j]
            risk = (px - stop) * side
            if risk <= 0:
                continue
            if D == "high":
                tgt = tg
                if (tgt - px) * side < risk:
                    continue
            else:
                tgt = px + side * (2 if D == "2R" else 3) * risk
            used.add(p2)
            ex, last, k = None, min(e + 47, n - 1), e
            for k in range(e, last + 1):
                if (side > 0 and l[k] <= stop) or (side < 0 and h[k] >= stop):
                    ex = stop
                    break
                if (side > 0 and h[k] >= tgt) or (side < 0 and l[k] <= tgt):
                    ex = tgt
                    break
            ex = c[last] if ex is None else ex
            out.append((t[e], side, (side * (ex - px) / px - cost(px)) * 100))
            free = k + 1
    out.sort(key=lambda x: x[0])
    return out


def years(rows, a, b):
    return [r[2] for r in rows if a <= r[0].year <= b]


def main(gold, silver):
    grid = list(itertools.product([0, 1], [0, 1], [0, 1], [0, 1], ["high", "2R", "3R"], [0, 1]))
    req = teller.register("ronde30_trendlijn_varianten", len(grid), "2026-12-19")
    bg = h1(gold)
    Pdev = prep(bg[bg.index < pd.Timestamp("2015-01-01", tz="UTC")])
    gcost = lambda px: GOLD_COST
    table = []
    for T, W, R, S, D, B in grid:
        rows = run(Pdev, gcost, T, W, R, S, D, B)
        s = summ([r[2] for r in rows])
        table.append({"T": T, "W": W, "R": R, "S": S, "D": D, "alleen_koop": B, **s})
    ok = [x for x in table if x.get("n", 0) >= 150 and x.get("t") is not None]
    best = max(ok, key=lambda x: x["t"])
    print("BESTE op ontwikkeling:", json.dumps(best), flush=True)
    top5 = sorted(ok, key=lambda x: -x["t"])[:5]
    args = (best["T"], best["W"], best["R"], best["S"], best["D"], best["alleen_koop"])
    full = run(prep(bg), gcost, *args)
    val, tst = summ(years(full, 2015, 2019)), summ(years(full, 2020, 2024))
    pf_a, pf_b = pf(years(full, 2015, 2020)), pf(years(full, 2021, 2024))
    z = summ([r[2] for r in run(prep(h1(silver)), lambda px: 0.0, *args)])
    passed = bool(val.get("t", -9) >= 1.65 and val.get("gem_pct", -1) > 0 and tst.get("t", -9) >= 1.65
                  and tst.get("gem_pct", -1) > 0 and (pf_a or 0) >= 1.30 and (pf_b or 0) >= 1.30 and z.get("gem_pct", -1) > 0)
    res = {"vereiste_t_teller": round(req, 2), "gekozen": best, "top5_ontwikkeling": top5,
           "ontwikkeling_volle_data": summ(years(full, 2003, 2014)), "validatie": val, "test": tst,
           "pf_2015_2020": pf_a, "pf_2021_2024": pf_b, "zilver_bruto": z, "geslaagd": passed,
           "alle_varianten_ontwikkeling": table}
    Path("research/data/ronde30_uitslag.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "alle_varianten_ontwikkeling"}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
