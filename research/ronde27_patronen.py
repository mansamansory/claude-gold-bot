"""Ronde 27 — EURUSD-patronen die ook op goud werken (vooraf vastgelegd: research/prereg_ronde27_eurusd_patronen.md).
Gebruik: python -m research.ronde27_patronen <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <map met histdata_EURUSD_M1_*.csv>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde16 import verdict

GOLD_COST = 0.32 / 3650          # relatief
EUR_COST_ABS = 0.00008           # 0,8 pip


def load_m1(path, end="2024-12-01"):
    d = pd.read_csv(path, usecols=[0, 1, 2, 3, 4])
    d.columns = ["t", "o", "h", "l", "c"]
    d["t"] = pd.to_datetime(d["t"], utc=True)
    d = d.drop_duplicates("t").sort_values("t")
    return d[d.t < pd.Timestamp(end, tz="UTC")].set_index("t")


def load_eur(folder):
    return pd.concat([load_m1(f) for f in sorted(Path(folder).glob("histdata_EURUSD_M1_*.csv"))]).sort_index()


def bars(m1, rule):
    b = m1.resample(rule).agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    return b[b.index.weekday < 6]


def cost_fn(kind):
    if kind == "eur":
        return lambda px: EUR_COST_ABS / px
    if kind == "gold":
        return lambda px: GOLD_COST
    return lambda px: 0.0


def sim(o, h, l, c, e, side, stop, target, last):
    """Instap op open[e]; intrabar stop eerst; uiterlijk close[last]. Geeft uitstapprijs."""
    for k in range(e, last + 1):
        if side < 0:
            if h[k] >= stop:
                return stop
            if target is not None and l[k] <= target:
                return target
        else:
            if l[k] <= stop:
                return stop
            if target is not None and h[k] >= target:
                return target
    return c[last]


def h27a(m5, cost):
    t = m5.index
    ny = t.tz_convert("America/New_York")
    day = (ny + pd.Timedelta(hours=7)).normalize().tz_localize(None)
    m = m5.assign(day=day)
    dh = m.groupby("day").h.max()
    dl = m.groupby("day").l.min()
    pdh, pdl = dh.shift(1), dl.shift(1)
    o, h, l, c = (m5[k].to_numpy() for k in "ohlc")
    hour = t.hour.to_numpy()
    days = m.day.to_numpy()
    out = []
    starts = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    ends = np.r_[starts[1:], len(m5)]
    for s, en in zip(starts, ends):
        d = days[s]
        H, L = pdh.get(d, np.nan), pdl.get(d, np.nan)
        if not np.isfinite(H):
            continue
        for side in (-1, 1):
            for i in range(s, en - 1):
                if not 7 <= hour[i] < 20:
                    continue
                hit = (h[i] > H and c[i] < H) if side < 0 else (l[i] < L and c[i] > L)
                if not hit:
                    continue
                e = i + 1
                px = o[e]
                stop = h[i] if side < 0 else l[i]
                risk = (stop - px) * -side
                if risk <= 0 or risk < 0.0002 * px:
                    break
                target = px + side * 1.5 * risk
                last = min(np.searchsorted(t, t[e] + pd.Timedelta(hours=4)) - 1, len(m5) - 1)
                ex = sim(o, h, l, c, e, side, stop, target, max(last, e))
                out.append((t[e], side, (side * (ex - px) / px - cost(px)) * 100))
                break
    return out


def h27b(m5, cost):
    t = m5.index
    o, h, l, c = (m5[k].to_numpy() for k in "ohlc")
    date = t.normalize()
    out = []
    for d, idx in pd.Series(np.arange(len(t)), index=date).groupby(level=0):
        ii = idx.to_numpy()
        hrs = t[ii].hour
        asia = ii[hrs < 7]
        win = ii[(hrs >= 7) & (hrs < 10)]
        rest = ii[hrs < 16]
        if len(asia) < 60 or len(win) == 0:
            continue
        hi, lo = h[asia].max(), l[asia].min()
        rng = hi - lo
        if rng <= 0:
            continue
        for i in win:
            side = 1 if c[i] > hi else (-1 if c[i] < lo else 0)
            if not side:
                continue
            e = i + 1
            if e >= len(t) or t[e].normalize() != d or t[e].hour >= 16:
                break
            px = o[e]
            stop = (hi + lo) / 2
            if (px - stop) * side <= 0:
                break
            target = px + side * rng
            last = int(rest[-1])
            ex = sim(o, h, l, c, e, side, stop, target, max(last, e))
            out.append((t[e], side, (side * (ex - px) / px - cost(px)) * 100))
            break
    return out


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


def h27c(h1, cost):
    t = h1.index
    o, h, l, c = (h1[k].to_numpy() for k in "ohlc")
    r = rsi(c)
    out, armed, k = [], 0, 15
    while k < len(t) - 7:
        if r[k] < 20:
            armed = 1
        elif r[k] > 80:
            armed = -1
        if armed == 1 and c[k] > o[k] and r[k] >= 20:
            side = 1
        elif armed == -1 and c[k] < o[k] and r[k] <= 80:
            side = -1
        else:
            k += 1
            continue
        armed = 0
        e = k + 1
        if t[e] - t[k] > pd.Timedelta(hours=3):        # weekend-gat: overslaan
            k += 1
            continue
        px = o[e]
        stop = l[k - 2:k + 1].min() if side > 0 else h[k - 2:k + 1].max()
        if (px - stop) * side <= 0:
            k += 1
            continue
        ex = sim(o, h, l, c, e, side, stop, None, e + 5)
        out.append((t[e], side, (side * (ex - px) / px - cost(px)) * 100))
        k = e + 6
    return out


def split(rows):
    s = pd.Series([r for _, _, r in rows], index=pd.DatetimeIndex([x for x, _, _ in rows]))
    y = s.index.year
    return {"ontwikkeling": summ(s[y <= 2014]), "validatie": summ(s[(y >= 2015) & (y <= 2019)]),
            "test": summ(s[(y >= 2020) & (y <= 2024)])}


def main(gold, silver, folder):
    req_t = teller.register("ronde27_eurusd_patronen", 3, "2026-12-16")
    data = {"eur": load_eur(folder), "gold": load_m1(gold), "zilver": load_m1(silver)}
    m5 = {k: bars(v, "5min") for k, v in data.items()}
    h1 = {k: bars(v, "1h") for k, v in data.items()}
    res = {"vereiste_t": round(req_t, 2)}
    for name, fn, src in (("H27A_sweep_dagextreem", h27a, m5), ("H27B_azie_doorbraak", h27b, m5),
                          ("H27C_uitputting_omslag_H1", h27c, h1)):
        eur = split(fn(src["eur"], cost_fn("eur")))
        a, b = verdict(eur, req_t)
        g_rows = fn(src["gold"], cost_fn("gold"))
        g_all = summ([r for _, _, r in g_rows])
        z_all = summ([r for _, _, r in fn(src["zilver"], cost_fn("zilver"))])
        ok = bool((a or b) and g_all.get("gem_pct", -1) > 0 and g_all.get("t", 0) >= 1.65 and z_all.get("gem_pct", -1) > 0)
        res[name] = {"eurusd": eur, "eur_route_A": a, "eur_route_B": b, "goud_netto_alles": g_all,
                     "goud_split": split(g_rows), "zilver_bruto_alles": z_all, "geslaagd": ok}
        print(name, json.dumps(res[name], default=str), flush=True)
    Path("research/data/ronde27_uitslag.json").write_text(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
