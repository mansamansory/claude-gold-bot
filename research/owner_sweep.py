"""Strategie van de EIGENAAR (01-12-2026, eigen handmatige demo-trades 25-11 t/m 01-12) — VOORAF vastgelegd.

Zijn beschrijving: "kijken naar het hoogste en laagste punt van het H4-tijdsframe, inzoomen tot M15, en een
beslissende keuze maken nadat ik had gezien of de koers boven het hoogste punt en weer terug zou gaan om een
downtrend te creëren, of andersom. 0,1 lot met SL €100 en TP €250."
Vertaling (vast; 0,1 lot goud = 10 oz → €100 ≈ $108 ≈ 10,80 USD koers; €250 ≈ 27,00 USD koers; TP/SL = 2,5):
 U1  Referentie = high/low van de LAATST AFGESLOTEN H4-candle (H4 volgens broker: servertijd 00/04/08/12/16/20).
     M15: high boven H4-high én slot weer onder H4-high → SHORT op de open van de volgende M15.
          low onder H4-low én slot weer boven H4-low → LONG.
     SL 10,80 en TP 27,00 USD vanaf instap. Max 1 trade tegelijk; na 24 uur zonder SL/TP: sluiten op slot.
 U2  Zelfde, maar referentie = hoogste high / laagste low van de laatste 6 afgesloten H4-candles (± 1 dag).
Data: XAUUSD M1 (dec-2024 t/m nov-2026). Kosten 0,32 USD/oz. R = 10,80 USD (vast).
Criteria (vooraf): Bonferroni 2 → ontwikkeling t ≥ 2,24 en gem > 0; validatie + test gem > 0, PF ≥ 1,10.
Kruistoets: zilver met SL/TP meegeschaald naar de prijsverhouding (zilverkosten 0,031 USD/oz).
Beschrijvend: resultaat per sessie (Azië 00-08, Londen 08-14, New York 14-24 servertijd) en zijn trefkans.
Gebruik: python -m research.owner_sweep <XAUUSD_M1.csv> [<XAGUSD_M1.csv>]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
T_CRIT = 2.24


def load(path) -> pd.DataFrame:
    m = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    m = m[~m.index.duplicated(keep="last")][["open", "high", "low", "close"]]
    srv = m.index.tz_convert(NY) + pd.Timedelta(hours=7)
    m["srv"] = srv.tz_localize(None)            # servertijd (naïef) voor H4-indeling
    return m


def run(m: pd.DataFrame, n_h4: int, sl_usd: float, tp_usd: float, cost: float):
    s = m.set_index("srv")
    h4 = s[["open", "high", "low", "close"]].resample("4h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    m15 = s[["open", "high", "low", "close"]].resample("15min").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    ref_hi = h4.high.rolling(n_h4).max()
    ref_lo = h4.low.rolling(n_h4).min()
    # referentie geldig vanaf het EINDE van de H4-candle → verschuif index 4 uur
    ref = pd.DataFrame({"hi": ref_hi.values, "lo": ref_lo.values}, index=h4.index + pd.Timedelta(hours=4))
    ref = ref.reindex(m15.index, method="ffill")
    O, H, L, C = s.open.values, s.high.values, s.low.values, s.close.values
    tidx = s.index
    trades, busy = [], pd.Timestamp.min
    rows = list(zip(m15.index, m15.high.values, m15.low.values, m15.close.values, ref.hi.values, ref.lo.values))
    for k, (t, h, l, c, rh, rl) in enumerate(rows[:-1]):
        if np.isnan(rh) or t < busy:
            continue
        side = -1 if (h > rh and c < rh) else (1 if (l < rl and c > rl) else 0)
        if not side:
            continue
        t_in = rows[k + 1][0]
        i0 = tidx.searchsorted(t_in)
        if i0 >= len(tidx):
            break
        e = O[i0]
        sl, tp = e - side * sl_usd, e + side * tp_usd
        end = tidx.searchsorted(t_in + pd.Timedelta(hours=24))
        px, j = None, i0
        for j in range(i0, min(end, len(tidx))):
            if (side == 1 and L[j] <= sl) or (side == -1 and H[j] >= sl):
                px = sl
                break
            if (side == 1 and H[j] >= tp) or (side == -1 and L[j] <= tp):
                px = tp
                break
        if px is None:
            px = C[j]
        r = (side * (px - e) - cost) / sl_usd
        trades.append((t_in, side, r))
        busy = tidx[j] + pd.Timedelta(minutes=1)
    return trades


def st(r) -> dict:
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    gl = -r[r <= 0].sum()
    return {"n": int(len(r)), "gem_R": round(float(r.mean()), 3), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2) if sd else 0,
            "PF": round(float(r[r > 0].sum() / gl), 2) if gl else None, "winrate": round(float((r > 0).mean() * 100), 1),
            "totaal_R": round(float(r.sum()), 1)}


def evaluate(tr) -> dict:
    r = np.array([x[2] for x in tr])
    n = len(r)
    i1, i2 = int(n * .6), int(n * .8)
    sess = {"Azie_00-08": [], "Londen_08-14": [], "NewYork_14-24": []}
    for t, _, x in tr:
        k = "Azie_00-08" if t.hour < 8 else ("Londen_08-14" if t.hour < 14 else "NewYork_14-24")
        sess[k].append(x)
    out = {"ontwikkeling": st(r[:i1]), "validatie": st(r[i1:i2]), "test": st(r[i2:]), "alle": st(r),
           "LONG": st([x for _, s_, x in tr if s_ == 1]), "SHORT": st([x for _, s_, x in tr if s_ == -1]),
           "per_sessie_servertijd": {k: st(v) for k, v in sess.items()}}
    o, v, t = out["ontwikkeling"], out["validatie"], out["test"]
    out["geslaagd"] = bool(n > 50 and o.get("gem_R", -1) > 0 and o.get("t", 0) >= T_CRIT and v.get("gem_R", -1) > 0
                           and t.get("gem_R", -1) > 0 and (v.get("PF") or 0) >= 1.10 and (t.get("PF") or 0) >= 1.10)
    return out


def main():
    g = load(sys.argv[1])
    res = {}
    for name, n in (("U1_vorige_H4", 1), ("U2_laatste_6_H4", 6)):
        res[f"{name}_goud"] = evaluate(run(g, n, 10.80, 27.00, 0.32))
    if len(sys.argv) > 2:
        s = load(sys.argv[2])
        f = float(s.close.median() / g.close.median())
        for name, n in (("U1_vorige_H4", 1), ("U2_laatste_6_H4", 6)):
            res[f"{name}_zilver"] = evaluate(run(s, n, 10.80 * f, 27.00 * f, 0.031))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/owner_sweep.json").write_text(json.dumps(res, indent=1, default=str))
    for k, v in res.items():
        print(k, {x: v[x] for x in ("ontwikkeling", "validatie", "test", "geslaagd")})
        print("   sessies:", v["per_sessie_servertijd"], "| LONG", v["LONG"], "| SHORT", v["SHORT"])


if __name__ == "__main__":
    main()
