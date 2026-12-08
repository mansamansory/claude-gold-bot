"""Ronde T (literatuur + klassieke setups) — VOORAF vastgelegd 08-12-2026 volgens research/PROTOCOL.md, vóór de eerste run.

Bronnen: Gao, Han, Li & Zhou (2018) 'Intraday momentum: the first half-hour return predicts the last half-hour return';
Baltussen, Da, Lammers & Martens (2021) 'Hedging demand and market intraday momentum' (futures incl. commodities
1974-2020: rendement tot het voorlaatste half uur voorspelt het laatste half uur); Connors & Alvarez (2008) RSI(2);
Seasonax/IBKR (2023) 'How does gold perform around the turn of the month' (sterk in de 2 dagen vóór de 1e);
Crabel (1990) NR7-uitbraak.
Data: Forex Tester M1 bid, servertijd = NY + 7 u (serverdag eindigt 17:00 NY). Splitsing op jaar van instap:
ontwikkeling 2003-14, validatie 2015-19, test 2020-24; 2025-26 alleen ter info. Kosten 0,32/3650 × prijs per trade;
swap per nacht long −0,766 / short +0,251 per 3650 (wo→do 3×). R = netto resultaat / risico-eenheid.
COMEX-dagzitting goud: 08:20-13:30 NY. 'Slot' = M1-slot op of vóór het tijdstip.

 T1 Intraday momentum (Baltussen e.a.): signaal = rendement van gisteren 13:30 NY tot vandaag 13:00 NY. Om 13:00 NY
    instap in die richting, uit 13:30 NY. Risico-eenheid = ATR(14) van 30-minutencandles bij instap. Geen stop.
 T2 Eerste half uur → laatste half uur (Gao e.a.): signaal = rendement van gisteren 13:30 NY tot vandaag 08:50 NY
    (nacht + eerste half uur COMEX). Instap 13:00 NY in die richting, uit 13:30 NY. Zelfde risico-eenheid. Geen stop.
 T3 Connors RSI(2) op D1: LONG als slot > SMA200, slot < SMA5 en RSI(2) < 10; SHORT als slot < SMA200, slot > SMA5
    en RSI(2) > 90. Instap op het slot; uit op het eerste slot voorbij SMA5 (long: > SMA5, short: < SMA5), uiterlijk
    na 10 dagen. Geen stop (zoals het origineel). Risico-eenheid = ATR(20) D1. Eén positie tegelijk.
 T4 Maandwisseling (Seasonax): LONG op het slot van de 3e-laatste handelsdag van de maand, uit op het slot van de
    1e handelsdag van de nieuwe maand. Risico-eenheid = ATR(20) D1.
 T5 NR7-uitbraak (Crabel): dag met de kleinste (hoog − laag) van de laatste 7 dagen. Volgende dag: eerste doorbraak
    van het NR7-hoog (LONG) of -laag (SHORT) op M1; stop = andere kant van de NR7-dag; uit op het dagslot.
    Raakt dezelfde minuut beide kanten → overslaan. Risico = afstand instap-stop.
Criterium: ontwikkeling gem R > 0 en t ≥ vereiste t (teller na registratie van deze 5); validatie gem R > 0;
test gem R > 0 en PF ≥ 1,10; zilver (opgeschoond, ≤ 2024) gem R > 0. Kluis (Pepperstone) alleen als alles gehaald is.
Gebruik: python -m research.edge_scan_t <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.edge_scan_s import COST_F, SWL, SWS, daily, evaluate, nights, st
from research.owner_s1dip import load

H = pd.Timedelta


def px_at(m: pd.DataFrame, times: pd.DatetimeIndex) -> np.ndarray:
    """M1-slot op of vóór elk tijdstip (np.nan als er die serverdag nog niets was)."""
    pos = np.searchsorted(m.index.values, times.values, side="right") - 1
    out = np.where(pos >= 0, m.close.to_numpy()[np.clip(pos, 0, None)], np.nan)
    stale = (times.values - m.index.values[np.clip(pos, 0, None)]) > np.timedelta64(15, "m")
    return np.where(stale, np.nan, out)


def intraday(m: pd.DataFrame, sig_start_ny: str, sig_end_ny: str):
    """T1/T2. Servertijd = NY + 7 u; serverdag d, NY-tijden van dezelfde kalenderdag."""
    m30 = m.resample("30min").agg({"high": "max", "low": "min"}).dropna()
    atr30 = (m30.high - m30.low).rolling(14).mean()
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    prev = days[:-1]
    cur = days[1:]
    t_prev = prev + H("7h") + H(sig_start_ny)          # gisteren 13:30 NY
    t_sig = cur + H("7h") + H(sig_end_ny)
    t_in, t_out = cur + H("7h") + H("13h"), cur + H("7h") + H("13h30min")
    p0, p1, pin, pout = px_at(m, t_prev), px_at(m, t_sig), px_at(m, t_in), px_at(m, t_out)
    unit = atr30.reindex(t_in, method="ffill").to_numpy()
    out = []
    for k in range(len(cur)):
        if np.isnan([p0[k], p1[k], pin[k], pout[k], unit[k]]).any() or unit[k] <= 0 or p1[k] == p0[k]:
            continue
        side = 1 if p1[k] > p0[k] else -1
        out.append((t_in[k], side, (side * (pout[k] - pin[k]) - COST_F * pin[k]) / unit[k]))
    return out


def rsi(c: pd.Series, n: int = 2) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def connors(m: pd.DataFrame):
    d = daily(m)
    c = d.close
    sma200, sma5, r2 = c.rolling(200).mean(), c.rolling(5).mean(), rsi(c)
    C, S2, S5, R2, A, idx = c.to_numpy(), sma200.to_numpy(), sma5.to_numpy(), r2.to_numpy(), d.atr.to_numpy(), d.index
    out, i = [], 200
    while i < len(d) - 1:
        side = 0
        if C[i] > S2[i] and C[i] < S5[i] and R2[i] < 10:
            side = 1
        elif C[i] < S2[i] and C[i] > S5[i] and R2[i] > 90:
            side = -1
        if not side or np.isnan(A[i]):
            i += 1
            continue
        j = i + 1
        while j < len(d) - 1 and j - i < 10 and not ((side == 1 and C[j] > S5[j]) or (side == -1 and C[j] < S5[j])):
            j += 1
        e, x = C[i], C[j]
        pnl = side * (x - e) - COST_F * e + (SWL if side == 1 else SWS) * e * nights(idx[i], idx[j])
        out.append((idx[i], side, pnl / A[i]))
        i = j + 1
    return out


def turn_of_month(m: pd.DataFrame):
    d = daily(m)
    out = []
    groups = [g for _, g in d.groupby([d.index.year, d.index.month])]
    for g, nxt in zip(groups, groups[1:]):
        if len(g) < 5 or nxt.empty:
            continue
        t0, t1 = g.index[-3], nxt.index[0]
        e, x, a = g.close[t0], nxt.close[t1], g.atr[t0]
        if np.isnan(a):
            continue
        out.append((t0, 1, (x - e - COST_F * e + SWL * e * nights(t0, t1)) / a))
    return out


def nr7(m: pd.DataFrame):
    d = daily(m)
    rng = d.high - d.low
    is_nr7 = rng == rng.rolling(7).min()
    idx = m.index.values
    Hh, Ll, Cc = m.high.to_numpy(), m.low.to_numpy(), m.close.to_numpy()
    out = []
    days = d.index
    for k in range(7, len(days) - 1):
        if not is_nr7.iat[k]:
            continue
        hi, lo, nd = d.high.iat[k], d.low.iat[k], days[k + 1]
        a, z = np.searchsorted(idx, np.datetime64(nd)), np.searchsorted(idx, np.datetime64(nd + H("1D")))
        if z - a < 100:
            continue
        side, q = 0, None
        for q in range(a, z):
            up, dn = Hh[q] > hi, Ll[q] < lo
            if up and dn:
                break
            if up or dn:
                side = 1 if up else -1
                break
        if not side:
            continue
        e, sl = (hi, lo) if side == 1 else (lo, hi)
        risk = abs(e - sl)
        if risk < 0.0003 * e:
            continue
        res = None
        for r in range(q + 1, z):
            if (side == 1 and Ll[r] <= sl) or (side == -1 and Hh[r] >= sl):
                res = -risk
                break
        if res is None:
            res = side * (Cc[z - 1] - e)
        out.append((pd.Timestamp(idx[q]), side, (res - COST_F * e) / risk))
    return out


HYP = (("T1_intraday_momentum", lambda m: intraday(m, "13h30min", "13h")),
       ("T2_eerste_naar_laatste_halfuur", lambda m: intraday(m, "13h30min", "8h50min")),
       ("T3_Connors_RSI2", connors), ("T4_maandwisseling", turn_of_month), ("T5_NR7_uitbraak", nr7))


def main(gold, silver):
    req_t = teller.register("ronde T (literatuur + klassiekers) 08-12", 5, "2026-12-08")
    g = load(gold, end="2026-11-01")
    s = clean(load(silver, end="2026-11-01"))
    res = {"vereiste_t": round(req_t, 2)}
    for name, fn in HYP:
        tr = fn(g)
        r = evaluate(tr, req_t)
        r["zilver"] = st([x[2] for x in fn(s) if x[0].year <= 2024])
        r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
        res[name] = r
        print(name, json.dumps({k: r[k] for k in ("ontwikkeling", "validatie", "test", "LONG", "SHORT", "zilver", "geslaagd")}), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan_t.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
