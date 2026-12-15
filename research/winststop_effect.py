"""Effect van de meebewegende winststop (regel eigenaar 15-12-2026) — INFORMATIEF, geen hypothese voor de teller.

Regel: vanaf €60 netto → stop op +€50 netto, daarna 70% van de hoogste netto winst; nooit terug; TP blijft.
Omgerekend naar R bij 2% risico op €10.000 (EURUSD 1,08): activeren 0,324R, vastzetten 0,27R.

1) G1 (vr 14:00 NY long → zo 18:30 NY) en W3 (zo 18:31 NY short → ma 16:50 NY) precies zoals ze LIVE draaien
   (stop 0,6%, doel 2× de stop), M1 2003-2026, met en zonder de regel. Een stop die door een gat (weekend) heen
   valt, wordt gevuld op de openingskoers (realistisch, ongunstig).
2) Willekeurige instappen (zoals winrate_varianten.py) met en zonder de regel.
Kosten 0,32/3650 × prijs; G1: 1 nacht swap long (−0,766/3650 × prijs).
Gebruik: python research/winststop_effect.py
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
COST_F = 0.32 / 3650
SWAP_LONG = 0.766 / 3650
ACT_R, LOCK_R, KEEP = 60 * 1.08 / 200, 50 * 1.08 / 200, 0.70
SPLITS = [("2003-14", 2003, 2014), ("2015-19", 2015, 2019), ("2020-24", 2020, 2024), ("2025-26", 2025, 2026)]


def run(o, h, l, c, side, e, risk, tp_r=2.0, lock=True):
    """R-uitkomst van één trade over de M1-reeks (arrays vanaf de instap-minuut)."""
    sgn = 1 if side > 0 else -1
    stop_r, best = -1.0, 0.0
    for j in range(len(o)):
        op = (o[j] - e) * sgn / risk
        hi = ((h[j] - e) if sgn > 0 else (e - l[j])) / risk
        lo = ((l[j] - e) if sgn > 0 else (e - h[j])) / risk
        if op <= stop_r:                     # gat door de stop heen: vullen op de opening
            return op
        if lo <= stop_r:
            return stop_r
        if hi >= tp_r:
            return tp_r
        if lock:
            # stop wordt aangepast op basis van de GESLOTEN minuut (zoals de bot): gebruik het slot
            cl = (c[j] - e) * sgn / risk
            best = max(best, cl)
            if best >= ACT_R:
                stop_r = max(stop_r, LOCK_R, KEEP * best)
    return (c[-1] - e) * sgn / risk if len(c) else 0.0


def summarize(name, rows):
    df = pd.DataFrame(rows, columns=["year", "plain", "lock"])
    print(f"\n{name}  (n {len(df)})")
    for lab, a, b in SPLITS + [("alles", 2003, 2026)]:
        x = df[(df.year >= a) & (df.year <= b)]
        if len(x) < 5:
            continue
        for col in ("plain", "lock"):
            v = x[col].values
            t = v.mean() / (v.std(ddof=1) / np.sqrt(len(v))) if v.std(ddof=1) > 0 else 0
            print(f"  {lab:8s} {'zonder' if col == 'plain' else 'mét   '} regel: gem {v.mean():+.3f} R  t {t:+.2f}  "
                  f"winst {100 * (v > 0).mean():4.1f}%  n {len(v)}")
    d = df["lock"] - df["plain"]
    print(f"  verschil (mét − zonder) alles: {d.mean():+.3f} R/trade, t {d.mean() / (d.std(ddof=1) / np.sqrt(len(d))):+.2f}")
    return df


def main() -> int:
    raw = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    raw["open_utc"] = pd.to_datetime(raw["open_utc"], utc=True)
    raw = raw.set_index("open_utc").sort_index()
    ny = raw.index.tz_convert("America/New_York")
    O, H, L, C = (raw[k].values for k in ("open", "high", "low", "close"))
    idx = pd.Series(np.arange(len(raw)), index=ny)
    wd, hr, mi = ny.weekday, ny.hour, ny.minute

    def first_at(mask_start):
        return np.flatnonzero(mask_start)

    g1_rows, w3_rows = [], []
    # G1: eerste minuut vr 14:00-14:14 NY per week; uitstap eerste minuut ≥ zo 18:30 NY
    fri = np.flatnonzero((wd == 4) & (hr == 14) & (mi < 15))
    sun_exit = np.flatnonzero((wd == 6) & ((hr > 18) | ((hr == 18) & (mi >= 30))))
    w3_in = np.flatnonzero((wd == 6) & (hr == 18) & (mi >= 31) & (mi <= 45))
    mon_exit = np.flatnonzero((wd == 0) & ((hr > 16) | ((hr == 16) & (mi >= 50))))
    last_week = None
    for i in fri:
        wk = (ny[i] - pd.Timedelta(days=ny[i].weekday())).date()
        if wk == last_week:
            continue
        last_week = wk
        k = np.searchsorted(sun_exit, i)
        if k >= len(sun_exit) or (ny[sun_exit[k]] - ny[i]) > pd.Timedelta(days=3):
            continue
        j = sun_exit[k]
        e = O[i]
        risk = 0.006 * e
        cost = (COST_F * e + SWAP_LONG * e) / risk
        a = run(O[i:j + 1], H[i:j + 1], L[i:j + 1], C[i:j + 1], 1, e, risk, lock=False) - cost
        b = run(O[i:j + 1], H[i:j + 1], L[i:j + 1], C[i:j + 1], 1, e, risk, lock=True) - cost
        g1_rows.append((ny[i].year, a, b))
    last_day = None
    for i in w3_in:
        d = ny[i].date()
        if d == last_day:
            continue
        last_day = d
        k = np.searchsorted(mon_exit, i)
        if k >= len(mon_exit) or (ny[mon_exit[k]] - ny[i]) > pd.Timedelta(days=2):
            continue
        j = mon_exit[k]
        e = O[i]
        risk = 0.006 * e
        cost = COST_F * e / risk
        a = run(O[i:j + 1], H[i:j + 1], L[i:j + 1], C[i:j + 1], -1, e, risk, lock=False) - cost
        b = run(O[i:j + 1], H[i:j + 1], L[i:j + 1], C[i:j + 1], -1, e, risk, lock=True) - cost
        w3_rows.append((ny[i].year, a, b))
    summarize("G1 weekend-long (zoals live: stop 0,6%, doel 2×)", g1_rows)
    summarize("W3 maandag-short (zoals live: stop 0,6%, doel 2×)", w3_rows)

    # willekeurige instappen 2024-2025
    rnd = random.Random(41)
    sel = np.flatnonzero((ny.year >= 2024) & (hr >= 2) & (hr <= 14))
    rows = []
    for _ in range(3000):
        i = int(rnd.choice(sel))
        side = rnd.choice([1, -1])
        e = O[i]
        risk = rnd.choice([0.003, 0.005, 0.007]) * e
        j = min(i + 1440, len(O) - 1)
        cost = COST_F * e / risk
        rows.append((ny[i].year, run(O[i:j], H[i:j], L[i:j], C[i:j], side, e, risk, lock=False) - cost,
                     run(O[i:j], H[i:j], L[i:j], C[i:j], side, e, risk, lock=True) - cost))
    summarize("Willekeurige instappen 2024-2025 (stop 0,3-0,7%, doel 2×)", rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
