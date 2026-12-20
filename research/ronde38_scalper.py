"""Ronde 38 — snelle €5-scalper (prereg: research/prereg_ronde38_scalper.md).
Gebruik: python -m research.ronde38_scalper <goud_M1> <zilver_M1_schoon>"""
import json
import sys

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan6 import summ
from research.ronde29_trendlijn import pf

COST = 0.32 / 3650


def load(path, end="2024-12-01"):
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"])
    d.index = pd.to_datetime(d.open_utc, utc=True)
    d = d[~d.index.duplicated()].sort_index()
    return d[d.index < pd.Timestamp(end, tz="UTC")].drop(columns="open_utc")


def prep(m1):
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    m5 = m1.resample("5min").agg(agg).dropna()
    pc = m5.close.shift(1)
    tr = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
    m5["atr"] = tr.rolling(14).mean()
    m5["sma12"] = m5.close.rolling(12).mean()
    m5["ema20"] = m5.close.ewm(span=20, adjust=False).mean()
    m5["hh3"] = m5.high.rolling(3).max().shift(1)
    m5["ll3"] = m5.low.rolling(3).min().shift(1)
    h1 = m1.close.resample("1h").last().dropna()
    up = (h1 > h1.ewm(span=50, adjust=False).mean()).astype(float)
    # H1-candle die begint op T is gesloten op T+1h → geldig vanaf T+1h
    up.index = up.index + pd.Timedelta(hours=1)
    m5["trend"] = up.reindex(m5.index + pd.Timedelta(minutes=5), method="ffill").to_numpy()
    m5["sluit"] = m5.index + pd.Timedelta(minutes=5)
    return m5


def signals(m5, E):
    hr = m5.sluit.dt.hour + m5.sluit.dt.minute / 60
    c = m5.close
    if E == "E1":
        ok = (hr >= 7) & (hr < 17)
        s = np.where(c > m5.hh3, 1, np.where(c < m5.ll3, -1, 0))
    elif E == "E2":
        ok = (hr >= 7) & (hr < 20)
        z = (c - m5.sma12) / m5.atr
        s = np.where(z > 1.5, -1, np.where(z < -1.5, 1, 0))
    else:
        ok = (hr >= 7) & (hr < 20)
        tr = m5.trend
        s = np.where((tr == 1) & (m5.low <= m5.ema20) & (c > m5.ema20), 1,
                     np.where((tr == 0) & (m5.high >= m5.ema20) & (c < m5.ema20), -1, 0))
    return pd.Series(np.where(ok & m5.atr.notna(), s, 0), index=m5.index)


def run_b(m1, m5, E, k=1.0, costs=True, max_min=240):
    """38b: bij +T stop naar +0,5T, daarna trailen op afstand T; max 240 min."""
    t1 = m1.index.asi8
    o, h, l, c = (m1[x].to_numpy() for x in ("open", "high", "low", "close"))
    sig = signals(m5, E)
    sig = sig[sig != 0]
    atr = m5.atr.reindex(sig.index).to_numpy()
    starts = (sig.index + pd.Timedelta(minutes=5)).asi8
    out, free = [], np.int64(0)
    MIN = 60_000_000_000
    for side, a, st in zip(sig.to_numpy(), atr, starts):
        if st < free:
            continue
        e = np.searchsorted(t1, st)
        if e >= len(t1) or t1[e] - st > 2 * MIN:
            continue
        px, T = o[e], k * a
        if not T > 0:
            continue
        j = np.searchsorted(t1, st + max_min * MIN)
        stop, best, armed, ex, kk = px - side * 3 * T, px, False, None, e
        for kk in range(e, j):
            if side > 0:
                if l[kk] <= stop:
                    ex = stop
                    break
                best = max(best, h[kk])
                if not armed and best >= px + T:
                    armed = True
                if armed:
                    stop = max(stop, px + 0.5 * T, best - T)
            else:
                if h[kk] >= stop:
                    ex = stop
                    break
                best = min(best, l[kk])
                if not armed and best <= px - T:
                    armed = True
                if armed:
                    stop = min(stop, px - 0.5 * T, best + T)
        if j <= e:
            continue
        ex = c[j - 1] if ex is None else ex
        r = side * (ex / px - 1) - (COST if costs else 0)
        out.append((m1.index[e], r * 100, r * px / (3 * T)))
        free = t1[kk] + MIN
    return out


def main_b(gold, silver):
    req = teller.register("ronde38b_scalper_doorlopen", 3, "2026-12-20")
    g = load(gold)
    g5 = prep(g)
    table, allrows = [], {}
    for E in ("E1", "E2", "E3"):
        rows = run_b(g, g5, E)
        allrows[E] = rows
        d = per(rows, 2003, 2014)
        table.append({"E": E, **summ([r[1] for r in d])})
        print(table[-1], flush=True)
    best = max([x for x in table if x.get("n", 0) >= 500], key=lambda x: x["t"])
    rows = allrows[best["E"]]
    dev = summ([r[1] for r in per(rows, 2003, 2014)])
    val, tst = summ([r[1] for r in per(rows, 2015, 2019)]), summ([r[1] for r in per(rows, 2020, 2024)])
    pfa, pfb = pf([r[1] for r in per(rows, 2003, 2020)]), pf([r[1] for r in per(rows, 2021, 2024)])
    s = load(silver)
    zil = summ([r[1] for r in run_b(s, prep(s), best["E"], costs=False)])
    A = bool(dev.get("t", 0) >= req and val.get("gem_pct", -1) > 0 and tst.get("gem_pct", -1) > 0)
    B = bool(dev.get("t", 0) >= 2.58 and val.get("t", 0) >= 1.65 and tst.get("t", 0) >= 1.65)
    res = {"vereiste_t": round(req, 2), "gekozen": best, "validatie": val, "test": tst, "pf_2003_2020": pfa,
           "pf_2021_2024": pfb, "zilver_bruto": zil, "goud_bruto_alles": summ([r[1] + COST * 100 for r in rows]),
           "winst_pct_trades": round(float(np.mean([r[1] > 0 for r in rows]) * 100), 1),
           "gem_winst_vs_verlies_pct": [round(float(np.mean([r[1] for r in rows if r[1] > 0])), 4),
                                        round(float(np.mean([r[1] for r in rows if r[1] <= 0])), 4)],
           "route_A": A, "route_B": B,
           "geslaagd": bool((A or B) and (pfa or 0) >= 1.30 and (pfb or 0) >= 1.30 and zil.get("gem_pct", -1) > 0),
           "alle_varianten_2003_2014": table}
    open("research/data/ronde38b_uitslag.json", "w").write(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "alle_varianten_2003_2014"}, indent=1, default=str))


def run(m1, m5, E, k, costs=True):
    t1 = m1.index.asi8
    o, h, l, c = (m1[x].to_numpy() for x in ("open", "high", "low", "close"))
    sig = signals(m5, E)
    sig = sig[sig != 0]
    atr = m5.atr.reindex(sig.index).to_numpy()
    starts = (sig.index + pd.Timedelta(minutes=5)).asi8
    out, free = [], np.int64(0)
    MIN = 60_000_000_000
    for side, a, st in zip(sig.to_numpy(), atr, starts):
        if st < free:
            continue
        e = np.searchsorted(t1, st)
        if e >= len(t1) or t1[e] - st > 2 * MIN:
            continue
        px = o[e]
        T = k * a
        if not T > 0:
            continue
        j = np.searchsorted(t1, st + 60 * MIN)
        hh, ll = h[e:j], l[e:j]
        if len(hh) == 0:
            continue
        tp, sl = px + side * T, px - side * 3 * T
        hit_tp = hh >= tp if side > 0 else ll <= tp
        hit_sl = ll <= sl if side > 0 else hh >= sl
        a_tp = np.argmax(hit_tp) if hit_tp.any() else 10**9
        a_sl = np.argmax(hit_sl) if hit_sl.any() else 10**9
        if a_sl <= a_tp and a_sl < 10**9:
            ex, k_ex = sl, a_sl
        elif a_tp < 10**9:
            ex, k_ex = tp, a_tp
        else:
            ex, k_ex = c[j - 1], len(hh) - 1
        r = side * (ex / px - 1) - (COST if costs else 0)
        out.append((m1.index[e], r * 100, r * px / (3 * T)))
        free = t1[e + k_ex] + MIN
    return out


def per(rows, a, b):
    return [r for r in rows if a <= r[0].year <= b]


def main(gold, silver):
    req = teller.register("ronde38_scalper", 6, "2026-12-20")
    g = load(gold)
    g5 = prep(g)
    table, allrows = [], {}
    for E in ("E1", "E2", "E3"):
        for k in (0.5, 1.0):
            rows = run(g, g5, E, k)
            allrows[(E, k)] = rows
            d = per(rows, 2003, 2014)
            s = summ([r[1] for r in d])
            table.append({"E": E, "k": k, **s, "gem_R": round(float(np.mean([r[2] for r in d])), 4) if d else None})
            print(table[-1], flush=True)
    ok = [x for x in table if x.get("n", 0) >= 500 and x.get("t") is not None]
    best = max(ok, key=lambda x: x["t"])
    rows = allrows[(best["E"], best["k"])]
    val, tst = summ([r[1] for r in per(rows, 2015, 2019)]), summ([r[1] for r in per(rows, 2020, 2024)])
    dev = summ([r[1] for r in per(rows, 2003, 2014)])
    pfa, pfb = pf([r[1] for r in per(rows, 2003, 2020)]), pf([r[1] for r in per(rows, 2021, 2024)])
    s = load(silver)
    zil = summ([r[1] for r in run(s, prep(s), best["E"], best["k"], costs=False)])
    bruto = summ([r[1] + COST * 100 for r in rows])
    A = bool(dev.get("t", 0) >= req and val.get("gem_pct", -1) > 0 and tst.get("gem_pct", -1) > 0)
    B = bool(dev.get("t", 0) >= 2.58 and val.get("t", 0) >= 1.65 and tst.get("t", 0) >= 1.65)
    res = {"vereiste_t": round(req, 2), "gekozen": best, "validatie": val, "test": tst,
           "pf_2003_2020": pfa, "pf_2021_2024": pfb, "zilver_bruto": zil, "goud_bruto_alles": bruto,
           "winst_pct_trades": round(float(np.mean([r[1] > 0 for r in rows]) * 100), 1),
           "route_A": A, "route_B": B,
           "geslaagd": bool((A or B) and (pfa or 0) >= 1.30 and (pfb or 0) >= 1.30 and zil.get("gem_pct", -1) > 0),
           "alle_varianten_2003_2014": table}
    open("research/data/ronde38_uitslag.json", "w").write(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "alle_varianten_2003_2014"}, indent=1, default=str))


if __name__ == "__main__":
    (main_b if len(sys.argv) > 3 and sys.argv[3] == "b" else main)(sys.argv[1], sys.argv[2])
