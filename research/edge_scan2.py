"""Onderzoeksronde 2 (29-11-2026) — VOORAF vastgelegd en gecommit vóór de eerste run.

Doel: klaarstaan voor beide uitkomsten van de S1-vooruitmeting (beoordeling eind feb 2027).
Spoor A = S1 uitbreiden (als S1 werkt). Spoor B = losstaande alternatieven (als S1 faalt).
Al eerder getest en hier NIET opnieuw: EMA, SMC, Aziatische breakout, candlepatronen, ML, Donchian/momentum,
H4-tijdvakken, weekdagen, reversal na grote dag, maandaggap, zilver-voorloper.

Spoor A
 A1  S1 op ZILVER als handelbare regel: LONG 01:30 server, stop 1,5×ATR(14) H1, uit 03:59 server (M1, 2 jaar).
     Kosten zilver (aanname, nog niet gemeten): spread 0,025 + slippage 0,005 + commissie 0,0014 USD/oz.
     Gevoeligheid: kosten ×2.
 A2  S1-portefeuille goud + zilver: per dag het gemiddelde van beide S1-blokken (H4, 2016-2026, kosten
     relatief), om te zien of spreiden de betrouwbaarheid (t) verhoogt.
Spoor B (alleen D1, 20 jaar, positie open→close binnen de dag → geen swap; kosten 0,32 USD/oz bij 3.650, meegeschaald)
 B1  Turn-of-the-month: LONG op de laatste handelsdag van de maand en de eerste 3 handelsdagen van de nieuwe maand.
 B2  Januari-effect: LONG op elke handelsdag in januari.
 B3  Goud/zilver-ratio terug naar gemiddelde: z = (ln(goud/zilver) − gemiddelde 60d) / sd 60d op slotkoers.
     z > +2: koop zilver / verkoop goud (gelijke dollarbedragen); z < −2: omgekeerd. Instap volgende open,
     uit als z door 0 gaat of na 20 handelsdagen. Swap beide benen meegeschaald met de prijs (goud long −0,766,
     short +0,251 USD/oz/nacht bij 3.650; zilver long −0,0128, short +0,0042 USD/oz/nacht bij 44 — aanname,
     zelfde verhouding als goud). Kosten beide benen. Rendement in % van één been.
Criteria (vooraf): Bonferroni over 5 toetsen → ontwikkeling t ≥ 2,58 (A1: 2 jaar, geen opsplitsing mogelijk →
alleen totaal t ≥ 2 én positief bij kosten ×2; telt als ondersteunend, niet als bewijs).
Spoor B/A2: alle drie delen (60/20/20) gem > 0, ontwikkeling t ≥ 2,58, validatie + test PF ≥ 1,10.
Gebruik: python -m research.edge_scan2 <datamap>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
GOLD_COST_FRAC = 0.32 / 3650.0
SILVER_COST = 0.025 + 0.005 + 0.0014
T_CRIT = 2.58


def load(path) -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    return d[~d.index.duplicated(keep="last")][["open", "high", "low", "close"]]


def st(r) -> dict:
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": int(len(r))}
    sd = r.std(ddof=1)
    gl = -r[r <= 0].sum()
    return {"n": int(len(r)), "gem": round(float(r.mean()), 4), "t": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2) if sd else 0,
            "PF": round(float(r[r > 0].sum() / gl), 2) if gl else None, "winrate": round(float((r > 0).mean() * 100), 1),
            "totaal": round(float(r.sum()), 2)}


def split_eval(idx, r) -> dict:
    idx = pd.DatetimeIndex(idx)
    n = len(r)
    i1, i2 = int(n * .6), int(n * .8)
    out = {"periode": [str(idx[0].date()), str(idx[-1].date())] if n else None,
           "ontwikkeling": st(r[:i1]), "validatie": st(r[i1:i2]), "test": st(r[i2:])}
    o, v, t = out["ontwikkeling"], out["validatie"], out["test"]
    out["geslaagd"] = bool(n > 50 and o.get("gem", -1) > 0 and o.get("t", 0) >= T_CRIT and v.get("gem", -1) > 0
                           and t.get("gem", -1) > 0 and (v.get("PF") or 0) >= 1.10 and (t.get("PF") or 0) >= 1.10)
    return out


def weekdays_only(d1: pd.DataFrame) -> pd.DataFrame:
    srv = (d1.index + pd.Timedelta(hours=7)).tz_convert(NY)   # servertijd = NY + 7u
    d1 = d1.copy()
    d1["srv_date"] = srv.date
    return d1[srv.weekday < 5]


# ------------------------------------------------------------------ spoor A
def a1_silver_s1(m1_path) -> dict:
    m = pd.read_csv(m1_path, parse_dates=["open_utc"]).set_index("open_utc")
    sv = m.index.tz_convert(NY) + pd.Timedelta(hours=7)
    m["day"], m["mins"] = sv.date, sv.hour * 60 + sv.minute
    h1 = m[["open", "high", "low", "close"]].resample("1h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1.close.shift(1)
    a = pd.concat([h1.high - h1.low, (h1.high - pc).abs(), (h1.low - pc).abs()], axis=1).max(axis=1).rolling(14).mean()
    raw = []
    for _, g in m.groupby("day"):
        g = g[(g.mins >= 90) & (g.mins < 240)]
        if len(g) < 60:
            continue
        av = a[a.index < g.index[0]]
        if av.empty or np.isnan(av.iloc[-1]):
            continue
        R = 1.5 * av.iloc[-1]
        e = g.open.iloc[0]
        x = e - R if (g.low <= e - R).any() else g.close.iloc[-1]
        raw.append((x - e, R))
    out = {"periode": [str(m.index[0].date()), str(m.index[-1].date())]}
    for k, mult in (("kosten_x1", 1), ("kosten_x2", 2)):
        out[k] = st([(p - SILVER_COST * mult) / R for p, R in raw])
    out["geslaagd_ondersteunend"] = bool(out["kosten_x1"].get("t", 0) >= 2 and out["kosten_x2"].get("gem", -1) > 0)
    return out


def s1_blocks(h4_path) -> pd.Series:
    h = load(h4_path)
    gap = pd.Series(h.index[1:] - h.index[:-1], index=h.index[:-1]).dt.total_seconds()
    ym = gap.index.year * 100 + gap.index.month
    pm = gap.groupby(ym).median()
    ok = pm[pm <= gap.median() * 1.5].index
    h = h[(h.index.year * 100 + h.index.month).isin(ok)]
    ny = h.index.tz_convert(NY)
    s = h[ny.hour == 17]
    r = s.close / s.open - 1 - GOLD_COST_FRAC
    r.index = s.index.tz_convert(NY).date
    return r[~r.index.duplicated()]


def a2_portfolio(gold_h4, silver_h4) -> dict:
    g, s = s1_blocks(gold_h4), s1_blocks(silver_h4)
    both = pd.concat([g, s], axis=1, keys=["g", "s"]).dropna()
    port = both.mean(axis=1) * 100
    res = split_eval(pd.to_datetime(both.index), port.values)
    res["correlatie_goud_zilver"] = round(float(both.g.corr(both.s)), 2)
    res["alleen_goud"] = st(both.g.values * 100)
    return res


# ------------------------------------------------------------------ spoor B
def b1_b2(d1_path) -> dict:
    d = weekdays_only(load(d1_path))
    # kosten meegeschaald met de prijs: COST_FRAC is een fractie → simpelweg aftrekken
    d["r"] = (d.close / d.open - 1 - GOLD_COST_FRAC) * 100
    sd = pd.to_datetime(d.srv_date)
    ym = sd.dt.year.values * 100 + sd.dt.month.values
    d["ym"] = ym
    # positie binnen de maand
    d["nr"] = d.groupby("ym").cumcount()
    d["nr_rev"] = d.groupby("ym").cumcount(ascending=False)
    tom = (d.nr <= 2) | (d.nr_rev == 0)
    jan = sd.dt.month.values == 1
    return {"B1_turn_of_month": split_eval(d.index[tom], d.r[tom].values),
            "B1_basis_overige_dagen": st(d.r[~tom].values),
            "B2_januari": split_eval(d.index[jan], d.r[jan].values),
            "B2_basis_overige_maanden": st(d.r[~jan].values)}


def b3_ratio(gold_d1, silver_d1) -> dict:
    g, s = weekdays_only(load(gold_d1)), weekdays_only(load(silver_d1))
    g.index, s.index = pd.to_datetime(g.srv_date), pd.to_datetime(s.srv_date)
    g, s = g[~g.index.duplicated()], s[~s.index.duplicated()]
    df = pd.concat([g[["open", "close"]].add_prefix("g_"), s[["open", "close"]].add_prefix("s_")], axis=1).dropna()
    lr = np.log(df.g_close / df.s_close)
    z = (lr - lr.rolling(60).mean()) / lr.rolling(60).std()
    trades, i, n = [], 61, len(df)
    swap_g = {1: -0.766 / 3650, -1: 0.251 / 3650}     # fractie per nacht
    swap_s = {1: -0.0128 / 44, -1: 0.0042 / 44}
    while i < n - 1:
        zi = z.iloc[i]
        if abs(zi) > 2:
            side_g = -1 if zi > 2 else 1     # ratio hoog → goud short, zilver long
            ent = i + 1
            j = ent
            while j < n - 1 and (j - ent) < 20 and not ((side_g == -1 and z.iloc[j] <= 0) or (side_g == 1 and z.iloc[j] >= 0)):
                j += 1
            ex = j + 1 if j + 1 < n else j     # uit op de volgende open
            gp = side_g * (df.g_open.iloc[ex] / df.g_open.iloc[ent] - 1)
            sp = -side_g * (df.s_open.iloc[ex] / df.s_open.iloc[ent] - 1)
            nights = (df.index[ex] - df.index[ent]).days
            sw = nights * (swap_g[side_g] + swap_s[-side_g])
            cost = GOLD_COST_FRAC + SILVER_COST / 44
            trades.append((df.index[ent], (gp + sp + sw - cost) * 100))
            i = ex + 1
        else:
            i += 1
    if not trades:
        return {"n": 0}
    idx, r = zip(*trades)
    return split_eval(idx, np.array(r))


def main():
    d = Path(sys.argv[1])
    out = {
        "A1_s1_zilver": a1_silver_s1(d / "history_XAGUSD_M1.csv"),
        "A2_s1_goud_plus_zilver": a2_portfolio(d / "history_XAUUSD_H4.csv", d / "history_XAGUSD_H4.csv"),
        **b1_b2(d / "history_XAUUSD_D1.csv"),
        "B3_goud_zilver_ratio": b3_ratio(d / "history_XAUUSD_D1.csv", d / "history_XAGUSD_D1.csv"),
    }
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan2.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
