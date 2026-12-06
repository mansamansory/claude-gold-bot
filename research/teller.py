"""Teller van alle ooit getoetste hypothesen + vereiste t-waarde (zie research/PROTOCOL.md)."""
from __future__ import annotations

import json
from pathlib import Path
from statistics import NormalDist

PATH = Path(__file__).resolve().parent / "hypothesen_teller.json"


def load() -> dict:
    return json.loads(PATH.read_text()) if PATH.exists() else {"totaal": 0, "rondes": []}


def required_t(total: int) -> float:
    return max(2.58, NormalDist().inv_cdf(1 - 0.05 / (2 * max(total, 1))))


def register(ronde: str, aantal: int, datum: str) -> float:
    d = load()
    if any(r["ronde"] == ronde for r in d["rondes"]):
        return required_t(d["totaal"])
    d["totaal"] += aantal
    d["rondes"].append({"ronde": ronde, "aantal": aantal, "datum": datum, "totaal_na": d["totaal"],
                        "vereiste_t": round(required_t(d["totaal"]), 2)})
    PATH.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    return required_t(d["totaal"])
