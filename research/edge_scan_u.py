"""Ronde U (short + daytrade) — VOORAF vastgelegd 08-12-2026 volgens research/PROTOCOL.md, vóór de eerste run.

Bronnen: Blose & Gondhalekar (2014, 2018) — COMEX-goud: nachtrendement positief, dagrendement negatief, effect wel
afgezwakt; CBS-scriptie (Copenhagen Business School) — goud stijgt in Oosterse uren en daalt de rest van de dag;
TradingView 'RVWAP Mean Reversion Strategy' (terug binnen de 2σ-VWAP-band → terug naar VWAP); TradingView-ideeën
XAUUSD 'short on the pullback' (EMA20 < EMA50, instap op terugval naar de EMA met bevestigingscandle);
'climax bar'-omkeer (veelgebruikte daytrade-regel: extreem grote candle → terugval naar het midden).
Data: Forex Tester M1 bid, servertijd = NY + 7 u. Splitsing: ontwikkeling 2003-14, validatie 2015-19, test 2020-24
(jaar van instap); 2025-26 alleen info. Kosten 0,32/3650 × prijs; swap per nacht long −0,766 / short +0,251 per 3650.
Stop/doel op M1; raakt één minuut beide → stop. LONG en SHORT apart gerapporteerd.

 U1 Short COMEX-dagzitting: SHORT 08:20 NY → uit 13:30 NY, elke handelsdag. Risico-eenheid ATR(14) M30. Geen stop.
 U2 Short westerse uren: SHORT 03:00 NY (Londen open) → uit 16:55 NY (vóór dagpauze). Risico-eenheid ATR(20) D1 × 0,5.
 U3 VWAP-2σ terugkeer: VWAP vanaf serverdag 00:00 met tick-volume, σ = volume-gewogen standaardafwijking van de
    typische prijs. Tussen 09:00 en 22:00 server: vorige M15 sloot boven VWAP + 2σ en deze M15 sluit eronder → SHORT
    op de volgende open; stop = hoogste high van de laatste 3 M15 + 0,1×ATR(14,M15); doel = VWAP op het signaal;
    spiegel LONG. Uit uiterlijk 23:00 server. Max 1 trade per dag. Doel < 0,5R of risico < 0,03% prijs → overslaan.
 U4 EMA-pullback (H1): SHORT als EMA20 < EMA50 < EMA200 en slot < EMA50, de candle raakt EMA20 (high ≥ EMA20) en sluit
    bearish onder EMA20 → instap volgende open; stop = hoogste high laatste 3 H1 + 0,1×ATR(14,H1); doel 2R; max 24 H1.
    Spiegel LONG (EMA20 > EMA50 > EMA200). Eén positie tegelijk; swap telt mee.
 U5 Climax-candle omkeer (M15): range > 3×ATR(14,M15) en slot in de bovenste 25% → SHORT op de volgende open,
    stop = high + 0,1×ATR, doel = midden van de candle, uit na 8 M15-candles. Spiegel LONG (slot in onderste 25%).
    Eén positie tegelijk.
Criterium: ontwikkeling gem R > 0 en t ≥ vereiste t (teller na registratie van deze 5); validatie gem R > 0;
test gem R > 0 en PF ≥ 1,10; zilver (opgeschoond, ≤ 2024) gem R > 0. Kluis alleen als alles gehaald is.
Gebruik: python -m research.edge_scan_u <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv>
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
from research.edge_scan_t import px_at

NY = "America/New_York"
H = pd.Timedelta


def load_v(path, end="2026-11-01"):
    d = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close", "tick_volume"], parse_dates=["open_utc"])
    d = d.drop_duplicates("open_utc", keep="last").sort_values("open_utc")
    d = d[d.open_utc < pd.Timestamp(end, tz="UTC")]
    srv = d.open_utc.dt.tz_convert(NY).dt.tz_localize(None) + H(hours=7)
    return d.set_index(srv)[["open", "high", "low", "close", "tick_volume"]]


def bars(m, rule):
    return m.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()


def atr(b, n=14):
    pc = b.close.shift(1)
    tr = pd.concat([b.high - b.low, (b.high - pc).abs(), (b.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def timeblock(m, start_ny, end_ny, unit_kind):
    days = pd.DatetimeIndex(m.index.normalize().unique())
    days = days[days.weekday < 5]
    t0, t1 = days + H("7h") + H(start_ny), days + H("7h") + H(end_ny)
    t0 = t0.where(t0 < days + H("1D"), t0 - H("1D"))   # 03:00 NY = 10:00 server zelfde dag (blijft binnen dag)
    p0, p1 = px_at(m, t0), px_at(m, t1)
    if unit_kind == "m30":
        u = atr(bars(m, "30min")).reindex(t0, method="ffill").to_numpy()
    else:
        d = daily(m)
        u = (d.atr.shift(1) * 0.5).reindex(days).to_numpy()
    out = []
    for k in range(len(days)):
        if np.isnan([p0[k], p1[k], u[k]]).any() or u[k] <= 0:
            continue
        out.append((t0[k], -1, (-(p1[k] - p0[k]) - COST_F * p0[k]) / u[k]))
    return out


def follow(idx, Hh, Ll, Cc, q, z, side, e, sl, tp):
    for k in range(q, z):
        if (side == 1 and Ll[k] <= sl) or (side == -1 and Hh[k] >= sl):
            return sl, k
        if tp is not None and ((side == 1 and Hh[k] >= tp) or (side == -1 and Ll[k] <= tp)):
            return tp, k
    return Cc[z - 1], z - 1


def vwap_fade(m):
    f = bars(m, "15min")
    a15 = atr(f)
    tp_ = (f.high + f.low + f.close) / 3
    day = f.index.normalize()
    v = f.tick_volume.clip(lower=1)
    cv = v.groupby(day).cumsum()
    vw = (tp_ * v).groupby(day).cumsum() / cv
    var = ((tp_ ** 2) * v).groupby(day).cumsum() / cv - vw ** 2
    sd = np.sqrt(var.clip(lower=0))
    up, dn = vw + 2 * sd, vw - 2 * sd
    idx = m.index.values
    Hh, Ll, Cc, Oo = m.high.to_numpy(), m.low.to_numpy(), m.close.to_numpy(), m.open.to_numpy()
    out, done = [], set()
    C, Hf, Lf = f.close.to_numpy(), f.high.to_numpy(), f.low.to_numpy()
    for i in range(3, len(f)):
        t = f.index[i]
        d0 = t.normalize()
        if d0 in done or not (9 <= t.hour < 22) or f.index[i - 1].normalize() != d0 or np.isnan(a15.iat[i]):
            continue
        side = 0
        if C[i - 1] > up.iat[i - 1] and C[i] < up.iat[i]:
            side = -1
        elif C[i - 1] < dn.iat[i - 1] and C[i] > dn.iat[i]:
            side = 1
        if not side:
            continue
        q = np.searchsorted(idx, np.datetime64(t + H("15min")))
        z = np.searchsorted(idx, np.datetime64(d0 + H("23h")))
        if q >= z:
            continue
        e = Oo[q]
        sl = (Hf[i - 2:i + 1].max() + 0.1 * a15.iat[i]) if side == -1 else (Lf[i - 2:i + 1].min() - 0.1 * a15.iat[i])
        tp = vw.iat[i]
        risk = abs(e - sl)
        if risk < 0.0003 * e or side * (tp - e) < 0.5 * risk or side * (sl - e) >= 0:
            continue
        x, _ = follow(idx, Hh, Ll, Cc, q, z, side, e, sl, tp)
        out.append((t, side, (side * (x - e) - COST_F * e) / risk))
        done.add(d0)
    return out


def ema_pullback(m):
    h = bars(m, "1h")
    e20, e50, e200 = (h.close.ewm(span=n, adjust=False).mean() for n in (20, 50, 200))
    a = atr(h)
    O, Hh, Ll, C, idx = h.open.to_numpy(), h.high.to_numpy(), h.low.to_numpy(), h.close.to_numpy(), h.index
    out, i = [], 200
    while i < len(h) - 2:
        side = 0
        if e20.iat[i] < e50.iat[i] < e200.iat[i] and C[i] < e50.iat[i] and Hh[i] >= e20.iat[i] and C[i] < e20.iat[i] and C[i] < O[i]:
            side = -1
        elif e20.iat[i] > e50.iat[i] > e200.iat[i] and C[i] > e50.iat[i] and Ll[i] <= e20.iat[i] and C[i] > e20.iat[i] and C[i] > O[i]:
            side = 1
        if not side or np.isnan(a.iat[i]):
            i += 1
            continue
        e = O[i + 1]
        sl = (Hh[i - 2:i + 1].max() + 0.1 * a.iat[i]) if side == -1 else (Ll[i - 2:i + 1].min() - 0.1 * a.iat[i])
        risk = abs(e - sl)
        if risk < 0.0003 * e or side * (sl - e) >= 0:
            i += 1
            continue
        tp = e + side * 2 * risk
        x, j = None, i + 1
        for j in range(i + 1, min(i + 25, len(h))):
            if (side == 1 and Ll[j] <= sl) or (side == -1 and Hh[j] >= sl):
                x = sl
                break
            if (side == 1 and Hh[j] >= tp) or (side == -1 and Ll[j] <= tp):
                x = tp
                break
        if x is None:
            x = C[j]
        pnl = side * (x - e) - COST_F * e + (SWL if side == 1 else SWS) * e * nights(idx[i + 1], idx[j])
        out.append((idx[i], side, pnl / risk))
        i = j + 1
    return out


def climax(m):
    f = bars(m, "15min")
    a = atr(f)
    O, Hh, Ll, C, idx = f.open.to_numpy(), f.high.to_numpy(), f.low.to_numpy(), f.close.to_numpy(), f.index
    out, i = [], 15
    while i < len(f) - 2:
        A = a.iat[i - 1]
        rng = Hh[i] - Ll[i]
        if np.isnan(A) or rng <= 3 * A or idx[i + 1] - idx[i] > H("1h"):
            i += 1
            continue
        pos = (C[i] - Ll[i]) / rng
        side = -1 if pos >= 0.75 else (1 if pos <= 0.25 else 0)
        if not side:
            i += 1
            continue
        e = O[i + 1]
        sl = Hh[i] + 0.1 * A if side == -1 else Ll[i] - 0.1 * A
        tp = (Hh[i] + Ll[i]) / 2
        risk = abs(e - sl)
        if risk < 0.0003 * e or side * (tp - e) <= 0 or side * (sl - e) >= 0:
            i += 1
            continue
        x, j = None, i + 1
        for j in range(i + 1, min(i + 9, len(f))):
            if (side == 1 and Ll[j] <= sl) or (side == -1 and Hh[j] >= sl):
                x = sl
                break
            if (side == 1 and Hh[j] >= tp) or (side == -1 and Ll[j] <= tp):
                x = tp
                break
        if x is None:
            x = C[j]
        out.append((idx[i], side, (side * (x - e) - COST_F * e) / risk))
        i = j + 1
    return out


HYP = (("U1_short_COMEX_dag", lambda m: timeblock(m, "8h20min", "13h30min", "m30")),
       ("U2_short_westerse_uren", lambda m: timeblock(m, "3h", "16h55min", "d1")),
       ("U3_VWAP_2sigma_terugkeer", vwap_fade), ("U4_EMA_pullback_H1", ema_pullback), ("U5_climax_omkeer_M15", climax))


def main(gold, silver):
    req_t = teller.register("ronde U (short + daytrade) 08-12", 5, "2026-12-08")
    g, s = load_v(gold), clean(load_v(silver))
    res = {"vereiste_t": round(req_t, 2)}
    for name, fn in HYP:
        tr = fn(g)
        r = evaluate(tr, req_t)
        r["zilver"] = st([x[2] for x in fn(s) if x[0].year <= 2024])
        r["geslaagd"] = bool(r["geslaagd_goud"] and r["zilver"].get("gem_R", -1) > 0)
        res[name] = r
        print(name, json.dumps({k: r[k] for k in ("ontwikkeling", "validatie", "test", "LONG", "SHORT", "zilver", "geslaagd")}), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan_u.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
