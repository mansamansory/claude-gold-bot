"""Opruimen (eigenaar 16-12-2026 23:14: 'maak alle onnodige bestanden ongedaan en ruim alle mappen op').

Verplaatst overbodige bestanden naar de Windows-PRULLENBAK (terug te zetten; ruimte komt vrij zodra de eigenaar de
prullenbak leegt). Raakt nooit code, instellingen, geheimen, de database van de bot of de Forex Tester-brondata aan.
Wordt gestart door de waakhond (bestand data/OPRUIMEN); resultaat in data/OPRUIMEN_KLAAR.
"""
from __future__ import annotations

import ctypes
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEEP_RELEASE = "1.5.0"
KEEP_BACKUPS = 7
NOOIT = ("config", "core", "strategy", "tools", "mt5", "news", "risk", "telegram", "tests", "research", "docs", ".venv",
         "mql5", "models", "crypto", "ai", "backtest", "data/ft")


def candidates(root: Path = ROOT) -> list[Path]:
    d = root / "data"
    out: list[Path] = []
    out += sorted(d.glob("dukascopy_XAUUSD_M1_*.csv")) + sorted(d.glob("dukascopy_XAUUSD_*_mislukt.txt"))
    out += sorted(d.glob("dukascopy_EURUSD_M1_*.csv")) + sorted(d.glob("dukascopy_EURUSD_*_mislukt.txt"))
    out += sorted(d.glob("history_*.csv"))
    rel = d / "releases"
    out += [p for p in sorted(rel.glob("Claude-Gold-Bot-*.zip")) + sorted(rel.glob("release-*.json"))
            if KEEP_RELEASE not in p.name]
    backups = sorted((d / "backups").glob("bot_*.sqlite"))
    out += backups[:-KEEP_BACKUPS] if len(backups) > KEEP_BACKUPS else []
    for p in (root / "build" / "pakket", root / "build" / "pyi"):
        if p.exists():
            out.append(p)
    return out


def safe(p: Path, root: Path = ROOT) -> bool:
    try:
        rel = p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return False
    if any(rel == n or rel.startswith(n + "/") for n in NOOIT):
        return False
    return not (p.name in ("bot.sqlite", "bot.sqlite-wal", "bot.sqlite-shm", "hub.sqlite") or "secret" in p.name.lower())


def size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def to_recycle_bin(paths: list[Path]) -> int:
    """SHFileOperationW met FOF_ALLOWUNDO → prullenbak. Geeft 0 bij succes."""
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p),
                    ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]
    src = "\0".join(str(p.resolve()) for p in paths) + "\0\0"
    op = SHFILEOPSTRUCTW(None, 3, src, None, 0x40 | 0x10 | 0x4 | 0x400, 0, None, None)   # DELETE, UNDO, stil
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))


def main() -> int:
    items = [p for p in candidates() if p.exists() and safe(p)]
    total = sum(size(p) for p in items)
    code = to_recycle_bin(items) if items and sys.platform == "win32" else -1
    left = [p.name for p in items if p.exists()]
    res = {"ok": code == 0 and not left, "aantal": len(items), "mb": round(total / 1e6), "code": code,
           "niet_gelukt": left[:20], "lijst": [p.relative_to(ROOT).as_posix() for p in items]}
    (ROOT / "data" / "OPRUIMEN_KLAAR").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
