"""Onderzoeksronde 7 — open bronnen / literatuur, op 23 jaar data. VOORAF vastgelegd 06-12-2026, vóór de eerste run.

Bronnen (beschrijvingen, geen code overgenomen):
  R1 seizoen sep+nov (Baur 2013, via Quantpedia 'Extensive Test of Market Timing Strategies in the Gold Market')
  R2 tijdreeksmomentum 12 maanden (Moskowitz-Ooi-Pedersen 2012, idem)
  R3 trendfilter 10-maands gemiddelde (technische timingregels uit Bartsch-Baur-Dichtl-Drobetz)
  R4 'Gold Friday anomaly' (TradingView open-source): long do-avond → vr-slot
  R5 feestdagen-drift (Quantpedia 2025 'Cultural Calendars and the Gold Drift'), hier alleen Kerst (D−5..D+5)
     omdat alleen die datum eenduidig vastligt
  R6 Bollinger-terugkeer met 200-gemiddelde-filter op H1 ('Gold Strategy v10', TradingView open-source)
Data: Forex Tester M1 bid 2003-05 t/m 2024-11 → dag- (serverdag, NY+7) en H1-candles. Kosten 0,32/3650 = 0,0088% per
trade; swap per nacht long −0,021%, short +0,0069% (woensdag 3×; zoals ronde 6).
Regels:
  R1 long op elke handelsdag in september en november (dag-slot → dag-slot), anders vlak.
  R2 aan het eind van elke maand: 12-maands rendement > 0 → volgende maand long, anders vlak.
  R3 aan het eind van elke maand: slot > gemiddelde van de laatste 10 maandsloten → volgende maand long, anders vlak.
  R4 koop donderdag 23:00 server, verkoop vrijdag 23:00 server.
  R5 long van 5 handelsdagen vóór t/m 5 handelsdagen na 25 december (slot → slot).
  R6 H1: slot < onderste Bollinger(20,2) en slot > SMA200 → long; slot > bovenste en < SMA200 → short;
     uit bij het middelste band-slot of na 24 uur; max 1 positie tegelijk.
Maatstaf: R1–R3 (timing): gem dagrendement IN positie (na kosten/swap) minus gem dagrendement van altijd-long
(Welch-t) én in-positie gem > 0. R4–R6: gem rendement per trade (na kosten/swap).
Splitsing: ontwikkeling 2003–2014, validatie 2015–2019, test 2020–2024.
Criterium (Bonferroni 6 → t ≥ 2,64): ontwikkeling maatstaf > 0 met t ≥ 2,64; validatie > 0; test > 0 (R4–R6 ook
PF ≥ 1,10); zilver bruto (zonder kosten) 2003–2024 maatstaf > 0. Alles gehaald → KANDIDAAT (eerst observatie).
Gebruik: python -m research.edge_scan7 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research.edge_scan6 import COST, SWAP, Px, nights, summ
from research.owner_s1dip import load


def daily(m):
    d = m.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return d[d.index.weekday < 5]


def swap_day(day, side):
    """Swap voor één nacht na serverdag `day` (woensdag = 3 nachten)."""
    return SWAP[side] * (3 if day.weekday() == 2 else 1)


def timing(d1, inpos, costs=True):
    """Dagrendementen met positie op dag t bepaald vóór dag t; kosten bij in-/uitstappen, swap per gehouden nacht."""
    r = d1.close.pct_change() * 100
    pos = inpos.reindex(d1.index).fillna(False).astype(bool)
    held = pos & pos.shift(1, fill_value=False)        # positie gold al vanaf vorige slot
    rr = r.where(held)
    if costs:
        sw = pd.Series([swap_day(d, 1) for d in d1.index], index=d1.index).shift(1)
        rr = rr + sw.where(held)
        entries = pos & ~pos.shift(1, fill_value=False)
        rr = rr - COST * entries.shift(1, fill_value=False).astype(float).where(held, 0)
    return rr.dropna(), r.dropna()


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return {"n": int(len(a))}
    d = a.mean() - b.mean()
    t = d / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"n": int(len(a)), "gem_in_pos_pct": round(float(a.mean()), 4), "verschil_pct": round(float(d), 4),
            "t": round(float(t), 2)}


def month_end_signal(d1, rule):
    me = d1.close.resample("ME").last().dropna()
    if rule == "R2":
        sig = me > me.shift(12)
    else:
        sig = me > me.rolling(10).mean()
    sig = sig.shift(1).fillna(False)                    # maand m volgt het signaal van eind maand m−1
    sig.index = sig.index.to_period("M")
    return pd.Series([bool(sig.get(p, False)) for p in d1.index.to_period("M")], index=d1.index)


def christmas(d1):
    pos = pd.Series(False, index=d1.index)
    for y in sorted(set(d1.index.year)):
        x = pd.Timestamp(y, 12, 25)
        before = d1.index[d1.index < x][-5:]
        after = d1.index[d1.index > x][:5]
        if len(before) == 5 and len(after) == 5:
            pos[before[0]:after[-1]] = True
    return pos


def friday(m, costs=True):
    px, T, out = Px(m), pd.Timedelta, []
    for day in pd.DatetimeIndex(m.index.normalize().unique()):
        if day.weekday() == 3:
            a, b = px.at(day + T("23h")), px.at(day + T(days=1, hours=22, minutes=45))
            if a is None or b is None:
                continue
            r = (b / a - 1) * 100
            if costs:
                r += -COST + nights(day + T("23h"), day + T(days=1, hours=23)) * SWAP[1]
            out.append((day, r))
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([d for d, _ in out]))


def bollinger(m, costs=True):
    h = m.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    c = h.close
    mid, sd, ma = c.rolling(20).mean(), c.rolling(20).std(), c.rolling(200).mean()
    lo, hi = mid - 2 * sd, mid + 2 * sd
    cv, mv, lv, hv, av, idx = c.to_numpy(), mid.to_numpy(), lo.to_numpy(), hi.to_numpy(), ma.to_numpy(), h.index
    out, i = [], 200
    while i < len(cv) - 1:
        side = 1 if (cv[i] < lv[i] and cv[i] > av[i]) else (-1 if (cv[i] > hv[i] and cv[i] < av[i]) else 0)
        if not side:
            i += 1
            continue
        e, t0 = cv[i], idx[i]
        j = i + 1
        while j < len(cv) and (idx[j] - t0) <= pd.Timedelta("24h"):
            if (side == 1 and cv[j] >= mv[j]) or (side == -1 and cv[j] <= mv[j]):
                break
            j += 1
        j = min(j, len(cv) - 1)
        r = side * (cv[j] / e - 1) * 100
        if costs:
            r += -COST + nights(t0, idx[j]) * SWAP[side]
        out.append((t0, r))
        i = j + 1
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([d for d, _ in out]))


def per_split(fn):
    return {"ontwikkeling": fn(lambda s: s.index.year <= 2014), "validatie": fn(lambda s: (s.index.year >= 2015) & (s.index.year <= 2019)),
            "test": fn(lambda s: s.index.year >= 2020)}


def evaluate(m, costs=True):
    d1 = daily(m)
    res = {}
    sigs = {"R1": pd.Series(d1.index.month.isin([9, 11]), index=d1.index),
            "R2": month_end_signal(d1, "R2"), "R3": month_end_signal(d1, "R3"), "R5": christmas(d1)}
    for k in ("R1", "R2", "R3"):
        inp, allr = timing(d1, sigs[k], costs)
        res[k] = per_split(lambda f: welch(inp[f(inp)], allr[f(allr)]))
        res[k]["alles"] = welch(inp, allr)
    for k, s in (("R4", friday(m, costs)), ("R6", bollinger(m, costs))):
        res[k] = per_split(lambda f: summ(s[f(s)]))
        res[k]["alles"] = summ(s)
    inp, _ = timing(d1, sigs["R5"], costs)
    trades = inp.groupby(inp.index.year).sum()          # één Kerst-venster per jaar = één 'trade'
    trades.index = pd.to_datetime([f"{y}-12-25" for y in trades.index])
    res["R5"] = per_split(lambda f: summ(trades[f(trades)]))
    res["R5"]["alles"] = summ(trades)
    return res


def main(a):
    g = evaluate(load(a[0], end="2024-12-01"))
    s = evaluate(load(a[1], end="2024-12-01"), costs=False)
    out = {}
    for k in sorted(g):
        o, v, t = g[k]["ontwikkeling"], g[k]["validatie"], g[k]["test"]
        key = "verschil_pct" if k in ("R1", "R2", "R3") else "gem_pct"
        ok = o.get(key, -1) > 0 and o.get("t", 0) >= 2.64 and v.get(key, -1) > 0 and t.get(key, -1) > 0
        if k in ("R1", "R2", "R3"):
            ok = ok and g[k]["alles"].get("gem_in_pos_pct", -1) > 0
        else:
            ok = ok and (t.get("PF") or 0) >= 1.10
        ok = bool(ok and s[k]["alles"].get(key, -1) > 0)
        out[k] = {**g[k], "zilver_bruto": s[k]["alles"], "geslaagd": ok}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan7.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
