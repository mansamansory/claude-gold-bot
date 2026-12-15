"""Effect van meerdere AI-posities (besluit eigenaar 15-12-2026) — INFORMATIEF, geen hypothese voor de teller.

Vraag: wat doen max 5 AI-posities (samen max 6% risico) en bijstappen om verlies terug te winnen met rendement,
grootste daling (drawdown) en slechtste dag — vergeleken met 1 positie van 2%?

Instappen: elk kwartier in drukke uren (NY 02-14) met kans 25% een voorstel (zoals de AI ongeveer doet),
stop 0,3/0,5/0,7%, doel 2× de stop, met de winststop (≥ €60 → +€50, daarna 70% van de piek; in R bij 2% risico).
Richting: (a) willekeurig, of (b) 'koppig' — 85% dezelfde richting als het vorige voorstel (zoals de lokale AI
op 15-12 urenlang SELL bleef zeggen). Geen echte voorsprong in de instap → dit meet alleen het effect van
stapelen en terugwinnen op het RISICO. Kosten 0,32/3650 × prijs per trade. M1 XAUUSD 2024-2025.
Varianten: 1) max 1 × 2%  2) max 5, samen 6%  3) max 5, alleen bijstappen als de open AI-posities in verlies staan
(terugwinnen)  4) max 5, alleen bijstappen als ze in winst staan (piramide).
Gebruik: python research/ai_meerdere_posities_effect.py
"""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
COST_F = 0.32 / 3650
ACT_R, LOCK_R, KEEP = 60 * 1.08 / 200, 50 * 1.08 / 200, 0.70


def outcome(O, H, L, C, i, side, risk_frac):
    """(R na kosten, exit-index) van één positie vanaf minuut i, met winststop; max 24 uur."""
    e = O[i]
    risk = risk_frac * e
    stop, best = -1.0, 0.0
    end = min(i + 1440, len(O) - 1)
    for j in range(i, end):
        hi = ((H[j] - e) if side > 0 else (e - L[j])) / risk
        lo = ((L[j] - e) if side > 0 else (e - H[j])) / risk
        if lo <= stop:
            return stop - COST_F * e / risk, j
        if hi >= 2.0:
            return 2.0 - COST_F * e / risk, j
        cl = (C[j] - e) * side / risk
        best = max(best, cl)
        if best >= ACT_R:
            stop = max(stop, LOCK_R, KEEP * best)
    return (C[end] - e) * side / risk - COST_F * e / risk, end


def simulate(cands, C, mode, max_pos, cap, per):
    """cands: lijst (i, side, e, risk_frac, R, exit). Geeft dagresultaten (% equity) en totaal."""
    open_pos, eq, peak, maxdd, daily = [], 100.0, 100.0, 0.0, {}
    trades, stop_day, first_day = 0, None, cands[0][6][0] if cands else None
    for (i, side, e, rf, r, ex, day) in cands:
        # sluit posities die vóór deze minuut eindigden
        keep = []
        for p in open_pos:
            if p["ex"] <= i:
                pnl = p["r"] * p["risk"]
                eq += pnl
                daily[p["day_ex"]] = daily.get(p["day_ex"], 0.0) + pnl
            else:
                keep.append(p)
        open_pos = keep
        # open resultaat (mark-to-market) voor drawdown en voor de terugwinvoorwaarde
        mtm = sum(((C[i] - p["e"]) * p["side"] / (p["rf"] * p["e"])) * p["risk"] for p in open_pos)
        peak = max(peak, eq)
        maxdd = max(maxdd, (peak - (eq + mtm)) / peak * 100)
        if stop_day is None and eq + mtm <= 85.0:
            stop_day = day[0]                       # hier zou de bot stoppen (−15% vanaf de start)
        if len(open_pos) >= max_pos:
            continue
        if open_pos and mode == "terugwinnen" and mtm >= 0:
            continue
        if open_pos and mode == "piramide" and mtm <= 0:
            continue
        used = sum(p["risk"] for p in open_pos)
        risk = min(per, cap - used)
        if risk < 0.2:
            continue
        open_pos.append({"e": e, "side": side, "rf": rf, "r": r, "ex": ex, "risk": risk, "day_ex": day[1]})
        trades += 1
    for p in open_pos:
        eq += p["r"] * p["risk"]
    d = np.array(list(daily.values())) if daily else np.array([0.0])
    wk = None
    if stop_day:
        wk = round((pd.Timestamp(str(stop_day)) - pd.Timestamp(str(first_day))).days / 7, 1)
    return {"weken_tot_stop": wk, "rendement_pct": round(eq - 100, 1), "max_drawdown_pct": round(maxdd, 1), "slechtste_dag_pct": round(d.min(), 1),
            "dagen_slechter_dan_min5_pct": int((d < -5).sum()), "trades": trades}


def main() -> int:
    raw = pd.read_csv(SRC, usecols=["open_utc", "open", "high", "low", "close"])
    raw["open_utc"] = pd.to_datetime(raw["open_utc"], utc=True)
    raw = raw.set_index("open_utc").sort_index()
    raw = raw[(raw.index >= "2024-01-01") & (raw.index < "2026-01-01")]
    O, H, L, C = (raw[k].values for k in ("open", "high", "low", "close"))
    ny = raw.index.tz_convert("America/New_York")
    days = np.array([str(t.date()) for t in raw.index])
    slots = np.flatnonzero((ny.minute % 15 == 2) & (ny.hour >= 2) & (ny.hour <= 14) & (ny.weekday < 5))
    for label, sticky in (("willekeurige richting", 0.5), ("koppige richting (85% zelfde)", 0.85)):
        rnd = random.Random(7)
        side, cands = 1, []
        for i in slots:
            if rnd.random() >= 0.25:
                continue
            side = side if rnd.random() < sticky else -side
            rf = rnd.choice([0.003, 0.005, 0.007])
            r, ex = outcome(O, H, L, C, int(i), side, rf)
            cands.append((int(i), side, O[i], rf, r, ex, (days[i], days[ex])))
        print(f"\n{label}: {len(cands)} voorstellen 2024-2025, gem {np.mean([c[4] for c in cands]):+.3f} R per voorstel")
        print(f"  {'variant':42s} {'weken tot −15%':>15s} {'rendement':>10s} {'max daling':>11s} {'slechtste dag':>14s} {'dagen < −5%':>12s} {'trades':>7s}")
        for name, mode, mp, cap, per in (("1. max 1 positie × 2%", "alle", 1, 2.0, 2.0),
                                         ("2. max 5, samen 6%", "alle", 5, 6.0, 2.0),
                                         ("3. max 5, 6%, alleen bijstappen bij verlies", "terugwinnen", 5, 6.0, 2.0),
                                         ("4. max 5, 6%, alleen bijstappen bij winst", "piramide", 5, 6.0, 2.0)):
            o = simulate(cands, C, mode, mp, cap, per)
            print(f"  {name:42s} {str(o['weken_tot_stop']):>15s} {o['rendement_pct']:+9.1f}% {o['max_drawdown_pct']:10.1f}% {o['slechtste_dag_pct']:+13.1f}% "
                  f"{o['dagen_slechter_dan_min5_pct']:12d} {o['trades']:7d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
