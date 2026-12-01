"""Exporteert het S1-AI-filter (fase 6, OBSERVATIEMODUS) naar een JSON-bestand dat de bot zonder scikit-learn kan
gebruiken (pure-Python boomberekening in strategy/ai_observer.py).

Zelfde model en kenmerken als research/s1_ai_filter.py (vooraf vastgelegd 01-12, uitslag: filter ZAKT, t 1,39).
Daarom: het model BESLIST NIETS. Het wordt alleen meegelogd bij elke S1-meting ('zou meedoen / overslaan'),
zodat we vooruit (live) kunnen zien of het onderscheid standhoudt. Evaluatie eind februari 2027, samen met S1.

Training: alle goud-S1-dagen jun-2016 t/m de laatste beschikbare dag; drempel = mediaan van de trainingsvoorspellingen.
Controles (moeten slagen, anders geen export):
  1. Pure-Python-berekening == sklearn predict_proba op alle trainingsrijen (verschil < 1e-9).
  2. Live kenmerkberekening (uit Candle-lijsten zoals de broker ze levert) == research-kenmerken op de laatste 250 dagen.
Gebruik: python -m research.ai_export <datamap>
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from core.models import Candle
from research.s1_ai_filter import FEATS, build, model
from strategy import ai_observer

OUT = Path("models/s1_ai_filter.json")


def export_trees(m) -> dict:
    trees = []
    for it in m._predictors:
        nodes = it[0].nodes
        trees.append([[int(n["is_leaf"]), int(n["feature_idx"]), float(n["num_threshold"]),
                       int(n["missing_go_to_left"]), int(n["left"]), int(n["right"]), float(n["value"])]
                      for n in nodes])
    base = float(np.ravel(m._baseline_prediction)[0])
    return {"baseline": base, "trees": trees}


def candles(df: pd.DataFrame) -> list[Candle]:
    return [Candle(t.to_pydatetime(), r.open, r.high, r.low, r.close) for t, r in df.iterrows()]


def main():
    d = Path(sys.argv[1])
    g = build(d / "history_XAUUSD_H4.csv", d / "history_XAUUSD_D1.csv", lambda px: 0.32 / 3650.0)
    m = model().fit(g[FEATS], (g.ret > 0).astype(int))
    p_sk = m.predict_proba(g[FEATS])[:, 1]
    thr = float(np.median(p_sk))
    spec = {"naam": "S1-AI-filter (observatie)", "kenmerken": FEATS, "drempel": thr,
            "getraind_tot": str(g.index[-1].date()), "n_train": int(len(g)),
            "status": "OBSERVATIE — beslist niets (onderzoek 01-12: verschil t 1,39 < 2,0)", **export_trees(m)}
    # controle 1: pure Python == sklearn
    pp = np.array([ai_observer.predict(spec, row) for row in g[FEATS].to_dict("records")])
    diff1 = float(np.abs(pp - p_sk).max())
    assert diff1 < 1e-9, diff1
    # controle 2: live kenmerken == research-kenmerken
    h4 = pd.read_csv(d / "history_XAUUSD_H4.csv", parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    d1 = pd.read_csv(d / "history_XAUUSD_D1.csv", parse_dates=["open_utc"]).set_index("open_utc").sort_index()
    h4 = h4[~h4.index.duplicated(keep="last")]
    d1 = d1[~d1.index.duplicated(keep="last")]
    worst, checked = 0.0, 0
    for day in g.index[-250:]:
        # S1-instap = 01:30 servertijd op 'day' → UTC via NY+7
        srv = datetime(day.year, day.month, day.day, 1, 30)
        ny = srv - timedelta(hours=7)
        from zoneinfo import ZoneInfo
        now = ny.replace(tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc)
        hc = candles(h4[(h4.index < now) & (h4.index >= now - pd.Timedelta(days=10))])
        dc = candles(d1[(d1.index < now) & (d1.index >= now - pd.Timedelta(days=420))])
        f = ai_observer.features(dc, hc, now)
        if f is None:
            continue
        ref = g.loc[day, FEATS]
        for k in FEATS:
            worst = max(worst, abs(f[k] - float(ref[k])))
        checked += 1
    assert checked > 200 and worst < 1e-9, (checked, worst)
    spec["controles"] = {"python_vs_sklearn_max_verschil": diff1, "live_kenmerken_dagen": checked,
                         "live_kenmerken_max_verschil": worst}
    # referentievectoren voor de unittest (zonder sklearn)
    idx = np.linspace(0, len(g) - 1, 20).astype(int)
    spec["referentie"] = [{"x": {k: float(g.iloc[i][k]) for k in FEATS}, "p": float(p_sk[i])} for i in idx]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(spec))
    print(json.dumps({k: v for k, v in spec.items() if k not in ("trees", "referentie")}, indent=1))


if __name__ == "__main__":
    main()
