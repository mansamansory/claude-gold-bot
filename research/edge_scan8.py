"""Onderzoeksronde 8 op 23 jaar M1 — VOORAF vastgelegd 06-12-2026, vóór de eerste run.

Ideeën met een economische reden (literatuur: pre-feestdag-effect; pre-aankondigingsrendement bij banenrapport
(Ai e.a., NBER w25817: significant vóór Nonfarm Payroll); weekend-gap (verwant aan G1); D1-patronen).
Data, prijzen, kosten en swap exact als research/edge_scan6.py (servertijd = NY+7; 15 min tolerantie per prijs).
  H1 vóór Amerikaanse beursfeestdag: long van slot (23:00 server) twee handelsdagen vóór de feestdag tot 19:00 server
     (12:00 NY) op de laatste handelsdag ervoor. Feestdagen: nieuwjaar, MLK, Presidents, Goede Vrijdag, Memorial,
     Juneteenth (≥ 2022), 4 juli, Labor, Thanksgiving, Kerst (met 'observed'-regel).
  H2 vóór banenrapport: eerste vrijdag van de maand; long do 23:00 server → vr 15:25 server (5 min vóór 08:30 NY).
  H3 maandag-gap-terugval: gap = prijs ma 01:30 server t.o.v. vr 23:45 server; gap > 0 → short, < 0 → long,
     van ma 01:30 tot ma 23:00 server.
  H4 binnen-dag-uitbraak D1: gisteren binnen eergisteren (lager hoog én hoger laag); vandaag koop bij doorbraak van
     gisterens hoog / verkoop bij doorbraak van gisterens laag (eerste die geraakt wordt, M1-bid), uit vandaag 23:00.
  H5 na drie dalende dagslots: long van slot dag 3 (23:00) tot slot volgende dag (23:00).
Splitsing en criterium als ronde 6: Bonferroni 5 → ontwikkeling (2003-14) gem > 0 en t ≥ 2,58; validatie (2015-19)
gem > 0; test (2020-24) gem > 0 en PF ≥ 1,10; zilver bruto (opgeschoond: minuten > 20% van mediaan weg) gem > 0.
Gebruik: python -m research.edge_scan8 <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <pepperstone_XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday)

from research.edge_scan6 import COST, SWAP, Px, nights, split, summ, trade
from research.owner_s1dip import load

T = pd.Timedelta


class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("Nieuwjaar", month=1, day=1, observance=nearest_workday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay,
             Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("4 juli", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Kerst", month=12, day=25, observance=nearest_workday)]


def clean(m):
    med = m.close.rolling(1440, min_periods=60, center=True).median()
    bad = ((m[["open", "high", "low", "close"]].div(med, axis=0) - 1).abs() > 0.2).any(axis=1)
    return m[~bad]


def run(m, costs=True):
    px = Px(m)
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    hol = set(NYSE().holidays(days[0], days[-1] + T(days=10)))
    tdays = [d for d in days if d not in hol]
    pos = {d: i for i, d in enumerate(tdays)}
    out = {k: [] for k in ("H1", "H2", "H3", "H4", "H5")}

    def add(k, d, r):
        if r is not None:
            out[k].append((d, r))

    for h in sorted(hol):
        before = [d for d in tdays if d < h][-2:]
        if len(before) == 2 and (h - before[1]).days <= 4:
            add("H1", before[1], trade(px, before[0] + T("23h"), before[1] + T("19h"), 1, costs))
    for d in tdays:
        if d.weekday() == 4 and d.day <= 7:
            add("H2", d, trade(px, d - T(days=1) + T("23h"), d + T("15h25min"), 1, costs))
        if d.weekday() == 0:
            a, b = px.at(d - T(days=3) + T("23h45min")), px.at(d + T("1h30min"))
            if a is not None and b is not None and a != b:
                side = -1 if b > a else 1
                add("H3", d, trade(px, d + T("1h30min"), d + T("23h"), side, costs))
    d1 = m.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    d1 = d1[d1.index.weekday < 5]
    hi, lo, cl = d1.high.to_numpy(), d1.low.to_numpy(), d1.close.to_numpy()
    idx = m.index.values
    mh, ml = m.high.to_numpy(), m.low.to_numpy()
    for i in range(2, len(d1)):
        day = d1.index[i]
        if hi[i - 1] < hi[i - 2] and lo[i - 1] > lo[i - 2]:
            a = np.searchsorted(idx, (day + T("1h30min")).to_datetime64())
            b = np.searchsorted(idx, (day + T("23h")).to_datetime64())
            if b - a < 60:
                continue
            up = np.nonzero(mh[a:b] >= hi[i - 1])[0]
            dn = np.nonzero(ml[a:b] <= lo[i - 1])[0]
            if not len(up) and not len(dn):
                continue
            side, j = (1, up[0]) if (len(up) and (not len(dn) or up[0] < dn[0])) else (-1, dn[0])
            entry = hi[i - 1] if side == 1 else lo[i - 1]
            ex = px.at(day + T("23h"))
            if ex is None:
                continue
            r = side * (ex / entry - 1) * 100 - (COST if costs else 0)
            add("H4", day, r)
        if i >= 3 and cl[i - 1] < cl[i - 2] < cl[i - 3] < (cl[i - 4] if i >= 4 else np.inf):
            add("H5", day, trade(px, d1.index[i - 1] + T("23h"), day + T("23h"), 1, costs))
    return {k: pd.Series([r for _, r in v], index=pd.DatetimeIndex([d for d, _ in v])).sort_index() for k, v in out.items()}


def main(a):
    g = run(load(a[0], end="2024-12-01"))
    sv = run(clean(load(a[1], end="2024-12-01")), costs=False)
    pp = run(load(a[2]))
    res = {}
    for k in g:
        sp = split(g[k])
        o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
        ok = bool(o.get("gem_pct", -1) > 0 and o.get("t", 0) >= 2.58 and v.get("gem_pct", -1) > 0
                  and t.get("gem_pct", -1) > 0 and (t.get("PF") or 0) >= 1.10 and summ(sv[k]).get("gem_pct", -1) > 0)
        res[k] = {**sp, "zilver_bruto": summ(sv[k]), "pepperstone_info": summ(pp[k]), "geslaagd": ok}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan8.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
