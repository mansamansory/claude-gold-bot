"""Ronde W (archieven) — VOORAF vastgelegd 08-12-2026 volgens research/PROTOCOL.md, vóór de eerste run.

Bronnen: TradingView 'Gold Silver Ratio Strategy' (GSR-trend + trend goud/zilver); arXiv 2511.08571 'Forecast-to-Fill'
(2025, claimt Sharpe 2,9 op goudfutures 2015-25); Tully & Lucey (2005, IIIS DP 57) en Blose (2011): negatief
maandageffect in COMEX-goud.
Data: Forex Tester D1 uit M1 (serverdag, slot = 17:00 NY), goud + zilver (opgeschoond). Splitsing op jaar van instap:
ontwikkeling 2003-14, validatie 2015-19, test 2020-24. Kosten 0,32/3650 × prijs per trade, swap per nacht.
R = netto resultaat / risico-eenheid (ATR(20) D1, tenzij anders vermeld).

 W1 GSR-regel: GSR = goud/zilver. 'Stijgend' = slot > SMA50 van die reeks. GSR stijgend én goud stijgend én zilver
    stijgend → LONG goud; GSR dalend én goud dalend én zilver dalend → SHORT goud. Signaal op het slot, positie voor
    één dag (slot → slot); elke dag opnieuw beoordeeld (doorlopende dagen = aparte dag-trades; kosten alleen bij een
    nieuwe instap). Zilver-kruistoets niet mogelijk (zilver zit in de regel) → alleen goud-criteria.
 W2 Forecast-to-Fill (vereenvoudigd, alleen LONG, zonder Kelly/volatiliteitsdoel): EMA van log(slot) met λ = 0,95
    (de paper noemt λ niet zichtbaar; vooraf zo gekozen); helling Δ gestandaardiseerd met gemiddelde/sd van de
    voorgaande 2.520 dagen (min. 500), geknipt op [−3,3], p_trend = (z+3)/6; momentum m = 1 als slot > slot 50 dagen
    eerder; p_bull = 0,6·p_trend + 0,4·m. Instap op het slot als p_bull ≥ 0,52 en Δ > 0. Uit: harde stop instap −
    2×ATR14, trailing stop piek − 1,5×ATR14 (op slotbasis), max 30 dagen, of p_bull < 0,50. Risico-eenheid 2×ATR14.
    Extra eis (long in een stijgende markt): gem R moet in validatie en test ook boven 'altijd long' (zelfde dagen,
    zelfde risico-eenheid) liggen.
 W3 Short maandag: SHORT 15 minuten na de eerste M1 van de maandag-serverdag (na de weekendheropening, zodat de
    heropeningskoers niet meetelt) tot het slot van de maandag-serverdag. Risico-eenheid ATR(20) D1 (van vrijdag).
Criterium: ontwikkeling gem R > 0 en t ≥ vereiste t (teller na registratie van deze 3); validatie gem R > 0;
test gem R > 0 en PF ≥ 1,10; zilver gem R > 0 (W2, W3). Kluis alleen als alles gehaald is.
Gebruik: python -m research.edge_scan_w <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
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


def atr14(d):
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(14).mean()


def gsr_rule(dg, ds):
    j = dg[["close", "atr"]].join(ds[["close"]], rsuffix="_s", how="inner")
    gsr = j.close / j.close_s
    up = lambda s: s > s.rolling(50).mean()
    dn = lambda s: s < s.rolling(50).mean()
    sig = np.where(up(gsr) & up(j.close) & up(j.close_s), 1, np.where(dn(gsr) & dn(j.close) & dn(j.close_s), -1, 0))
    C, A, idx = j.close.to_numpy(), j.atr.to_numpy(), j.index
    out, prev = [], 0
    for i in range(50, len(j) - 1):
        s = sig[i]
        if s and not np.isnan(A[i]):
            cost = COST_F * C[i] if s != prev else 0.0
            sw = (SWL if s == 1 else SWS) * C[i] * nights(idx[i], idx[i + 1])
            out.append((idx[i], int(s), (s * (C[i + 1] - C[i]) - cost + sw) / A[i]))
        prev = s
    return out


def ftf(d, baseline=False):
    C = d.close.to_numpy()
    a = atr14(d).to_numpy()
    y = np.log(d.close)
    ema = y.ewm(alpha=0.05, adjust=False).mean()
    slope = ema.diff()
    mu = slope.shift(1).rolling(2520, min_periods=500).mean()
    sd = slope.shift(1).rolling(2520, min_periods=500).std()
    z = ((slope - mu) / sd).clip(-3, 3)
    p_bull = (0.6 * (z + 3) / 6 + 0.4 * (d.close > d.close.shift(50)).astype(float)).to_numpy()
    sl_ = slope.to_numpy()
    idx = d.index
    out, i = [], 520
    while i < len(d) - 1:
        if baseline:
            go = not np.isnan(a[i])
        else:
            go = not np.isnan(p_bull[i]) and p_bull[i] >= 0.52 and sl_[i] > 0 and not np.isnan(a[i])
        if not go:
            i += 1
            continue
        e, risk = C[i], 2 * a[i]
        stop, peak, j = e - 2 * a[i], e, i + 1
        while j < len(d) - 1:
            peak = max(peak, C[j])
            trail = peak - 1.5 * a[j]
            if C[j] <= max(stop, trail) or j - i >= 30 or (not baseline and p_bull[j] < 0.50):
                break
            j += 1
        x = C[j]
        pnl = x - e - COST_F * e + SWL * e * nights(idx[i], idx[j])
        out.append((idx[i], 1, pnl / risk))
        i = j + 1 if not baseline else i + 1
    return out


def short_monday(m, d):
    out = []
    mon = d.index[d.index.weekday == 0]
    idx = m.index.values
    O, C = m.open.to_numpy(), m.close.to_numpy()
    for t in mon:
        a = np.searchsorted(idx, np.datetime64(t))
        z = np.searchsorted(idx, np.datetime64(t + pd.Timedelta("1D")))
        if z - a < 300:
            continue
        q = np.searchsorted(idx, idx[a] + np.timedelta64(15, "m"))
        atr = d.atr.shift(1).get(t, np.nan)
        if q >= z or np.isnan(atr):
            continue
        e, x = O[q], C[z - 1]
        out.append((t, -1, (-(x - e) - COST_F * e) / atr))
    return out


def main(gold, silver):
    req_t = teller.register("ronde W (archieven: GSR, Forecast-to-Fill, maandag-short) 08-12", 3, "2026-12-08")
    mg, ms = load(gold, end="2026-11-01"), clean(load(silver, end="2026-11-01"))
    dg, ds = daily(mg), daily(ms)
    res = {"vereiste_t": round(req_t, 2)}
    tr = gsr_rule(dg, ds)
    r = evaluate(tr, req_t)
    r["geslaagd"] = r["geslaagd_goud"]
    res["W1_GSR_regel"] = r
    tr = ftf(dg)
    r = evaluate(tr, req_t)
    base = evaluate(ftf(dg, baseline=True), req_t)
    r["altijd_long_basis"] = {k: base[k] for k in ("ontwikkeling", "validatie", "test")}
    r["zilver"] = st([x[2] for x in ftf(ds) if x[0].year <= 2024])
    beats = all(r[p].get("gem_R", -9) > base[p].get("gem_R", 9) for p in ("validatie", "test"))
    r["geslaagd"] = bool(r["geslaagd_goud"] and beats and r["zilver"].get("gem_R", -1) > 0)
    res["W2_Forecast_to_Fill"] = r
    tr = short_monday(mg, dg)
    r = evaluate(tr, req_t)
    r["zilver"] = st([x[2] for x in short_monday(ms, ds) if x[0].year <= 2024])
    r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
    res["W3_short_maandag"] = r
    for k, v in res.items():
        if k != "vereiste_t":
            print(k, json.dumps({x: v.get(x) for x in ("ontwikkeling", "validatie", "test", "altijd_long_basis", "zilver", "geslaagd")}))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan_w.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
