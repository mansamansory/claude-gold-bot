"""Ronde 13 — H13A (BOS mee met H1-trend) en H13B (uitputting + CHoCH), zie prereg_ronde13_structuur.md.

Snel en zonder vooruitkijken: swings worden één keer berekend en zijn pas 'bekend' k candles na hun top/bodem.
Een steekproefcontrole vergelijkt de BOS/CHoCH-uitkomst met strategy/marktstructuur.py (zelfde definities).
Gebruik: python research/ronde13_structuur.py [pad-naar-M1-csv]
"""
from __future__ import annotations

import json
import random
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.models import Candle  # noqa: E402
from research.teller import load, required_t  # noqa: E402
from strategy import marktstructuur as MS  # noqa: E402

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
K = 2
COST_F = 0.32 / 3650
SWAP = {1: -0.766 / 3650, -1: 0.251 / 3650}
SPLITS = [("ontwikkeling", "2003", "2014"), ("validatie", "2015", "2019"), ("test", "2020", "2024"),
          ("info 2025-26", "2025", "2026")]


def resample(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    return m1.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def confirmed_swings(h: np.ndarray, l: np.ndarray, k: int = K):
    """Per index i: is i een swing high/low (bevestigd op index i+k)."""
    n = len(h)
    sh = np.zeros(n, bool)
    sl = np.zeros(n, bool)
    for i in range(k, n - k):
        if (h[i] > h[i - k:i]).all() and (h[i] >= h[i + 1:i + k + 1]).all():
            sh[i] = True
        if (l[i] < l[i - k:i]).all() and (l[i] <= l[i + 1:i + k + 1]).all():
            sl[i] = True
    return sh, sl


def structure_series(df: pd.DataFrame):
    """Voor elke candle t (als hij net gesloten is): trend, laatste top/bodem, breuk — alleen swings ≤ t-k."""
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    sh, sl = confirmed_swings(h, l)
    n = len(df)
    trend = np.full(n, "GEEN", dtype=object)
    breuk = np.full(n, None, dtype=object)
    top = np.full(n, np.nan)
    bod = np.full(n, np.nan)
    highs, lows = [], []
    for t in range(n):
        j = t - K                                   # swing op index j wordt bekend als candle t sluit
        if j >= K:
            if sh[j]:
                highs.append(h[j])
            if sl[j]:
                lows.append(l[j])
        if len(highs) >= 2 and len(lows) >= 2:
            hh, hl = highs[-1] > highs[-2], lows[-1] > lows[-2]
            trend[t] = "OP" if hh and hl else "NEER" if (not hh and not hl) else "GEEN"
        if highs and lows and t >= 1:
            top[t], bod[t] = highs[-1], lows[-1]
            if c[t] > highs[-1] and c[t - 1] <= highs[-1]:
                breuk[t] = "BOS_OP" if trend[t] == "OP" else "CHOCH_OP"
            elif c[t] < lows[-1] and c[t - 1] >= lows[-1]:
                breuk[t] = "BOS_NEER" if trend[t] == "NEER" else "CHOCH_NEER"
    return trend, breuk, top, bod


def to_candles(df: pd.DataFrame, a: int, b: int):
    sub = df.iloc[a:b]
    return [Candle(t.to_pydatetime(), o, hh, ll, cc, 0)
            for t, o, hh, ll, cc in zip(sub.index, sub["open"], sub["high"], sub["low"], sub["close"])]


def nights(t0: pd.Timestamp, t1: pd.Timestamp) -> int:
    """Rollovers om 17:00 NY op ma–vr tussen t0 en t1; woensdag telt 3×."""
    a, b = t0.tz_convert("America/New_York"), t1.tz_convert("America/New_York")
    d, n = a.normalize() + pd.Timedelta(hours=17), 0
    if d <= a:
        d += pd.Timedelta(days=1)
    while d <= b:
        if d.weekday() <= 4:
            n += 3 if d.weekday() == 2 else 1
        d += pd.Timedelta(days=1)
    return n


def allowed(ts: pd.Timestamp) -> bool:
    ny = ts.tz_convert("America/New_York")
    if ny.weekday() >= 5 or (ny.weekday() == 4 and ny.hour >= 12) or 16 <= ny.hour < 18:
        return False
    return not (ny.weekday() == 6)


def simulate(m15: pd.DataFrame, entries: list[tuple[int, int, float]]) -> list[tuple[pd.Timestamp, float]]:
    """entries: (index instapcandle, richting ±1, stopprijs). Instap = open van die candle. Eén trade tegelijk."""
    o, h, l, c, idx = m15["open"].values, m15["high"].values, m15["low"].values, m15["close"].values, m15.index
    out, busy_until = [], -1
    for i, side, stop in entries:
        if i <= busy_until or i >= len(m15):
            continue
        e = o[i]
        risk = (e - stop) * side
        if not (0.0025 * e <= risk <= 0.008 * e):
            continue
        tp = e + side * 2 * risk
        end_t = idx[i] + pd.Timedelta(hours=24)
        res, j = None, i
        while j < len(m15) and idx[j] < end_t:
            hit_sl = (l[j] <= stop) if side == 1 else (h[j] >= stop)
            hit_tp = (h[j] >= tp) if side == 1 else (l[j] <= tp)
            if hit_sl:
                res = -1.0
                break
            if hit_tp:
                res = 2.0
                break
            j += 1
        if res is None:
            j = min(j, len(m15) - 1)
            res = (c[j] - e) * side / risk
        cost = (COST_F * e + nights(idx[i], idx[j]) * -SWAP[side] * e) / risk
        out.append((idx[i], res - cost))
        busy_until = j
    return out


def report(name: str, trades, req: float) -> dict:
    s = pd.Series([r for _, r in trades], index=pd.DatetimeIndex([t for t, _ in trades]))
    rows, ok = {}, True
    for label, a, b in SPLITS:
        x = s[(s.index.year >= int(a)) & (s.index.year <= int(b))]
        n = len(x)
        m = float(x.mean()) if n else float("nan")
        t = float(m / (x.std(ddof=1) / np.sqrt(n))) if n > 2 and x.std(ddof=1) > 0 else 0.0
        rows[label] = {"n": n, "gem_R": round(m, 3), "t": round(t, 2), "winst_pct": round(100 * float((x > 0).mean()), 1) if n else None}
    d, v, te = rows["ontwikkeling"], rows["validatie"], rows["test"]
    ok = d["gem_R"] > 0 and d["t"] >= req and v["gem_R"] > 0 and te["gem_R"] > 0
    print(f"\n{name}: {'GESLAAGD' if ok else 'AFGEVALLEN'} (vereiste t {req:.2f})")
    for k, r in rows.items():
        print(f"  {k:14s} n {r['n']:5d}  gem {r['gem_R']:+.3f} R  t {r['t']:+.2f}  winst {r['winst_pct']}%")
    return {"rijen": rows, "geslaagd": ok}


def main() -> int:
    m1 = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    m1["open_utc"] = pd.to_datetime(m1["open_utc"], utc=True)
    m1 = m1.set_index("open_utc").sort_index()
    m15, h1 = resample(m1, "15min"), resample(m1, "1h")
    tr15, br15, top15, bod15 = structure_series(m15)
    tr1, _, _, _ = structure_series(h1)
    # H1-trend die bekend is bij het SLOT van elke M15-candle: laatste H1-candle met slot ≤ slot M15
    h1_close = h1.index + pd.Timedelta(hours=1)
    m15_close = m15.index + pd.Timedelta(minutes=15)
    pos = np.searchsorted(h1_close.values, m15_close.values, side="right") - 1
    h1_trend = np.where(pos >= 0, tr1[np.clip(pos, 0, None)], "GEEN")

    # steekproef: zelfde breuk als de module (bug-controle research ↔ bot)
    rnd, mism, checked = random.Random(13), 0, 0
    for t in rnd.sample(range(200, len(m15)), 400):
        seg = to_candles(m15, t - 119, t + 1)
        mod = MS.structure(seg)["breuk"]
        if mod != br15[t]:
            mism += 1
        checked += 1
    print(f"Controle research vs module: {checked - mism}/{checked} gelijk")

    lo, hi = m15["low"].values, m15["high"].values
    ea, eb = [], []
    for t in range(150, len(m15) - 1):
        b = br15[t]
        if not b or not allowed(m15.index[t + 1]):
            continue
        if b == "BOS_OP" and h1_trend[t] == "OP":
            ea.append((t + 1, 1, bod15[t] - 0.0))
        elif b == "BOS_NEER" and h1_trend[t] == "NEER":
            ea.append((t + 1, -1, top15[t] + 0.0))
        if b.startswith("CHOCH"):
            cs = MS.candle_strength(to_candles(m15, t - 6, t))      # verzwakking op de candle VÓÓR de breuk
            if cs["verzwakking"]:
                if b == "CHOCH_NEER" and cs["richting"] == "OP":
                    eb.append((t + 1, -1, float(hi[t - 11:t + 1].max())))
                elif b == "CHOCH_OP" and cs["richting"] == "NEER":
                    eb.append((t + 1, 1, float(lo[t - 11:t + 1].min())))
    req = required_t(load()["totaal"])
    res = {"controle_module": f"{checked - mism}/{checked}",
           "H13A_BOS_mee_H1": report("H13A BOS mee met H1-trend", simulate(m15, ea), req),
           "H13B_uitputting_CHoCH": report("H13B uitputting + CHoCH", simulate(m15, eb), req)}
    (ROOT / "research" / "data" / "ronde13_resultaat.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
