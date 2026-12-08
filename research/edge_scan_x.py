"""Ronde X (andere markten) — VOORAF vastgelegd 08-12-2026, vóór de eerste run. Opdracht eigenaar: 'kijk of naast goud
andere koersen winstgevend zijn'. Alleen data die al binnen is; geen orders, geen botwijziging.

 X1 G1-weekend op ZILVER apart (Forex Tester M1 2003-24): LONG vr 21:00-21:14 server (eerste minuut-open), uit ma 01:30
    server (open). Let op: zilver was eerder de kruistoets van G1 (geheel +0,149%, t 5,95) — dus niet blind; hier
    alleen uitgesplitst per periode 2003-14 / 2015-19 / 2020-24. Kosten 0,025/35 × prijs (spread zilver ≈ 0,025 bij 35),
    swap long 3 nachten × −0,0008 (≈ −0,03 USD/oz per nacht bij 35).
 X2 G1-weekend op PLATINA (Pepperstone H4 2012-26): LONG op de open van de vr-20:00-H4-candle, uit op de open van de
    ma-04:00-H4-candle (na de heropening). Splitsing 2012-17 / 2018-21 / 2022-26. Kosten 0,15% van de prijs per trade
    (ruime spread platina), swap niet bekend → 3 nachten × −0,02% aangenomen.
 X3 Short maandag (W3) op ZILVER (FT, 2003-24, zelfde splitsing als goud) en PLATINA (H4: ma 04:00 open → ma 20:00-candle
    slot). Kosten als X1/X2.
 X4 US500 'nachteffect' (Cliff/Cooper/Gulen, Lou/Polk/Skouras; Pepperstone M1 dec-2024 → nov-2026, slechts 2 jaar →
    alleen indicatief): LONG om 16:15 NY (na cash-slot) tot 09:30 NY volgende handelsdag; vergelijk 'dag': LONG 09:30
    → 16:00 NY. Kosten 0,6 punt per trade; financiering long 0,02% per nacht (vrijdag → maandag 3×).
Resultaat in % van de prijs per trade, netto. Criterium (X1-X3): alle drie de periodes gem > 0, ontwikkeling t ≥
vereiste t (teller), test PF ≥ 1,10. X4: alleen beschrijvend (te kort voor een besluit).
Gebruik: python -m research.edge_scan_x <ft_XAGUSD_M1.csv> <history_XPTUSD_H4.csv> <history_US500_M1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research import teller
from research.edge_scan8 import clean
from research.owner_s1dip import load

H = pd.Timedelta


def st(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    gl = -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4), "t": round(float(r.mean() / r.std(ddof=1) * math.sqrt(len(r))), 2),
            "PF": round(float(r[r > 0].sum() / gl), 2) if gl else None, "positief_pct": round(float((r > 0).mean() * 100), 1)}


def split(tr, cuts):
    return {name: st([x for t, x in tr if a <= t.year <= b]) for name, (a, b) in cuts.items()}


def first_open(m, t, within="15min"):
    i = np.searchsorted(m.index.values, np.datetime64(t))
    if i >= len(m) or m.index[i] - t > H(within):
        return None
    return m.open.iat[i]


def g1_m1(m, cost_f, swap_night):
    out = []
    fridays = pd.DatetimeIndex(m.index.normalize().unique())
    for fr in fridays[fridays.weekday == 4]:
        e = first_open(m, fr + H("21h"))
        x = first_open(m, fr + H("3D") + H("1h30min"), "30min")
        if e is None or x is None:
            continue
        out.append((fr, ((x - e) / e - cost_f + 3 * swap_night) * 100))
    return out


def monday_short_m1(m, cost_f):
    out = []
    days = pd.DatetimeIndex(m.index.normalize().unique())
    idx = m.index.values
    for mo in days[days.weekday == 0]:
        a, z = np.searchsorted(idx, np.datetime64(mo)), np.searchsorted(idx, np.datetime64(mo + H("1D")))
        if z - a < 300:
            continue
        q = np.searchsorted(idx, idx[a] + np.timedelta64(15, "m"))
        e, x = m.open.iat[q], m.close.iat[z - 1]
        out.append((mo, (-(x - e) / e - cost_f) * 100))
    return out


def h4_trades(h, cost_f, kind):
    out = []
    o, c = h.open, h.close
    for t in h.index:
        if kind == "g1" and t.weekday() == 4 and t.hour == 20:
            t2 = t.normalize() + H("3D") + H("4h")
            if t2 in o.index:
                out.append((t, ((o[t2] - o[t]) / o[t] - cost_f - 3 * 0.0002) * 100))
        if kind == "mon" and t.weekday() == 0 and t.hour == 4:
            t2 = t.normalize() + H("20h")
            if t2 in c.index:
                out.append((t, (-(c[t2] - o[t]) / o[t] - cost_f) * 100))
    return out


def load_h4(path):
    h = pd.read_csv(path, parse_dates=["open_utc"])
    srv = h.open_utc.dt.tz_convert("America/New_York").dt.tz_localize(None) + H(hours=7)
    return h.set_index(srv)[["open", "high", "low", "close"]].sort_index()


def us500(m):
    """m op servertijd (NY+7). 16:15 NY = 23:15 server; 09:30 NY = 16:30 server; 16:00 NY = 23:00 server."""
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    night, day = [], []
    for k in range(len(days) - 1):
        d, nd = days[k], days[k + 1]
        a = first_open(m, d + H("23h15min"))
        b = first_open(m, nd + H("16h30min"))
        c0, c1 = first_open(m, d + H("16h30min")), first_open(m, d + H("23h"))
        nights = (nd - d).days
        if a and b:
            night.append((d, ((b - a) / a - 0.6 / a - 0.0002 * nights) * 100))
        if c0 and c1:
            day.append((d, ((c1 - c0) / c0 - 0.6 / c0) * 100))
    return night, day


def verdict(sp, req):
    o, v, t = (sp[k] for k in sp)
    return bool(all(x.get("gem_pct", -1) > 0 for x in (o, v, t)) and o.get("t", 0) >= req and (t.get("PF") or 0) >= 1.10)


def main(silver, xpt_h4, us500_m1):
    req = teller.register("ronde X (andere markten: zilver, platina, US500) 08-12", 4, "2026-12-08")
    s = clean(load(silver, end="2025-01-01"))
    cuts_ft = {"2003-14": (2003, 2014), "2015-19": (2015, 2019), "2020-24": (2020, 2024)}
    cuts_pt = {"2012-17": (2012, 2017), "2018-21": (2018, 2021), "2022-26": (2022, 2026)}
    res = {"vereiste_t": round(req, 2)}
    sp = split(g1_m1(s, 0.025 / 35, -0.0008), cuts_ft)
    res["X1_G1_zilver"] = {**sp, "geslaagd": verdict(sp, req)}
    h = load_h4(xpt_h4)
    sp = split(h4_trades(h, 0.0015, "g1"), cuts_pt)
    res["X2_G1_platina"] = {**sp, "geslaagd": verdict(sp, req)}
    sp_s = split(monday_short_m1(s, 0.025 / 35), cuts_ft)
    sp_p = split(h4_trades(h, 0.0015, "mon"), cuts_pt)
    res["X3_maandag_short"] = {"zilver": sp_s, "platina": sp_p, "geslaagd_zilver": verdict(sp_s, req), "geslaagd_platina": verdict(sp_p, req)}
    u = load(us500_m1)
    night, day = us500(u)
    res["X4_US500_nacht_vs_dag_indicatief"] = {"nacht": st([x for _, x in night]), "dag": st([x for _, x in day])}
    for k, v in res.items():
        print(k, json.dumps(v))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan_x.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
