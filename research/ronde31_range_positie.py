"""Ronde 31 — positie in de range (24u/12u/4u/15m) → uitkomst van de AI-opzet (stop 0,5 %, doel 2R).
Vooraf vastgelegd: research/prereg_ronde31_range_positie.md
Gebruik: python -m research.ronde31_range_positie <XAUUSD.txt (Forex Tester M1)> [uitvoer.json]"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd

from research import teller

STOP = 0.005
RR = 2.0
MAX_BARS = 48 * 60
COST = 0.32 / 3650
WINDOWS = {"24u": "24h", "12u": "12h", "4u": "4h", "15m": "15min"}
MINUTES = {"24u": 1440, "12u": 720, "4u": 240, "15m": 15}
VAKKEN = (("laag", 0.0, 0.3), ("midden", 0.3, 0.7), ("hoog", 0.7, 1.0001))


def load(path) -> pd.DataFrame:
    d = pd.read_csv(path, usecols=[1, 2, 3, 4, 5, 6], header=0, names=["d", "tm", "o", "h", "l", "c"],
                    dtype={"d": str, "tm": str})
    d.index = pd.to_datetime(d.d + d.tm.str.zfill(6), format="%Y%m%d%H%M%S", utc=True)
    return d[["o", "h", "l", "c"]].sort_index()[lambda x: ~x.index.duplicated()]


def exits(h, l, c, idx, side):
    """Per instap-index: (uitstap-index, R na kosten)."""
    n = len(c)
    out_i, out_r = np.empty(len(idx), np.int64), np.empty(len(idx))
    for k, i in enumerate(idx):
        e = c[i]
        sl, tp = e * (1 - side * STOP), e * (1 + side * RR * STOP)
        j1 = min(n, i + 1 + MAX_BARS)
        hh, ll = h[i + 1:j1], l[i + 1:j1]
        hit_sl = (ll <= sl) if side > 0 else (hh >= sl)
        hit_tp = (hh >= tp) if side > 0 else (ll <= tp)
        a = int(np.argmax(hit_sl)) if hit_sl.any() else 10 ** 9
        b = int(np.argmax(hit_tp)) if hit_tp.any() else 10 ** 9
        if a == b == 10 ** 9:
            j, x = j1 - 1, c[j1 - 1]
        elif a <= b:                    # zelfde minuut → stop (voorzichtig)
            j, x = i + 1 + a, sl
        else:
            j, x = i + 1 + b, tp
        out_i[k], out_r[k] = j, (side * (x - e) - COST * e) / (STOP * e)
    return out_i, out_r


def summ(r):
    r = np.asarray(r, float)
    if len(r) < 3:
        return {"n": int(len(r))}
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 3),
            "t": round(float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))), 2),
            "PF": round(float(gw / gl), 2) if gl else None, "doel_pct": round(float((r > 1).mean() * 100), 1)}


def main(path, out=None):
    req = teller.register("ronde31_range_positie", 24, "2026-12-19")
    m = load(path)
    t = m.index
    h, l, c = (m[k].to_numpy() for k in "hlc")
    # instapmomenten: laatste M1-candle van elk uur
    hour = t.floor("1h")
    last = np.flatnonzero(np.r_[hour[1:] != hour[:-1], True])
    last = last[last < len(c) - 2]
    res = {"vereiste_t": round(req, 2), "data": f"{t[0]:%Y-%m-%d} t/m {t[-1]:%Y-%m-%d}", "cellen": {}}
    ex = {s: exits(h, l, c, last, s) for s in (1, -1)}
    yr = t[last].year
    for w, span in WINDOWS.items():
        hi = m.h.rolling(span).max().to_numpy()[last]
        lo = m.l.rolling(span).min().to_numpy()[last]
        cnt = m.c.rolling(span).count().to_numpy()[last]
        ok = (cnt >= 0.8 * MINUTES[w]) & (hi > lo)
        p = np.where(ok, (c[last] - lo) / np.where(hi > lo, hi - lo, 1), np.nan)
        for side, sname in ((1, "BUY"), (-1, "SELL")):
            xi, xr = ex[side]
            for vak, a, b in VAKKEN:
                sel = np.flatnonzero(ok & (p >= a) & (p < b))
                free, take = -1, []
                for k in sel:                      # één positie tegelijk per cel
                    if last[k] > free:
                        take.append(k)
                        free = xi[k]
                take = np.array(take, int)
                r, y = xr[take], yr[take]
                cel = {"alles": summ(r), "tm2020": summ(r[y <= 2020]), "vanaf2021": summ(r[y >= 2021]),
                       "2026": summ(r[y == 2026])}
                a1, a2 = cel["tm2020"], cel["vanaf2021"]
                cel["voorsprong"] = bool(a1.get("PF") and a2.get("PF") and a1["PF"] >= 1.3 and a2["PF"] >= 1.3
                                         and a1["gem_R"] > 0 and a2["gem_R"] > 0
                                         and abs(cel["alles"].get("t", 0)) >= req)
                res["cellen"][f"{w} {sname} {vak}"] = cel
                print(f"{w:>3} {sname:4} {vak:6} | alles {cel['alles']} | t/m2020 PF {a1.get('PF')} | "
                      f"vanaf2021 PF {a2.get('PF')} gem {a2.get('gem_R')} | 2026 {cel['2026']} | "
                      f"{'VOORSPRONG' if cel['voorsprong'] else '-'}", flush=True)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
