"""Onderzoek: werkt bijkopen bij verlies (martingale) voor goud?

VOORREGISTRATIE (vastgelegd en gecommit vóór de eerste run, 01-12-2026).
Aanleiding: reclamevideo 'TWP Robot' (eigenaar, 01-12). Regels nagebouwd zoals in de video te zien:

Openingskader: hoogste/laagste prijs van de M1-bars 09:30–09:44 New Yorkse tijd (eerste 15-min-candle).
Signaal: eerste M5-candle (09:45–11:59 NY) die SLUIT boven de kaderbovenkant → koop,
         onder de kaderonderkant → verkoop. Instap op de open van de volgende M1-bar. Max 1 opzet per dag.
W = kaderbreedte (high − low). Eindtijd: uiterlijk 15:55 NY sluiten tegen de M1-close.
Prijzen = bid-data; kosten per eenheid per rondgang: goud 0,32 USD/oz (geschaald naar prijs 3650),
zilver 0,0314 USD/oz, US500 0,5 punt. Per M1-bar waarin stop én doel geraakt kunnen worden: stop eerst (pessimistisch).

Varianten (alle bijkopen zijn limietorders op het genoemde niveau):
  V0 geen bijkoop: 1 eenheid, stop = andere kaderkant, doel = instap ± W (1R).
  V1 video-martingale: 1 eenheid; doel instap ± W. Bereikt de prijs de andere kaderkant → koop 2 eenheden bij.
     Nieuw doel = halverwege gemiddelde prijs en eerste instap. Harde stop = 1 W voorbij de bijkoop.
  V2 volle martingale: zoals V1 maar tot 4 bijkopen (2,4,8,16 eenheden), elk 1 W verder; doel na elke
     bijkoop = halverwege gemiddelde prijs en eerste instap; harde stop 1 W voorbij de laatste bijkoop.
  V3 begrensd (risicobudget): zoals V1 maar bijkoop even groot (1 eenheid) — geen vergroting.

Maatstaf: R = winst / maximaal mogelijk verlies van de hele ladder bij de harde stop (inclusief kosten),
zodat elke variant per eenheid genomen risico wordt vergeleken. Ook: winstpercentage, grootste verlies,
max. terugval in R en t-waarde. Chronologische split 60/20/20 (ontwikkeling/validatie/test).
Een variant 'werkt' alleen als: test gemiddeld R > 0 met t ≥ 2,0 (Bonferroni 4 varianten → t ≥ 2,5),
én validatie > 0, én zilver of US500 bruto (zonder kosten) ook > 0 laat zien.
Beperking: M1-data beslaat ca. 2 jaar (dec-2024 t/m nov-2026).

Gebruik: python -m research.martingale_study <XAUUSD_M1.csv> [<XAGUSD_M1.csv>] [<US500_M1.csv>]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
COSTS = {"XAUUSD": ("frac", 0.32 / 3650.0), "XAGUSD": ("abs", 0.0314), "US500": ("abs", 0.5)}
VARIANTS = {"V0": (0, 1.0), "V1": (1, 2.0), "V2": (4, 2.0), "V3": (1, 1.0)}  # (max bijkopen, groeifactor)


def load(path) -> pd.DataFrame:
    m = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    m = m[~m.index.duplicated()]
    m.index = m.index.tz_convert(NY)
    return m


def setups(m: pd.DataFrame):
    """Per handelsdag: (richting, instap, W, kaderhoog, kaderlaag, M1-pad na instap)."""
    for day, g in m.groupby(m.index.date):
        t = g.index
        mins = t.hour * 60 + t.minute
        box = g[(mins >= 570) & (mins < 585)]
        if len(box) < 10:
            continue
        hi, lo = box.high.max(), box.low.min()
        w = hi - lo
        if w <= 0:
            continue
        sess = g[(mins >= 585) & (mins < 720)]
        if sess.empty:
            continue
        m5 = sess.resample("5min", label="left", closed="left").agg({"close": "last"}).dropna()
        sig = None
        for ts, row in m5.iterrows():
            if row.close > hi:
                sig = (1, ts); break
            if row.close < lo:
                sig = (-1, ts); break
        if sig is None:
            continue
        d, ts = sig
        after = g[(g.index >= ts + pd.Timedelta(minutes=5)) & (mins_of(g.index) < 956)]
        if len(after) < 2:
            continue
        yield day, d, float(after.open.iloc[0]), w, (lo if d == 1 else hi), after


def mins_of(idx):
    return idx.hour * 60 + idx.minute


def simulate(d, entry, w, opp, path, max_adds, growth, cost_unit):
    """Geeft (winst, max. mogelijk verlies) in prijs-eenheden × eenheden. opp = andere kaderkant."""
    sizes = [1.0] + [growth ** (k + 1) for k in range(max_adds)]
    levels = [opp - d * w * k for k in range(max_adds)]           # bijkoopniveaus
    hard = (levels[-1] - d * w) if max_adds else opp              # harde stop
    # maximaal verlies van volle ladder
    full = [entry] + levels
    max_loss = sum(s * d * (p - hard) for s, p in zip(sizes, full)) * -1 + sum(sizes) * cost_unit
    pos = [(1.0, entry)]
    target = entry + d * w
    adds = 0
    for _, b in path.iterrows():
        hi, lo = b.high, b.low
        adverse = lo if d == 1 else hi
        favour = hi if d == 1 else lo
        # bijkopen (limiet) – eerst, want ze liggen aan de verlieskant
        while adds < max_adds and (adverse - levels[adds]) * d <= 0:
            pos.append((sizes[adds + 1], levels[adds]))
            adds += 1
            tot = sum(s for s, _ in pos)
            avg = sum(s * p for s, p in pos) / tot
            target = (avg + entry) / 2
        if (adverse - hard) * d <= 0:
            return _pnl(pos, hard, d, cost_unit), max_loss, adds, "stop"
        if (favour - target) * d >= 0:
            return _pnl(pos, target, d, cost_unit), max_loss, adds, "doel"
    return _pnl(pos, float(path.close.iloc[-1]), d, cost_unit), max_loss, adds, "tijd"


def _pnl(pos, px, d, cost_unit):
    return sum(s * d * (px - p) for s, p in pos) - sum(s for s, _ in pos) * cost_unit


def stats(r: np.ndarray) -> dict:
    if len(r) == 0:
        return {"n": 0}
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 4),
            "t": round(float(r.mean() / sd * math.sqrt(len(r))), 2) if sd > 0 else None,
            "winst_pct": round(float((r > 0).mean() * 100), 1),
            "grootste_verlies_R": round(float(r.min()), 3), "max_terugval_R": round(dd, 2),
            "som_R": round(float(r.sum()), 2)}


def run(path, symbol, gross=False):
    m = load(path)
    kind, c = COSTS[symbol]
    rows = []
    for day, d, entry, w, opp, path_ in setups(m):
        cu = 0.0 if gross else (c * entry if kind == "frac" else c)
        rec = {"dag": str(day), "richting": d}
        for v, (ma, gr) in VARIANTS.items():
            pnl, ml, adds, how = simulate(d, entry, w, opp, path_, ma, gr, cu)
            rec[v] = pnl / ml if ml > 0 else 0.0
            rec[v + "_bijkopen"] = adds
            rec[v + "_uit"] = how
        rows.append(rec)
    df = pd.DataFrame(rows)
    n = len(df)
    a, b = int(n * 0.6), int(n * 0.8)
    out = {"periode": f"{df.dag.iloc[0]} t/m {df.dag.iloc[-1]}" if n else "", "dagen": n}
    for v in VARIANTS:
        r = df[v].to_numpy()
        out[v] = {"alles": stats(r), "ontwikkeling": stats(r[:a]), "validatie": stats(r[a:b]),
                  "test": stats(r[b:]), "bijkoop_pct": round(float((df[v + "_bijkopen"] > 0).mean() * 100), 1)}
    return out, df


def main(argv):
    res = {}
    gold, df = run(argv[0], "XAUUSD")
    res["XAUUSD"] = gold
    Path("reports").mkdir(exist_ok=True)
    df.to_csv("reports/martingale_trades_XAUUSD.csv", index=False)
    for p, sym in zip(argv[1:], ["XAGUSD", "US500"]):
        res[sym + "_bruto"] = run(p, sym, gross=True)[0]
    Path("reports/martingale_study.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
