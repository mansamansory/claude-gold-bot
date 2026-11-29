"""Zoekt symbolen bij de broker (bijv. bitcoin) en toont de handelsvoorwaarden. Alleen lezen, geen orders.

Start: FIND_CRYPTO.bat   (of: python tools\\find_symbols.py BTC ETH)
Uitvoer op het scherm én in reports/symbols_<zoekterm>.txt (zonder accountgegevens).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_config  # noqa: E402
from mt5.mt5_adapter import MT5Adapter  # noqa: E402

TRADE_MODE = {0: "UITGESCHAKELD", 1: "alleen long", 2: "alleen short", 3: "alleen sluiten", 4: "VOLLEDIG"}


def describe(s) -> str:
    return (f"{s.name:14} | {getattr(s, 'description', '')[:34]:34} | handel: {TRADE_MODE.get(s.trade_mode, s.trade_mode):13}"
            f" | valuta winst {s.currency_profit} | digits {s.digits} | contract {s.trade_contract_size}"
            f" | lot {s.volume_min}-{s.volume_max} stap {s.volume_step} | spread nu {s.spread} pnt"
            f" | swap long {s.swap_long} short {s.swap_short} | pad {s.path}")


def main() -> int:
    terms = [t.upper() for t in sys.argv[1:]] or ["BTC"]
    cfg = load_config()
    b = MT5Adapter(cfg["secrets"], cfg["broker"], cfg["data"]["clock_samples_required"])
    if not b.connect():
        print(f"Geen MT5-verbinding: {b.last_error}")
        return 1
    syms = b.mt5.symbols_get() or []
    lines = [f"Server: {cfg['secrets'].get('MT5_SERVER', '?')} | totaal {len(syms)} symbolen | zoekterm {terms}"]
    hits = [s for s in syms if any(t in s.name.upper() or t in (getattr(s, 'description', '') or '').upper() for t in terms)]
    lines += [describe(s) for s in hits] or ["GEEN symbolen gevonden met deze zoekterm."]
    b.shutdown()
    text = "\n".join(lines)
    print(text)
    out = ROOT / "reports" / f"symbols_{'_'.join(terms)}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"\nOpgeslagen: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
