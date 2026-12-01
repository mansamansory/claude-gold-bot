"""Onderzoeksronde 4 (01-12-2026) — methode VasilyTrader (TradingView), VOORAF vastgelegd vóór de eerste run.

Bronnen (aangeleverd door de eigenaar):
 - "Best Trend-Following Strategies for Gold (XAUUSD) Day Trading": 4H/1H, (1) SMA(9) kruist EMA(30) omhoog + slot
   boven beide, stop onder dichtstbijzijnde horizontale steun; (2) bullish patronen, instap bij slot boven de
   'neckline'; (3) Break of Structure: slot boven laatste Higher High, stop onder laatste Higher Low. Hij telt een
   setup als winst als de koers 1× de stopafstand in de goede richting loopt (1R-test). Alleen long, bullmarkt.
 - "GOLD (XAUUSD): Pullback From Support": sterke horizontale intraday-steun + twee opeenvolgende bullish
   'imbalance'-candles als bevestiging; alleen een doelkoers, geen stop.
Profielpagina bevat geen regels. Waar de bron iets open laat, is hieronder één vaste, neutrale invulling gekozen.

Tijdframes: H1 (uit M1, dec-2024 t/m nov-2026) en H4 (echte H4, jun-2016 t/m nov-2026). Alleen LONG (zoals de bron).
Instap op de open van de volgende candle. Stop vast; doel 2R; raakt een candle stop én doel → stop. Max looptijd
48 candles (H1) / 30 candles (H4), dan uit op slot. Geen nieuwe trade zolang er één loopt.
Kosten 0,32 USD/oz bij 3.650 en swap long −0,766 USD/oz per nacht bij 3.650 (woensdag 3×), beide meegeschaald
met de prijs. Trades met risico < 0,25×ATR(14) of > 4×ATR(14) worden overgeslagen.
"Horizontale steun" = laagste low van de laatste 20 candles (vóór de signaalcandle).

 V1 SMA(9) kruist EMA(30) omhoog en de candle sluit boven beide → stop = steun − 0,1×ATR.
 V2 Break of Structure: swingpunten met 3 candles links/rechts bevestigd; trend = laatste swing-high > vorige
    swing-high én laatste swing-low > vorige swing-low; signaal = slot boven de laatste swing-high
    → stop = laatste swing-low − 0,1×ATR.
 V3 Patroon-uitbraak (objectieve vervanger voor vlag/range/driehoek): de 20 candles vóór het signaal hebben een
    bandbreedte ≤ 3×ATR (consolidatie) en de candle sluit boven de hoogste high van die 20 → stop = laagste low
    van die 20 − 0,1×ATR.
 V4 Pullback van steun + twee bullish imbalance-candles: in de laatste 5 candles raakte de koers de steun
    (low ≤ steun + 0,5×ATR); daarna twee opeenvolgende candles die elk een bullish imbalance vormen
    (low[i] > high[i−2]) en bullish sluiten → stop = steun − 0,2×ATR.
Ook gerapporteerd: zijn eigen "1R-test" (raakt de koers +1R vóór −1R?) om zijn winkansen (69-85%) te vergelijken.

Criteria (vooraf): Bonferroni 8 toetsen → ontwikkeling t ≥ 2,73 én gem > 0; validatie + test gem > 0 en PF ≥ 1,10;
test positief bij 2× kosten. Basislijn: kopen-en-houden over dezelfde periode wordt vermeld (alleen long → bull-bias).
Gebruik: python -m research.edge_scan4 <XAUUSD_M1.csv> <XAUUSD_H4.csv>
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
COST_F = 0.32 / 3650.0
SWAP_F = -0.766 / 3650.0
T_CRIT = 2.73


def bars_from_m1(path) -> pd.DataFrame:
    m = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    return m[["open", "high", "low", "close"]].resample("1h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def bars_h4(path) -> pd.DataFrame:
    h = pd.read_csv(path, parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    h = h[~h.index.duplicated(keep="last")][["open", "high", "low", "close"]]
    return h[h.index >= "2016-06-01"]


def add_ind(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    pc = d.close.shift(1)
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    d["sma9"] = d.close.rolling(9).mean()
    d["ema30"] = d.close.ewm(span=30, adjust=False).mean()
    d["sup20"] = d.low.rolling(20).min().shift(1)
    d["hi20"] = d.high.rolling(20).max().shift(1)
    return d


def swings(d: pd.DataFrame, k=3):
    """Bevestigde swingpunten: bekend pas k candles later (geen vooruitkijken)."""
    hs, ls = [], []
    H, L = d.high.values, d.low.values
    for i in range(k, len(d) - k):
        if H[i] == max(H[i - k:i + k + 1]):
            hs.append((i + k, i, H[i]))      # (bekend vanaf index, positie, prijs)
        if L[i] == min(L[i - k:i + k + 1]):
            ls.append((i + k, i, L[i]))
    return hs, ls


def signals(d: pd.DataFrame, name: str) -> list[tuple[int, float]]:
    """Lijst (index signaalcandle, stop)."""
    out = []
    A, C, H, L = d.atr.values, d.close.values, d.high.values, d.low.values
    if name == "V1":
        s, e = d.sma9.values, d.ema30.values
        for i in range(31, len(d)):
            if s[i - 1] <= e[i - 1] and s[i] > e[i] and C[i] > max(s[i], e[i]) and not np.isnan(d.sup20.iat[i]):
                out.append((i, d.sup20.iat[i] - 0.1 * A[i]))
    elif name == "V2":
        hs, ls = swings(d)
        hi_k = lo_k = 0
        for i in range(10, len(d)):
            kh = [x for x in hs if x[0] <= i]
            kl = [x for x in ls if x[0] <= i]
            if len(kh) < 2 or len(kl) < 2:
                continue
            (_, _, h1), (_, _, h2) = kh[-2], kh[-1]
            (_, _, l1), (_, _, l2) = kl[-2], kl[-1]
            if h2 > h1 and l2 > l1 and C[i] > h2 and C[i - 1] <= h2:
                out.append((i, l2 - 0.1 * A[i]))
    elif name == "V3":
        for i in range(21, len(d)):
            lo20 = L[i - 20:i].min()
            if (H[i - 20:i].max() - lo20) <= 3 * A[i] and C[i] > d.hi20.iat[i] and C[i - 1] <= d.hi20.iat[i - 1]:
                out.append((i, lo20 - 0.1 * A[i]))
    elif name == "V4":
        for i in range(25, len(d)):
            sup = d.sup20.iat[i - 1]
            if np.isnan(sup):
                continue
            touched = (L[i - 6:i - 1] <= sup + 0.5 * A[i]).any()
            imb = all(L[j] > H[j - 2] and C[j] > d.open.iat[j] for j in (i - 1, i))
            if touched and imb:
                out.append((i, sup - 0.2 * A[i]))
    return out


def run(d: pd.DataFrame, name: str, max_bars: int):
    d = add_ind(d)
    O, H, L, C, A = d.open.values, d.high.values, d.low.values, d.close.values, d.atr.values
    idx = d.index
    trades, busy_until = [], -1
    for i, sl in signals(d, name):
        if i <= busy_until or i + 1 >= len(d) or np.isnan(A[i]):
            continue
        e = O[i + 1]
        risk = e - sl
        if risk < 0.25 * A[i] or risk > 4 * A[i]:
            continue
        tp, r1 = e + 2 * risk, e + risk
        hit1 = None
        exit_px, j = None, i + 1
        for j in range(i + 1, min(i + 1 + max_bars, len(d))):
            if hit1 is None:
                if L[j] <= e - risk:
                    hit1 = False
                elif H[j] >= r1:
                    hit1 = True
            if L[j] <= sl:
                exit_px = sl
                break
            if H[j] >= tp:
                exit_px = tp
                break
        if exit_px is None:
            exit_px = C[j]
        nights = 0
        day = idx[i + 1]
        while day.normalize() < idx[j].normalize():
            day += pd.Timedelta(days=1)
            nights += 3 if day.weekday() == 3 else (0 if day.weekday() >= 5 else 1)  # rollover wo→do 3×
        pnl = exit_px - e - COST_F * e + SWAP_F * e * nights
        trades.append((idx[i], pnl / risk, hit1))
        busy_until = j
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


def evaluate(trades, cost_per_trade_R=None) -> dict:
    r = np.array([t[1] for t in trades])
    n = len(r)
    i1, i2 = int(n * .6), int(n * .8)
    hits = [t[2] for t in trades if t[2] is not None]
    out = {"periode": [str(trades[0][0].date()), str(trades[-1][0].date())] if n else None,
           "ontwikkeling": st(r[:i1]), "validatie": st(r[i1:i2]), "test": st(r[i2:]), "alle": st(r),
           "1R_test_winkans_pct": round(100 * sum(hits) / len(hits), 1) if hits else None}
    o, v, t = out["ontwikkeling"], out["validatie"], out["test"]
    out["geslaagd"] = bool(n > 50 and o.get("gem_R", -1) > 0 and o.get("t", 0) >= T_CRIT and v.get("gem_R", -1) > 0
                           and t.get("gem_R", -1) > 0 and (v.get("PF") or 0) >= 1.10 and (t.get("PF") or 0) >= 1.10)
    return out


def main():
    h1, h4 = bars_from_m1(sys.argv[1]), bars_h4(sys.argv[2])
    res = {"basislijn_kopen_houden": {"H1_pct": round(float((h1.close.iat[-1] / h1.open.iat[0] - 1) * 100), 1),
                                      "H4_pct": round(float((h4.close.iat[-1] / h4.open.iat[0] - 1) * 100), 1)}}
    for tf, d, mb in (("H1", h1, 48), ("H4", h4, 30)):
        for v in ("V1", "V2", "V3", "V4"):
            tr = run(d, v, mb)
            res[f"{v}_{tf}"] = evaluate(tr) if len(tr) > 1 else {"n": len(tr)}
            x = res[f"{v}_{tf}"]
            print(f"{v}_{tf}", {k: x.get(k) for k in ("ontwikkeling", "validatie", "test", "1R_test_winkans_pct", "geslaagd")})
    Path("reports").mkdir(exist_ok=True)
    Path("reports/edge_scan4.json").write_text(json.dumps(res, indent=1, default=str))
    print(res["basislijn_kopen_houden"])


if __name__ == "__main__":
    main()
