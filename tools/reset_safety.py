"""Handmatige reset van veiligheidsstop / pauze / modus-override. Bewust NIET via Telegram.

Start (bot gestopt):  python tools\\reset_safety.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT  # noqa: E402
from data.db import Database  # noqa: E402

def main() -> int:
    db = Database(ROOT / "data" / "bot.sqlite")
    print("Huidig: safety_stop=%s paused=%s mode_override=%s" %
          (db.get("safety_stop"), db.get("paused"), db.get("mode_override")))
    if input("Alles resetten? Typ RESET: ").strip() != "RESET":
        print("Niets gewijzigd.")
        return 1
    db.set("safety_stop", False)
    db.set("paused", False)
    db.set("mode_override", None)
    db.event("WARN", "MANUAL_RESET", "veiligheidsstatus handmatig gereset")
    print("Gereset. Let op: de drawdown-referentie (initial_equity) is NIET gewijzigd.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
