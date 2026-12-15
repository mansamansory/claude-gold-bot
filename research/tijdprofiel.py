"""Tijdsprofiel XAUUSD (beschrijvend, GEEN strategie en dus geen hypothese voor de teller).

Vraag eigenaar 15-12-2026: "wat zijn de meest zinvolle tijden als het gaat om verschuivingen op de markt?"
Meet uit M1-data (2003-2026) per New York-uur:
  - beweeglijkheid: gemiddelde absolute uurbeweging (in % van de prijs) en aandeel 'grote uren' (top 10%);
  - keerpunten: in welk uur de dagtop en de dagbodem van de handelsdag (18:00-17:00 NY) worden gezet;
  - weekdag-beweeglijkheid; en rond NFP/CPI (08:30 NY) de beweging van 08:30-09:30 NY t.o.v. gewone dagen.
Twee periodes: 2015-2026 (huidige marktstructuur, telt voor het marktbeeld) en 2003-2014 (ter controle).
Uitvoer: research/data/tijdprofiel.json (gebruikt door het AI-marktbeeld) + samenvatting op het scherm.
Gebruik: python research/tijdprofiel.py [pad-naar-ft_XAUUSD_M1.csv]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/claude/data_in/ft_XAUUSD_M1.csv")
OUT = ROOT / "research" / "data" / "tijdprofiel.json"


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=["open_utc", "open", "high", "low", "close"])
    df["open_utc"] = pd.to_datetime(df["open_utc"], utc=True)
    return df.set_index("open_utc").sort_index()


def hourly(m1: pd.DataFrame) -> pd.DataFrame:
    h = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    ny = h.index.tz_convert("America/New_York")
    h["ny_hour"] = ny.hour
    h["weekday"] = ny.weekday
    # handelsdag = NY-datum van (tijd + 6 uur): 18:00 NY hoort bij de volgende dag
    h["tday"] = (ny + pd.Timedelta(hours=6)).date
    h["absret"] = (h["close"] - h["open"]).abs() / h["open"] * 100
    h["range"] = (h["high"] - h["low"]) / h["open"] * 100
    return h


def profile(h: pd.DataFrame) -> dict:
    out = {}
    thr = h["range"].quantile(0.9)
    by = h.groupby("ny_hour")
    vol = by["range"].mean()
    big = by["range"].apply(lambda x: float((x >= thr).mean()))
    # keerpunten: uur van dagtop en dagbodem (alleen volledige handelsdagen met >= 20 uren)
    days = h.groupby("tday")
    full = days.filter(lambda d: len(d) >= 20)
    hi_h = full.loc[full.groupby("tday")["high"].idxmax(), "ny_hour"].value_counts(normalize=True)
    lo_h = full.loc[full.groupby("tday")["low"].idxmin(), "ny_hour"].value_counts(normalize=True)
    n_days = full["tday"].nunique()
    for hr in range(24):
        if hr not in vol.index:
            continue
        out[str(hr)] = {"gem_range_pct": round(float(vol[hr]), 4), "groot_uur_kans": round(float(big[hr]), 3),
                        "dagtop_kans": round(float(hi_h.get(hr, 0)), 3), "dagbodem_kans": round(float(lo_h.get(hr, 0)), 3)}
    wd = h.groupby("weekday")["range"].mean()
    return {"per_ny_uur": out, "n_handelsdagen": int(n_days),
            "per_weekdag_gem_range_pct": {str(k): round(float(v), 4) for k, v in wd.items()},
            "groot_uur_drempel_pct": round(float(thr), 4)}


def macro(h: pd.DataFrame, dates: dict) -> dict:
    """08:30-09:30 NY op NFP/CPI-dagen vs andere werkdagen (zelfde uur)."""
    x = h[h["ny_hour"] == 8].copy()
    x["d"] = [str(t.date()) for t in x.index.tz_convert("America/New_York")]
    res = {}
    for name in ("nfp", "cpi"):
        ev = set(dates.get(name, []))
        on = x[x["d"].isin(ev)]["range"]
        off = x[~x["d"].isin(ev) & (x["weekday"] < 5)]["range"]
        if len(on):
            res[name] = {"n": int(len(on)), "gem_range_pct": round(float(on.mean()), 4),
                         "gewone_dag_pct": round(float(off.mean()), 4), "factor": round(float(on.mean() / off.mean()), 2)}
    return res


def main() -> int:
    m1 = load(SRC)
    h = hourly(m1)
    dates = json.loads((ROOT / "research" / "data" / "macro_dates.json").read_text(encoding="utf-8"))
    recent, old = h[h.index >= "2015-01-01"], h[h.index < "2015-01-01"]
    res = {"bron": f"{SRC.name} {h.index[0].date()}..{h.index[-1].date()}", "aangemaakt": str(pd.Timestamp.now("UTC").date()),
           "uitleg": "beschrijvend; NY-tijd (NL = NY + 6 u, behalve rond de zomertijdwissels). Geen strategie.",
           "2015_2026": profile(recent), "2003_2014": profile(old), "macro_2015_2026": macro(recent, dates)}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    p = res["2015_2026"]["per_ny_uur"]
    q = res["2003_2014"]["per_ny_uur"]
    print("NY-uur | NL  | range% | groot% | top% | bodem% || 2003-14 range% top% bodem%")
    for hr in range(24):
        a, b = p.get(str(hr)), q.get(str(hr))
        if a:
            print(f"  {hr:02d}   | {(hr + 6) % 24:02d}  | {a['gem_range_pct']:.3f} | {100 * a['groot_uur_kans']:5.1f} | "
                  f"{100 * a['dagtop_kans']:4.1f} | {100 * a['dagbodem_kans']:5.1f} || "
                  f"{b['gem_range_pct']:.3f} {100 * b['dagtop_kans']:4.1f} {100 * b['dagbodem_kans']:4.1f}")
    print("weekdag (0=ma):", res["2015_2026"]["per_weekdag_gem_range_pct"])
    print("macro:", res["macro_2015_2026"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
