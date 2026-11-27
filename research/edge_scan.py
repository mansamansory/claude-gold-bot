"""Onderzoeksronde 'edge scan' (27-11-2026): 15 VOORAF vastgelegde hypotheses, eerlijk getoetst.

Data: XAUUSD H4 (echte H4 vanaf 2016), XAUUSD D1 en XAGUSD D1 (2006-2026) uit EXPORT_SWING.bat.
Elke hypothese = één vaste regel; alleen de RICHTING (long/short) wordt gekozen in het ontwikkeldeel.
Validatie en test moeten die richting daarna bevestigen. Geen andere parameters, geen tuning.

Hypotheses
 S1..S6  Tijdvak (H4, New Yorkse tijd 17,21,01,05,09,13 uur): positie van open tot close van dat H4-blok.
 W1..W5  Weekdag (D1, ma..vr): positie van open tot close van die dag.
 R1      Na een dag met daling > 1,5×ATR(20): positie de volgende dag (open→close).
 R2      Na een dag met stijging > 1,5×ATR(20): positie de volgende dag.
 G1      Maandaggap (maandag-open t.o.v. vrijdag-close): positie in tegenrichting van de gap tijdens maandag
         (richting 'met de gap' wordt gekozen als ontwikkeling dat zegt).
 L1      Zilver-voorloper: richting van gisteren's zilverdag → goudpositie vandaag (open→close).
Posities binnen één H4-blok of één handelsdag kruisen de swap-rollover niet → geen swap.
Kosten per trade: 0,32 USD/oz bij 3.650 USD (= 0,00877%), meegeschaald met de prijs; ook getoetst met 2× kosten.

Criteria (vooraf): ontwikkeling |t| ≥ 2,94 (Bonferroni: 5% / 15 hypotheses, tweezijdig),
validatie én test dezelfde richting met gemiddelde > 0 en PF ≥ 1,10, en test nog positief bij 2× kosten.
Gebruik: python -m research.edge_scan <XAUUSD_H4.csv> <XAUUSD_D1.csv> <XAGUSD_D1.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

COST_FRAC = 0.32 / 3650.0
T_CRIT = 2.94
NY = "America/New_York"


def load(path: str) -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    d = d[~d.index.duplicated(keep="last")]
    return d[["open", "high", "low", "close"]]


def atr(d: pd.DataFrame, n=20) -> pd.Series:
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def stats(r: np.ndarray) -> dict:
    """r = rendementen in procent na kosten."""
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    gw, gl = r[r > 0].sum(), -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_pct": round(float(r.mean()), 4), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))) if sd else 0, 2),
            "PF": round(float(gw / gl), 2) if gl else None, "winrate": round(float((r > 0).mean() * 100), 1),
            "totaal_pct": round(float(r.sum()), 1)}


def evaluate(name: str, idx: pd.DatetimeIndex, gross: np.ndarray, cuts) -> dict:
    """gross = bruto rendement (fractie) van een LONG-positie per gebeurtenis; richting gekozen op ontwikkeling."""
    parts = {"ontwikkeling": idx < cuts[0], "validatie": (idx >= cuts[0]) & (idx < cuts[1]), "test": idx >= cuts[1]}
    dev = gross[parts["ontwikkeling"]]
    side = 1 if dev.mean() > 0 else -1
    out = {"hypothese": name, "richting": "LONG" if side > 0 else "SHORT"}
    for k, m in parts.items():
        out[k] = stats((side * gross[m] - COST_FRAC) * 100)
    out["test_2x_kosten"] = stats((side * gross[parts["test"]] - 2 * COST_FRAC) * 100)
    o, v, t, t2 = out["ontwikkeling"], out["validatie"], out["test"], out["test_2x_kosten"]
    out["geslaagd"] = bool(
        o.get("n", 0) > 30 and abs(o.get("t", 0)) >= T_CRIT and o.get("gem_pct", 0) > 0
        and v.get("gem_pct", -1) > 0 and (v.get("PF") or 0) >= 1.10
        and t.get("gem_pct", -1) > 0 and (t.get("PF") or 0) >= 1.10 and t2.get("gem_pct", -1) > 0)
    return out


def cuts_for(idx: pd.DatetimeIndex):
    n = len(idx)
    return idx[int(n * .6)], idx[int(n * .8)]


def run(h4p: str, d1p: str, agp: str) -> dict:
    res, info = [], {}
    # --- tijdvakken H4 (alleen echte H4-data vanaf 2016) ---
    h4 = load(h4p)
    h4 = h4[h4.index >= "2016-06-01"]
    ny_h = h4.index.tz_convert(NY).hour
    gross = (h4.close / h4.open - 1).values
    c = cuts_for(h4.index)
    info["H4"] = [str(h4.index[0].date()), str(h4.index[-1].date()), len(h4), [str(x.date()) for x in c]]
    for i, hr in enumerate((17, 21, 1, 5, 9, 13), 1):
        m = ny_h == hr
        res.append(evaluate(f"S{i} tijdvak NY {hr:02d}:00 (+4u)", h4.index[m], gross[m], c))
    # --- dagdata ---
    d1 = load(d1p)
    # alleen ma..vr in servertijd (= NY + 7u); korte zondagkaarsjes vallen weg
    wd = (d1.index + pd.Timedelta(hours=7)).tz_convert(NY).weekday  # servertijd-dag via NY+7
    d1 = d1[wd < 5]
    wd = wd[wd < 5]
    c = cuts_for(d1.index)
    info["D1"] = [str(d1.index[0].date()), str(d1.index[-1].date()), len(d1), [str(x.date()) for x in c]]
    day = (d1.close / d1.open - 1).values
    for i, nm in enumerate(("ma", "di", "wo", "do", "vr")):
        m = wd == i
        res.append(evaluate(f"W{i + 1} weekdag {nm}", d1.index[m], day[m], c))
    a = atr(d1).values
    cc = (d1.close - d1.close.shift(1)).values
    nxt = np.roll(day, -1)
    valid = ~np.isnan(a)
    valid[-1] = False
    dn = valid & (cc < -1.5 * a)
    up = valid & (cc > 1.5 * a)
    idx_n = np.array(list(d1.index[1:]) + [d1.index[-1]])  # datum van de handelsdag erna
    res.append(evaluate("R1 dag na grote daling (>1,5 ATR)", pd.DatetimeIndex(idx_n[dn]), nxt[dn], c))
    res.append(evaluate("R2 dag na grote stijging (>1,5 ATR)", pd.DatetimeIndex(idx_n[up]), nxt[up], c))
    # maandaggap: positie in richting -sign(gap) → long-rendement × -sign(gap)
    prev_close = d1.close.shift(1).values
    mon = (wd == 0) & ~np.isnan(prev_close)
    gap = d1.open.values / prev_close - 1
    sig = -np.sign(gap[mon])
    keep = sig != 0
    res.append(evaluate("G1 maandaggap terugdraaien", d1.index[mon][keep], (sig * day[mon])[keep], c))
    # zilver-voorloper
    ag = load(agp)
    agr = (ag.close / ag.close.shift(1) - 1)
    agr.index = agr.index.normalize()
    gk = d1.index.normalize()
    # gisteren = vorige handelsdag van goud
    prev_day = pd.DatetimeIndex([pd.NaT] + list(gk[:-1]))
    prev_ag = agr.reindex(prev_day).values
    ok = ~np.isnan(prev_ag) & (prev_ag != 0)
    res.append(evaluate("L1 zilver gisteren → goud vandaag", d1.index[ok], (np.sign(prev_ag[ok]) * day[ok]), c))
    return {"info": info, "criteria": {"t_ontwikkeling_min": T_CRIT, "PF_min": 1.10, "kosten_frac": COST_FRAC},
            "hypotheses": res, "aantal_geslaagd": sum(r["geslaagd"] for r in res)}


def main():
    out = run(*sys.argv[1:4])
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan.json").write_text(json.dumps(out, indent=1))
    for r in out["hypotheses"]:
        o, v, t = r["ontwikkeling"], r["validatie"], r["test"]
        print(f"{r['hypothese'][:38]:38} {r['richting']:5} ontw n={o.get('n')} gem={o.get('gem_pct')} t={o.get('t')} | "
              f"val gem={v.get('gem_pct')} PF={v.get('PF')} | test gem={t.get('gem_pct')} PF={t.get('PF')} t={t.get('t')}"
              f" | {'GESLAAGD' if r['geslaagd'] else '-'}")
    print("info", out["info"], "geslaagd:", out["aantal_geslaagd"])


if __name__ == "__main__":
    main()
