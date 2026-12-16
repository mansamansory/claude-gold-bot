"""Historische situatietoets vóór een AI-instap (eigenaar 16-12-2026; research/prereg_ronde24_situatiefilter.md).

Een situatie = (richting, set categorieën van de door de code berekende 'kansen' in die richting). De tabel
research/data/situatie_tabel.json is gebouwd op 2003–2019 en geeft per situatie n, gemiddelde R en t van een
hypothetische trade (stop 0,5%, doel 2×). De bot gebruikt hem als regel R8, alleen in de modus die de ongeziene toets
(2020–2024) heeft doorstaan; anders alleen informatief.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TABEL = Path(__file__).resolve().parents[1] / "research" / "data" / "situatie_tabel.json"
_CACHE: dict = {}

_PATTERNS = (
    ("sweep_m15", r"^m15: sweep"), ("sweep_h1", r"^h1: sweep"),
    ("breuk_m15", r"^m15: .*\(breuk"), ("breuk_h1", r"^h1: .*\(breuk"),
    ("verzwakking_m15", r"^m15: .*verliest kracht"), ("verzwakking_h1", r"^h1: .*verliest kracht"),
    ("structuur_h1", r"^h1: (hogere|lagere) toppen"),
    ("niveau_vandaag", r"(laag|top) van vandaag"), ("niveau_vorige_dag", r"(laag|top) van vorige dag"),
    ("beweging_mee", r"\(momentum"), ("beweging_overstrekt", r"overstrekt"),
)


def kans_type(text: str) -> str:
    for name, rx in _PATTERNS:
        if re.search(rx, text or ""):
            return name
    return "overig"


def situation(side: str, kansen: dict) -> str:
    items = (kansen or {}).get("koop" if side == "BUY" else "verkoop") or []
    cats = sorted({kans_type(t) for t in items})
    return f"{side}|{'+'.join(cats) if cats else 'geen'}"


def load(path: Path = TABEL) -> dict:
    key = str(path)
    if key not in _CACHE:
        try:
            _CACHE[key] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _CACHE[key] = {}
    return _CACHE[key]


def lookup(side: str, kansen: dict, table: dict | None = None) -> dict:
    t = load() if table is None else table
    sit = situation(side, kansen)
    row = (t.get("situaties") or {}).get(sit)
    return {"situatie": sit, **(row or {"n": 0})}


def verdict(side: str, kansen: dict, mode: str, table: dict | None = None) -> tuple[bool, dict]:
    """(toegestaan?, info). mode 'F1' = alleen bij bewijs, 'F2' = veto bij duidelijk verlies, anders altijd toegestaan."""
    info = lookup(side, kansen, table)
    n, m, tt = info.get("n", 0), info.get("gem_r"), info.get("t")
    if mode == "F1":
        return bool(n >= 200 and m is not None and m > 0 and (tt or 0) >= 1.0), info
    if mode == "F2":
        return not (n >= 200 and tt is not None and tt <= -2.0), info
    return True, info
