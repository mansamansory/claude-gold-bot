"""Datums van Chinees Nieuwjaar, Diwali (Lakshmi Puja) en Eid al-Fitr, berekend uit de nieuwe maan (Meeus,
Astronomical Algorithms hfst. 49, hoofdtermen). Gecontroleerd tegen gepubliceerde lijsten (zie VALIDATIE)."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

VALIDATIE = {
    "lny": ["2003-02-01", "2004-01-22", "2005-02-09", "2006-01-29", "2007-02-18", "2008-02-07", "2009-01-26",
            "2010-02-14", "2011-02-03", "2012-01-23", "2013-02-10", "2014-01-31", "2015-02-19", "2016-02-08",
            "2017-01-28", "2018-02-16", "2019-02-05", "2020-01-25", "2021-02-12", "2022-02-01", "2023-01-22",
            "2024-02-10", "2025-01-29", "2026-02-17"],                         # travelchinaguide.com
    "eid": ["2010-09-10", "2011-08-31", "2012-08-19", "2013-08-08", "2014-07-28", "2015-07-18", "2016-07-06",
            "2017-06-25", "2018-06-15", "2019-06-04", "2020-05-24", "2021-05-13", "2022-05-02", "2023-04-21",
            "2024-04-10", "2025-03-30"],                                       # calendarific.com (Saudi-Arabië)
    "diwali": ["2020-11-14", "2021-11-04", "2022-10-24", "2023-11-12", "2024-11-01", "2025-10-21"],  # dekhopanchang
}


def new_moon_utc(k: int) -> datetime:
    T = k / 1236.85
    jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * T ** 2 - 0.000000150 * T ** 3 + 0.00000000073 * T ** 4)
    E = 1 - 0.002516 * T - 0.0000074 * T ** 2
    M = math.radians((2.5534 + 29.10535670 * k - 0.0000014 * T ** 2) % 360)
    Mp = math.radians((201.5643 + 385.81693528 * k + 0.0107582 * T ** 2) % 360)
    F = math.radians((160.7108 + 390.67050284 * k - 0.0016118 * T ** 2) % 360)
    Om = math.radians((124.7746 - 1.56375588 * k + 0.0020672 * T ** 2) % 360)
    jde += (-0.40720 * math.sin(Mp) + 0.17241 * E * math.sin(M) + 0.01608 * math.sin(2 * Mp)
            + 0.01039 * math.sin(2 * F) + 0.00739 * E * math.sin(Mp - M) - 0.00514 * E * math.sin(Mp + M)
            + 0.00208 * E * E * math.sin(2 * M) - 0.00111 * math.sin(Mp - 2 * F) - 0.00057 * math.sin(Mp + 2 * F)
            + 0.00056 * E * math.sin(2 * Mp + M) - 0.00042 * math.sin(3 * Mp) + 0.00042 * E * math.sin(M + 2 * F)
            + 0.00038 * E * math.sin(M - 2 * F) - 0.00024 * E * math.sin(2 * Mp - M) - 0.00017 * math.sin(Om))
    unix = (jde - 2440587.5) * 86400 - 69          # TT → UTC (ΔT ≈ 69 s)
    return datetime.fromtimestamp(unix, tz=timezone.utc)


def moons(year: int):
    k0 = int((year - 2000) * 12.3685) - 2
    return [new_moon_utc(k) for k in range(k0, k0 + 16)]


def lny(year: int) -> date:
    for m in moons(year):
        d = (m + timedelta(hours=8)).date()
        if date(year, 1, 21) <= d <= date(year, 2, 20):
            return d
    raise ValueError(year)


def diwali(year: int) -> date:
    for m in moons(year):
        ist = m + timedelta(hours=5, minutes=30)
        d = ist.date()
        if date(year, 10, 18) <= d <= date(year, 11, 16):
            return d if ist.hour * 60 + ist.minute >= 17 * 60 + 30 else d - timedelta(days=1)
    raise ValueError(year)


def eid(year: int) -> list[date]:
    out = []
    anchor = date(2024, 4, 8)                       # nieuwe maan vóór Eid 2024
    for n in range(-30, 5):
        est = anchor + timedelta(days=round(354.367 * n))
        if est.year != year:
            continue
        m = min((x for y in (year - 1, year, year + 1) for x in moons(y)),
                key=lambda x: abs((x.date() - est).days))
        out.append((m + timedelta(days=1 if m.hour < 15 else 2)).date())
    return out


def all_festivals(y0=2003, y1=2026) -> dict[str, list[date]]:
    return {"lny": [lny(y) for y in range(y0, y1 + 1)], "diwali": [diwali(y) for y in range(y0, y1 + 1)],
            "eid": sorted({d for y in range(y0, y1 + 1) for d in eid(y)})}


def validate() -> dict:
    f = all_festivals()
    out = {}
    for k, ref in VALIDATIE.items():
        got = {d.isoformat() for d in f[k]}
        diffs = []
        for r in ref:
            rd = date.fromisoformat(r)
            best = min(f[k], key=lambda d: abs((d - rd).days))
            if best != rd:
                diffs.append((r, best.isoformat()))
        out[k] = {"gecontroleerd": len(ref), "afwijkingen": diffs, "max_dagen": max([abs((date.fromisoformat(a) - date.fromisoformat(b)).days) for a, b in diffs] or [0])}
        _ = got
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(validate(), indent=1))
