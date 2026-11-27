"""Zet externe historie (bijv. Dukascopy-export) om naar het eigen CSV-formaat. Alleen lezen/omzetten.

Gebruik: python tools\\import_external.py <bron.csv> <SYMBOOL> [TIJDFRAME]
Uitvoer: data/external_<SYMBOOL>_<TIJDFRAME>.csv met open_utc,open,high,low,close,tick_volume.
Herkent kolommen 'Gmt time'/'Local time'/'time'/'date'/'timestamp' en datumnotaties
'dd.mm.yyyy HH:MM:SS(.fff)', ISO en unix-seconden. 'Local time' met offset (bijv. GMT+0100) wordt naar UTC omgezet.
Rijen met volume 0 en prijs gelijk aan de vorige (vulcandles buiten handelstijd) worden weggelaten.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TIME_COLS = ("gmt time", "local time", "time", "date", "datetime", "timestamp", "open_utc")


def parse_time(col: pd.Series) -> pd.Series:
    s = col.astype(str).str.strip()
    if s.str.fullmatch(r"\d{9,11}").all():
        return pd.to_datetime(s.astype("int64"), unit="s", utc=True)
    s = s.str.replace(r"\s*GMT([+-]\d{2})(\d{2})$", r"\1:\2", regex=True)
    dayfirst = s.str.match(r"^\d{2}\.\d{2}\.\d{4}").all()
    return pd.to_datetime(s, dayfirst=dayfirst, utc=True, format="mixed")


def convert(src: Path) -> pd.DataFrame:
    df = pd.read_csv(src)
    cols = {c.lower().strip(): c for c in df.columns}
    tcol = next((cols[c] for c in TIME_COLS if c in cols), None)
    if tcol is None:
        raise ValueError(f"Geen tijdkolom gevonden in {list(df.columns)}")
    out = pd.DataFrame({"open_utc": parse_time(df[tcol])})
    for k in ("open", "high", "low", "close"):
        out[k] = pd.to_numeric(df[cols[k]], errors="coerce")
    vol = cols.get("volume") or cols.get("tick_volume") or cols.get("tickvol")
    out["tick_volume"] = pd.to_numeric(df[vol], errors="coerce").fillna(0) if vol else 1
    out = out.dropna().sort_values("open_utc").drop_duplicates("open_utc")
    flat = (out.tick_volume == 0) & (out.high == out.low) & (out.close == out.close.shift(1))
    out = out[~flat]
    if (out.high < out.low).any():
        raise ValueError("Ongeldige data: high < low")
    return out


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src, sym = Path(sys.argv[1]), sys.argv[2].upper()
    tf = sys.argv[3].upper() if len(sys.argv) > 3 else "M1"
    out = convert(src)
    dest = ROOT / "data" / f"external_{sym}_{tf}.csv"
    out.assign(open_utc=out.open_utc.map(lambda t: t.isoformat())).to_csv(dest, index=False)
    print(f"{len(out)} rijen {out.open_utc.iloc[0]} t/m {out.open_utc.iloc[-1]} -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
