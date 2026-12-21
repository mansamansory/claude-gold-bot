"""Ronde 39 — kantoor 2: Goud_GroteBar EA nagebouwd (prereg: research/prereg_ronde39_kantoor2_grotebar.md)."""
import json
import sys

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde29_trendlijn import pf

COST = 0.32 / 3650
SWAP = -0.766 / 3650


def h4(path):
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"])
    t = pd.to_datetime(d.open_utc, utc=True)
    d.index = t.dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)   # servertijd
    d = d[~d.index.duplicated()].sort_index().drop(columns="open_utc")
    return d.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def run(b, slm, tpm, max_bars, rnd=None):
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = b.index
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    a20 = pd.Series(tr).rolling(20).mean().to_numpy()
    a14 = pd.Series(tr).rolling(14).mean().to_numpy()
    low30 = pd.Series(l).rolling(30).min().to_numpy()
    out, i, n, lastday = [], 31, len(c), None
    while i < n - 1:
        j = i - 1                                   # laatst gesloten candle
        if rnd is not None:
            sig = rnd[i]
        else:
            sig = c[j] - o[j] > 1.75 * a20[j]
        if not sig or not np.isfinite(a14[j]) or t[i].date() == lastday:
            i += 1
            continue
        px = o[i]
        sl, tp = px - slm * a14[j], px + tpm * a14[j]
        lastday = t[i].date()
        ex, k = None, i
        while k < n:
            if l[k] <= sl:
                ex = sl
                break
            if h[k] >= tp:
                ex = tp
                break
            # bij opening van candle k+1: vroege uitstap
            if k + 1 < n:
                if c[k] < low30[k - 1] or (max_bars and k + 1 - i >= max_bars):
                    ex, k = o[k + 1], k + 1
                    break
            k += 1
        if ex is None:
            break
        nights = max(0, (t[min(k, n - 1)].normalize() - t[i].normalize()).days)
        wed = sum(1 for d in pd.date_range(t[i].normalize(), periods=nights) if d.weekday() == 2) if nights else 0
        r = ex / px - 1 - COST + SWAP * (nights + 2 * wed)
        out.append((t[i], r * 100, r * px / (slm * a14[j])))
        i = k + 1
    return out


def per(rows, a, b):
    return [x for x in rows if pd.Timestamp(a) <= x[0] < pd.Timestamp(z if False else b)]


def stats(rows):
    s = summ([x[1] for x in rows])
    if rows:
        s["gem_R"] = round(float(np.mean([x[2] for x in rows])), 3)
    return s


def main(gold):
    req = teller.register("ronde39_kantoor2_grotebar", 2, "2026-12-21")
    b = h4(gold)
    P = {"ontwikkeling_2003_14": ("2003", "2015"), "validatie_2015_19": ("2015", "2020"),
         "test_2020_24": ("2020", "2025"), "kluis_2025_26": ("2025", "2027"), "vanaf_2018": ("2018", "2027")}
    res = {"vereiste_t": round(req, 2)}
    rng = np.random.default_rng(39)
    for name, (slm, tpm, mb) in {"S_broncode": (2.3, 1.6, 12), "L_leesmij": (2.2, 1.5, 0)}.items():
        rows = run(b, slm, tpm, mb)
        r = {k: stats(per(rows, a, z)) for k, (a, z) in P.items()}
        r["pf_tm_2020"] = pf([x[1] for x in per(rows, "2003", "2021")])
        r["pf_vanaf_2021"] = pf([x[1] for x in per(rows, "2021", "2027")])
        r["per_jaar_R"] = {str(y): round(float(sum(x[2] for x in rows if x[0].year == y)), 1)
                           for y in range(2003, 2027)}
        # willekeurige koop: zelfde aantal signalen, willekeurige candles, zelfde uitstap (20 herhalingen)
        sims = []
        for _ in range(20):
            m = np.zeros(len(b), bool)
            m[rng.choice(np.arange(32, len(b) - 1), size=len(rows), replace=False)] = True
            sims.append(np.mean([x[1] for x in run(b, slm, tpm, mb, rnd=m)]))
        r["willekeurig_kopen_gem_pct"] = round(float(np.mean(sims)), 4)
        r["willekeurig_kopen_spreiding"] = round(float(np.std(sims)), 4)
        r["alles_gem_pct"] = stats(rows)
        res[name] = r
    open("research/data/ronde39_uitslag.json", "w").write(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
