"""Ronde 10 (forums/open scripts) — VOORAF vastgelegd 06-12-2026 volgens research/PROTOCOL.md, vóór de eerste run.

Bronnen: TradingView 'TZ_Gold_Round_Levels_Strategy' (F1), TradingView 'Gold Power Hours Strategy' (F2),
ForexFactory gold-draad 'New York Midnight Price Level' (F3), TradingView 'Power of 3' playbook XAUUSD (F4: Azië-range
gesweept in Londen, echte beweging in New York), MQL5-blog 'London Breakout on Gold: 3.7 years of backtests' (F5).
Servertijd = NY + 7 u. M15-candles uit M1-bid. Kosten/swap zoals PROTOCOL. R = (winst − kosten + swap)/risico.
Stop en doel op M1; één M1-candle raakt beide → stop eerst. Eén trade per dag per hypothese.
  F1 rondgetal-uitbraak: niveaustap 5/10/25/50 USD bij prijs < 500 / < 1000 / < 2000 / ≥ 2000. Eerste M15-slot
     (15:00–22:00 server) boven het eerstvolgende niveau boven de dagopening → LONG (onder het niveau eronder → SHORT);
     SL = het niveau ∓ 0,5 × stap, TP 2R, uit 23:00 server.
  F2 'power hours': di–do, M15, 15:00–18:00 server (08–11 NY). LONG als slot > SMA50 en RSI14 > 60; SHORT als
     slot < SMA50 en RSI14 < 40. SL = 0,14% van de prijs (50 pips op 3650), TP = 3 × SL. Uit 23:00 server.
  F3 NY-middernacht: referentie = open 07:00 server (00:00 NY). Om 15:30 server (08:30 NY): prijs < referentie →
     LONG, > referentie → SHORT; uit 18:00 server (11:00 NY). Geen stop (zoals beschreven: richting naar 'eerlijke prijs').
  F4 Power of 3: Azië-range = hoog/laag 02:00–09:00 server (19–02 NY). Londen 09:00–12:00 server: eerste M15 die boven
     het Azië-hoog prikt en erbinnen sluit → SHORT (spiegel: LONG). SL = extreem van de prik ± 0,1 × range,
     TP = andere kant van de Azië-range; uit 18:00 server (11:00 NY).
  F5 Londen-uitbraak (MQL5-regels): Azië-range 02:00–09:00 server; 09:00–13:00 server eerste M15-slot buiten de range →
     instap; SL = andere kant, maximaal 0,6% van de prijs; TP 2,5R; stop naar instap zodra 1,5R bereikt; uit 23:00.
Criterium: ontwikkeling gem R > 0 en t ≥ vereiste t uit research/teller.py (na registratie van deze 5);
validatie gem R > 0; test gem R > 0 en PF ≥ 1,10; zilver bruto (opgeschoond) gem R > 0. Kluis (Pepperstone) alleen
bekeken als alles gehaald is.
Gebruik: python -m research.edge_scan10 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> [<pepperstone_XAUUSD_M1.csv>]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.owner_s1dip import load, summ

T = pd.Timedelta
COST_F, SWL, SWS = 0.32 / 3650, -0.766 / 3650, 0.251 / 3650


class Sim:
    def __init__(self, m):
        self.idx, self.h, self.l, self.c, self.o = (m.index.values, m.high.to_numpy(), m.low.to_numpy(),
                                                    m.close.to_numpy(), m.open.to_numpy())

    def run(self, t0, entry, side, sl, tp, t_end, be_at=None, costs=True):
        a = np.searchsorted(self.idx, np.datetime64(t0))
        z = np.searchsorted(self.idx, np.datetime64(t_end))
        if z <= a:
            return None
        risk = abs(entry - sl)
        if risk <= entry * 0.0003:
            return None
        res = None
        for q in range(a, z):
            if sl is not None and ((side == 1 and self.l[q] <= sl) or (side == -1 and self.h[q] >= sl)):
                res = (sl - entry) * side
                break
            if tp is not None and ((side == 1 and self.h[q] >= tp) or (side == -1 and self.l[q] <= tp)):
                res = (tp - entry) * side
                break
            if be_at is not None and ((side == 1 and self.h[q] >= be_at) or (side == -1 and self.l[q] <= be_at)):
                sl, be_at = entry, None
        if res is None:
            res = (self.c[z - 1] - entry) * side
        if costs:
            res -= COST_F * entry
        return res / risk


def m15(m):
    return m.resample("15min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def step(p):
    return 5 if p < 500 else 10 if p < 1000 else 25 if p < 2000 else 50


def run(m, costs=True):
    sim, b = Sim(m), m15(m)
    b = b.assign(sma50=b.close.rolling(50).mean(), rsi=rsi(b.close), day=b.index.normalize(),
                 mins=b.index.hour * 60 + b.index.minute)
    out = {k: [] for k in ("F1", "F2", "F3", "F4", "F5")}
    for day, g in b.groupby("day"):
        if day.weekday() > 4 or len(g) < 40:
            continue
        end23 = day + T("23h")
        # F1
        op = g.open.iloc[0]
        st = step(op)
        up_l, dn_l = (np.floor(op / st) + 1) * st, np.floor(op / st) * st
        for t, r in g[(g.mins >= 900) & (g.mins < 1320)].iterrows():
            side = 1 if r.close > up_l else (-1 if r.close < dn_l else 0)
            if side:
                lvl = up_l if side == 1 else dn_l
                e = r.close
                sl = lvl - side * 0.5 * st
                rr = sim.run(t + T("15min"), e, side, sl, e + side * 2 * abs(e - sl), end23, costs=costs)
                if rr is not None:
                    out["F1"].append((day, rr))
                break
        # F2
        if day.weekday() in (1, 2, 3):
            for t, r in g[(g.mins >= 900) & (g.mins < 1080)].iterrows():
                if np.isnan(r.sma50) or np.isnan(r.rsi):
                    continue
                side = 1 if (r.close > r.sma50 and r.rsi > 60) else (-1 if (r.close < r.sma50 and r.rsi < 40) else 0)
                if side:
                    e = r.close
                    d = 0.0014 * e
                    rr = sim.run(t + T("15min"), e, side, e - side * d, e + side * 3 * d, end23, costs=costs)
                    if rr is not None:
                        out["F2"].append((day, rr))
                    break
        # F3 (geen stop: R t.o.v. 0,14% van de prijs als rekeneenheid)
        ref = g[g.mins == 420]
        at = g[g.mins == 930]
        if len(ref) and len(at):
            e = at.open.iloc[0]
            side = 1 if e < ref.open.iloc[0] else (-1 if e > ref.open.iloc[0] else 0)
            if side:
                unit = 0.0014 * e
                ex = g[g.mins < 1080]
                if len(ex):
                    a = ex.close.iloc[-1]
                    r_ = (a - e) * side - (COST_F * e if costs else 0)
                    out["F3"].append((day, r_ / unit))
        # Azië-range voor F4/F5
        asia = g[(g.mins >= 120) & (g.mins < 540)]
        if len(asia) >= 20:
            ah, al = asia.high.max(), asia.low.min()
            rg = ah - al
            if rg > 0:
                for t, r in g[(g.mins >= 540) & (g.mins < 720)].iterrows():
                    if r.high > ah and r.close < ah:
                        side, ext = -1, r.high
                    elif r.low < al and r.close > al:
                        side, ext = 1, r.low
                    else:
                        continue
                    e = r.close
                    sl = ext - side * 0.1 * rg
                    tp = al if side == -1 else ah
                    if (tp - e) * side > 0:
                        rr = sim.run(t + T("15min"), e, side, sl, tp, day + T("18h"), costs=costs)
                        if rr is not None:
                            out["F4"].append((day, rr))
                    break
                for t, r in g[(g.mins >= 540) & (g.mins < 780)].iterrows():
                    side = 1 if r.close > ah else (-1 if r.close < al else 0)
                    if side:
                        e = r.close
                        sl = al if side == 1 else ah
                        if abs(e - sl) > 0.006 * e:
                            sl = e - side * 0.006 * e
                        risk = abs(e - sl)
                        rr = sim.run(t + T("15min"), e, side, sl, e + side * 2.5 * risk, end23,
                                     be_at=e + side * 1.5 * risk, costs=costs)
                        if rr is not None:
                            out["F5"].append((day, rr))
                        break
    return {k: pd.Series([r for _, r in v], index=pd.DatetimeIndex([d for d, _ in v])) for k, v in out.items()}


def main(a):
    need = teller.register("ronde 10 (forums/open scripts)", 5, "2026-12-06")
    g = run(load(a[0], end="2024-12-01"))
    sv = run(clean(load(a[1], end="2024-12-01")), costs=False)
    res = {"vereiste_t": round(need, 2)}
    passed = []
    for k, s in g.items():
        sp = {"ontwikkeling": summ(s[s.index.year <= 2014]),
              "validatie": summ(s[(s.index.year >= 2015) & (s.index.year <= 2019)]),
              "test": summ(s[s.index.year >= 2020])}
        o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
        z = summ(sv[k])
        ok = bool(o.get("gem_R", -1) > 0 and o.get("t", 0) >= need and v.get("gem_R", -1) > 0
                  and t.get("gem_R", -1) > 0 and (t.get("PF") or 0) >= 1.10 and z.get("gem_R", -1) > 0)
        res[k] = {**sp, "zilver_bruto": z, "geslaagd": ok}
        if ok:
            passed.append(k)
    if passed and len(a) > 2:                      # kluis alleen voor geslaagden
        pp = run(load(a[2]))
        for k in passed:
            res[k]["kluis_pepperstone"] = summ(pp[k])
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan10.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
