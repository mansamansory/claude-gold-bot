"""Methode eigenaar 06-12-2026 'dubbele sweep' — VOORAF vastgelegd 06-12-2026, vóór de eerste run.

Beschrijving eigenaar: markeer het recente hoogste hoog en laagste laag op H1; ga naar M15 (of M5) en kijk of de prijs
onder het H1-laag prikt. Prikt hij er een tweede keer onder, maar NIET onder het laagste punt van de eerste prik
(hoger laag), met lange onderwiek, dan zijn de verkopers te zwak → koop. Short = spiegelbeeld.
Vertaling (vast, niet tunen; servertijd irrelevant, alles 24 u):
  H1-grenzen: hoogste hoog / laagste laag van de laatste 24 AFGESLOTEN H1-candles (op het moment van candle A).
  Candle A (eerste prik, LONG): laag < H1-laag, slot > H1-laag, onderwiek ≥ 50% van de candle-range.
  Candle B (tweede prik): binnen de 8 candles na A; laag < H1-laag maar laag > laag(A) (hoger laag), slot > H1-laag,
           onderwiek ≥ 50% van de range.
  Instap: open van de candle na B. SL = laag(A) − 0,20. TP = instap + 2,5 × (instap − SL). Uit na 12 uur als
          SL/TP niet geraakt. SHORT spiegelbeeld met H1-hoog. Eén positie tegelijk.
  Varianten: V1 = M15 (zoals boven); V2 = M5 (venster 8 candles); V3 = M15 zónder tweede prik (instap na A) — om te
             meten wat de 'dubbele bevestiging' toevoegt.
Kosten: 0,32/3650 × prijs per trade (spread+slippage), swap per nacht (00:00 server) long −0,766/3650, short +0,251/3650
× prijs. Stop/doel op M1-bid; raakt één M1-candle beide → stop eerst. R = (winst − kosten + swap) / (instap − SL).
Trades met risico < 0,05% van de prijs overgeslagen.
Splitsing: ontwikkeling 2003-14, validatie 2015-19, test 2020-24 (Forex Tester); Pepperstone dec-24 t/m nov-26 ter info.
Criterium (Bonferroni 3 → t ≥ 2,39): ontwikkeling gem R > 0 en t ≥ 2,39; validatie gem R > 0; test gem R > 0 en
PF ≥ 1,10; zilver bruto (opgeschoond) gem R > 0. Haalt een variant dit → KANDIDAAT (eerst observatie).
Gebruik: python -m research.owner_double_sweep <ft_XAUUSD_M1.csv> <ft_XAGUSD_M1.csv> <pepperstone_XAUUSD_M1.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from research.edge_scan8 import clean
from research.owner_s1dip import load, summ

COST_F, SWL, SWS = 0.32 / 3650, -0.766 / 3650, 0.251 / 3650


def bars(m, rule):
    return m.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def run(m, tf="15min", double=True, costs=True):
    b = bars(m, tf)
    h1 = bars(m, "1h")
    hh = h1.high.rolling(24).max()
    ll = h1.low.rolling(24).min()
    h1_end = h1.index + pd.Timedelta("1h")
    idx = b.index
    o, h, l, c = b.open.to_numpy(), b.high.to_numpy(), b.low.to_numpy(), b.close.to_numpy()
    # H1-grenzen geldig op elk candle-begin: laatste H1 die al afgesloten was
    pos = np.searchsorted(h1_end.values, idx.values, side="right") - 1
    HH = np.where(pos >= 0, hh.to_numpy()[np.clip(pos, 0, None)], np.nan)
    LL = np.where(pos >= 0, ll.to_numpy()[np.clip(pos, 0, None)], np.nan)
    rng = np.maximum(h - l, 1e-9)
    lw = (np.minimum(o, c) - l) / rng
    uw = (h - np.maximum(o, c)) / rng
    m_idx, m_h, m_l, m_c = m.index.values, m.high.to_numpy(), m.low.to_numpy(), m.close.to_numpy()
    out, i, n = [], 0, len(b)
    free_at = idx[0]
    while i < n - 2:
        if idx[i] < free_at or not np.isfinite(LL[i]):
            i += 1
            continue
        side = 0
        if l[i] < LL[i] and c[i] > LL[i] and lw[i] >= 0.5:
            side = 1
        elif h[i] > HH[i] and c[i] < HH[i] and uw[i] >= 0.5:
            side = -1
        if not side:
            i += 1
            continue
        lvl, ext = (LL[i], l[i]) if side == 1 else (HH[i], h[i])
        j = None
        if double:
            for k in range(i + 1, min(i + 9, n - 1)):
                if side == 1 and l[k] < lvl and l[k] > ext and c[k] > lvl and lw[k] >= 0.5:
                    j = k
                    break
                if side == -1 and h[k] > lvl and h[k] < ext and c[k] < lvl and uw[k] >= 0.5:
                    j = k
                    break
                if (side == 1 and l[k] <= ext) or (side == -1 and h[k] >= ext):
                    break                                  # eerste prik doorbroken → patroon vervalt
            if j is None:
                i += 1
                continue
        else:
            j = i
        e_i = j + 1
        entry = o[e_i]
        sl = ext - 0.20 if side == 1 else ext + 0.20
        risk = (entry - sl) * side
        if risk < entry * 0.0005:
            i = e_i
            continue
        tp = entry + side * 2.5 * risk
        t0 = idx[e_i]
        t_end = t0 + pd.Timedelta("12h")
        a = np.searchsorted(m_idx, t0.to_datetime64())
        z = np.searchsorted(m_idx, t_end.to_datetime64())
        res, t_exit = None, None
        for q in range(a, min(z, len(m_idx))):
            if (side == 1 and m_l[q] <= sl) or (side == -1 and m_h[q] >= sl):
                res, t_exit = (sl - entry) * side, m_idx[q]
                break
            if (side == 1 and m_h[q] >= tp) or (side == -1 and m_l[q] <= tp):
                res, t_exit = (tp - entry) * side, m_idx[q]
                break
        if res is None:
            q = min(z, len(m_idx)) - 1
            if q < a:
                i = e_i
                continue
            res, t_exit = (m_c[q] - entry) * side, m_idx[q]
        if costs:
            nts = int((pd.Timestamp(t_exit).normalize() - t0.normalize()).days)
            res += -COST_F * entry + nts * (SWL if side == 1 else SWS) * entry
        out.append((t0, res / risk))
        free_at = pd.Timestamp(t_exit)
        i = e_i
    return pd.Series([r for _, r in out], index=pd.DatetimeIndex([t for t, _ in out]))


def main(a):
    g = load(a[0], end="2024-12-01")
    sv = clean(load(a[1], end="2024-12-01"))
    pp = load(a[2])
    res = {}
    for name, tf, dbl in (("V1_M15_dubbel", "15min", True), ("V2_M5_dubbel", "5min", True), ("V3_M15_enkel", "15min", False)):
        s = run(g, tf, dbl)
        sp = {k: summ(v) for k, v in {"ontwikkeling": s[s.index.year <= 2014],
                                       "validatie": s[(s.index.year >= 2015) & (s.index.year <= 2019)],
                                       "test": s[s.index.year >= 2020]}.items()}
        z = summ(run(sv, tf, dbl, costs=False))
        p = summ(run(pp, tf, dbl))
        o, v, t = sp["ontwikkeling"], sp["validatie"], sp["test"]
        ok = bool(o.get("gem_R", -1) > 0 and o.get("t", 0) >= 2.39 and v.get("gem_R", -1) > 0
                  and t.get("gem_R", -1) > 0 and (t.get("PF") or 0) >= 1.10 and z.get("gem_R", -1) > 0)
        res[name] = {**sp, "zilver_bruto": z, "pepperstone_info": p, "geslaagd": ok}
        print(name, json.dumps(res[name]), flush=True)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/owner_double_sweep.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
