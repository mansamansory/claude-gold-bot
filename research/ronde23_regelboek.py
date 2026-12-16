"""Ronde 23 — het AI-regelboek als vaste tactiek, zonder AI (vooraf vastgelegd: research/prereg_ronde23_regelboek.md).

Gebruik: python -m research.ronde23_regelboek <goud_M1.csv> <zilver_M1.csv> [--van JJJJ --tot JJJJ]
"""
from __future__ import annotations

import bisect
import json
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from core.models import Candle
from research import teller
from research.edge_scan6 import summ
from research.edge_scan8 import clean
from research.owner_s1dip import load
from research.ronde16 import verdict
from research.ronde19 import COST_F, SWAP, bars, nights_vec
from strategy.ai_trader import _levels, _movement, opportunities
from strategy.marktstructuur import summary

STOP, TP_X = 0.005, 2.0
HYP = {"H23A": (1, 1), "H23B": (2, 2)}          # (min kansen in de richting, min marge t.o.v. de andere kant)


def candles(b: pd.DataFrame) -> list:
    idx = b.index if b.index.tz is not None else b.index.tz_localize("UTC")
    return [Candle(t.to_pydatetime(), o, h, l, c, 0)
            for t, o, h, l, c in zip(idx, b["open"], b["high"], b["low"], b["close"])]


def signals(m: pd.DataFrame) -> list[tuple]:
    """Per M15-open: (tijd, open, high, low, aantal koopkansen, aantal verkoopkansen). Alleen gesloten informatie."""
    m15, h1 = candles(bars(m, "15min")), candles(bars(m, "1h"))
    h1_open = [c.open_utc for c in h1]
    out = []
    for i in range(130, len(m15)):
        c = m15[i]
        now = c.open_utc
        j = bisect.bisect_right(h1_open, now - timedelta(hours=1))     # H1 gesloten als open + 1 u <= nu
        if j < 130:
            out.append((now, c.open, c.high, c.low, 0, 0))
            continue
        hh = h1[j - 120:j]
        st = summary(None, m15[i - 120:i], hh)
        tick = SimpleNamespace(bid=c.open - 0.1, ask=c.open + 0.1)
        k = opportunities(st, _levels(hh, tick), _movement(hh, tick))
        out.append((now, c.open, c.high, c.low, len(k["koop"]), len(k["verkoop"])))
    return out


def simulate(sig: list[tuple], min_k: int, margin: int, costs=True) -> pd.Series:
    open_pos, res = [], {}
    last_entry = last_stop = None
    streak = {1: 0, -1: 0}
    closed_until = {1: None, -1: None}
    day_r: dict = {}

    def close(p, t, x, why):
        nonlocal last_stop
        side, e = p["side"], p["e"]
        r = side * (x / e - 1)
        if costs:
            r -= COST_F
            n = int(nights_vec(pd.DatetimeIndex([p["t"]]), pd.DatetimeIndex([t]))[0])
            r += n * SWAP[side]
        rr = r / STOP
        res[p["t"]] = rr
        day_r[t.date()] = day_r.get(t.date(), 0.0) + rr
        if why == "stop":
            last_stop = t
            streak[side] += 1
            if streak[side] >= 3:
                closed_until[side] = t + timedelta(hours=4)
                streak[side] = 0
        else:
            streak[side] = 0

    for t, o, h, l, kb, ks in sig:
        # instapbesluit op de open van deze candle
        side = 1 if kb > ks else -1 if ks > kb else 0
        n_dir, n_oth = (kb, ks) if side == 1 else (ks, kb)
        ok = side != 0 and n_dir >= min_k and n_dir - n_oth >= margin
        if ok and closed_until[side] and t < closed_until[side]:
            ok = False
        if ok and last_stop and t - last_stop < timedelta(minutes=60):
            ok = False
        if ok and last_entry and t - last_entry < timedelta(minutes=30):
            ok = False
        if ok and day_r.get(t.date(), 0.0) <= -3.0:
            ok = False
        if ok and (any(p["side"] != side for p in open_pos) or sum(p["side"] == side for p in open_pos) >= 3
                   or len(open_pos) >= 10):
            ok = False
        if ok:
            d = o * STOP
            open_pos.append({"t": t, "side": side, "e": o, "sl": o - side * d, "tp": o + side * d * TP_X})
            last_entry = t
        # uitstap binnen deze candle (eerst de stop)
        for p in list(open_pos):
            s = p["side"]
            gap_stop = (o <= p["sl"]) if s > 0 else (o >= p["sl"])
            hit_stop = (l <= p["sl"]) if s > 0 else (h >= p["sl"])
            hit_tp = (h >= p["tp"]) if s > 0 else (l <= p["tp"])
            if gap_stop and p["t"] != t:
                close(p, t, o, "stop")
            elif hit_stop:
                close(p, t, p["sl"], "stop")
            elif hit_tp:
                close(p, t, p["tp"], "doel")
            else:
                continue
            open_pos.remove(p)
    return pd.Series(res, dtype=float).sort_index()


def splits(r):
    y = r.index.year
    return {"ontwikkeling": summ(r[y <= 2014]), "validatie": summ(r[(y >= 2015) & (y <= 2019)]),
            "test": summ(r[y >= 2020])}


def main(gold, silver):
    req = teller.register("ronde23_regelboek", 2, "2026-12-16")
    sg = signals(load(gold, end="2024-12-01"))
    print("goud-signalen klaar", len(sg), flush=True)
    ss = signals(clean(load(silver, end="2024-12-01")))
    print("zilver-signalen klaar", len(ss), flush=True)
    res = {"vereiste_t": round(req, 2), "hypothesen": {}}
    for name, (k, mg) in HYP.items():
        r = simulate(sg, k, mg)
        sp = splits(r)
        a, b = verdict(sp, req)
        zs = summ(simulate(ss, k, mg, costs=False))
        res["hypothesen"][name] = {**sp, "zilver_bruto": zs, "route_A": a, "route_B": b,
                                   "geslaagd": bool((a or b) and zs.get("gem_pct", -1) > 0)}
        print(name, {kk: (v.get("n"), v.get("t"), v.get("gem_pct")) for kk, v in sp.items()}, "zilver", zs.get("gem_pct"),
              flush=True)
    res["geslaagd"] = [k for k, v in res["hypothesen"].items() if v["geslaagd"]]
    out = Path(__file__).with_name("data") / "ronde23_uitslag.json"
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("vereiste t", round(req, 2), "geslaagd:", res["geslaagd"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
