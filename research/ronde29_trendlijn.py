"""Ronde 29 — methode eigenaar: laatste high/low H1, supportgebied, trendlijn langs de lows.
Vooraf vastgelegd: research/prereg_ronde29_trendlijn_support.md
Gebruik: python -m research.ronde29_trendlijn <goud_M1> <zilver_M1_schoon>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde16 import verdict

GOLD_COST = 0.32 / 3650
K = 3          # candles links/rechts voor een swingpunt


def h1(path):
    d = pd.read_csv(path, usecols=[0, 1, 2, 3, 4])
    d.columns = ["t", "o", "h", "l", "c"]
    d["t"] = pd.to_datetime(d["t"], utc=True)
    d = d.drop_duplicates("t").sort_values("t").set_index("t")
    d = d[d.index < pd.Timestamp("2025-01-01", tz="UTC")]
    return d.resample("1h").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()


def run(b, cost):
    t = b.index
    o, h, l, c = (b[k].to_numpy() for k in "ohlc")
    n = len(b)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    piv_hi = np.zeros(n, bool)
    piv_lo = np.zeros(n, bool)
    for i in range(K, n - K):
        w_h, w_l = h[i - K:i + K + 1], l[i - K:i + K + 1]
        piv_hi[i] = h[i] == w_h.max() and (w_h == h[i]).sum() == 1
        piv_lo[i] = l[i] == w_l.min() and (w_l == l[i]).sum() == 1
    out = []
    for side in (1, -1):
        lows = []          # bevestigde swingpunten in de 'steun'-richting (lows voor koop, highs voor verkoop)
        tops = []          # de andere kant (doel)
        setup, used, free = None, set(), 0
        for j in range(K, n - 1):
            p = j - K      # wordt nu bevestigd
            if side > 0:
                if piv_lo[p]:
                    lows.append((p, l[p]))
                if piv_hi[p]:
                    tops.append((p, h[p]))
            else:
                if piv_hi[p]:
                    lows.append((p, h[p]))
                if piv_lo[p]:
                    tops.append((p, l[p]))
            if len(lows) >= 2 and tops and (setup is None or setup[2] != lows[-1][0]):
                (p1, v1), (p2, v2) = lows[-2], lows[-1]
                tgt = tops[-1][1]
                if (side > 0 and v2 > v1 and tgt > v2) or (side < 0 and v2 < v1 and tgt < v2):
                    setup = (p1, v1, p2, v2)
                else:
                    setup = None
            if setup is None or j < free or setup[2] in used or not np.isfinite(atr[j]):
                continue
            p1, v1, p2, v2 = setup
            if j <= p2 + K:
                continue
            line = v1 + (v2 - v1) * (j - p1) / (p2 - p1)
            tgt = tops[-1][1]
            zone = v2 + 0.25 * (tgt - v2)
            if side > 0:
                if c[j] < v2:                       # bodem gebroken → opzet vervalt
                    used.add(p2)
                    continue
                touch = l[j] <= max(zone, line)
                ok = touch and c[j] > line and c[j] > v2
            else:
                if c[j] > v2:
                    used.add(p2)
                    continue
                touch = h[j] >= min(zone, line)
                ok = touch and c[j] < line and c[j] < v2
            if not ok:
                continue
            e = j + 1
            px = o[e]
            stop = v2 - side * 0.1 * atr[j]
            risk = (px - stop) * side
            if risk <= 0 or (tgt - px) * side < risk:
                continue
            used.add(p2)
            ex, last = None, min(e + 47, n - 1)
            for k in range(e, last + 1):
                if (side > 0 and l[k] <= stop) or (side < 0 and h[k] >= stop):
                    ex = stop
                    break
                if (side > 0 and h[k] >= tgt) or (side < 0 and l[k] <= tgt):
                    ex = tgt
                    break
                last = k
            ex = c[last] if ex is None else ex
            r_pct = (side * (ex - px) / px - cost(px)) * 100
            out.append((t[e], side, r_pct, (side * (ex - px) - cost(px) * px) / risk))
            free = k + 1
    out.sort(key=lambda x: x[0])
    return out


def pf(xs):
    xs = np.asarray(xs, float)
    w, lo = xs[xs > 0].sum(), -xs[xs < 0].sum()
    return round(float(w / lo), 3) if lo > 0 else None


def split(rows):
    s = pd.Series([r[2] for r in rows], index=pd.DatetimeIndex([r[0] for r in rows]))
    rr = pd.Series([r[3] for r in rows], index=s.index)
    y = s.index.year
    res = {"ontwikkeling": summ(s[y <= 2014]), "validatie": summ(s[(y >= 2015) & (y <= 2019)]),
           "test": summ(s[y >= 2020])}
    res["pf_tm2020"], res["pf_2021_2024"] = pf(s[y <= 2020]), pf(s[y >= 2021])
    res["gem_R"] = round(float(rr.mean()), 3) if len(rr) else None
    res["koop_n"], res["verkoop_n"] = int(sum(1 for r in rows if r[1] > 0)), int(sum(1 for r in rows if r[1] < 0))
    res["koop_gem_pct"] = round(float(np.mean([r[2] for r in rows if r[1] > 0] or [np.nan])), 4)
    res["verkoop_gem_pct"] = round(float(np.mean([r[2] for r in rows if r[1] < 0] or [np.nan])), 4)
    return res


def main(gold, silver):
    req = teller.register("ronde29_trendlijn_support", 1, "2026-12-19")
    g = run(h1(gold), lambda px: GOLD_COST)
    sp = split(g)
    a, b = verdict(sp, req)
    z = summ([r[2] for r in run(h1(silver), lambda px: 0.0)])
    ok = bool((a or b) and (sp["pf_tm2020"] or 0) >= 1.30 and (sp["pf_2021_2024"] or 0) >= 1.30 and z.get("gem_pct", -1) > 0)
    res = {"vereiste_t": round(req, 2), "goud": sp, "route_A": a, "route_B": b, "zilver_bruto": z, "geslaagd": ok,
           "goud_bruto": summ([r[2] + GOLD_COST * 100 for r in g])}
    print(json.dumps(res, indent=1, default=str))
    Path("research/data/ronde29_uitslag.json").write_text(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
