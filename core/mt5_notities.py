"""AI-aantekeningen ook in MT5 zelf (eigenaar 16-12-2026: 'Zijn de aantekeningen ook in mt5 zelf te zien').

De Python-koppeling kan niet in een MT5-grafiek tekenen. Daarom schrijft de bot zijn AI-aantekeningen naar een
tekstbestand in de gedeelde MT5-map (Common\\Files). De indicator mql5/ClaudeGoldBot_AI.mq5 leest dat bestand en
tekent het in de grafiek. De indicator kan alleen tekenen: hij handelt nooit en wijzigt geen posities.

Bestandsformaat (UTF-8, tab-gescheiden, één regel per item; tijden in SERVERTIJD-epoch, zoals de MT5-grafiek):
  H  <bijgewerkt NL hh:mm>
  M  <server_epoch> <BUY|SELL|NIETS> <status> <vertrouwen> <prijs> <tekst>
  P  <server_epoch> <BUY|SELL> <instap> <sl> <tp> <status>
  N  <NL hh:mm> <tekst>
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.timeutil import ny_close_offset, to_nl, to_unix

log = logging.getLogger(__name__)

INDICATOR = "ClaudeGoldBot_AI.mq5"
SRC = Path(__file__).resolve().parent.parent / "mql5" / INDICATOR


def parse_utc(s):
    try:
        d = datetime.fromisoformat(s) if s else None
    except ValueError:
        return None
    return None if d is None else (d if d.tzinfo else d.replace(tzinfo=timezone.utc))


def file_name(login: int | str) -> str:
    return f"ClaudeGoldBot_AI_{login}.txt"


def _clean(s) -> str:
    return " ".join(str(s or "").replace("\t", " ").split())


def build_lines(conn: sqlite3.Connection, offset_for, now: datetime, hours: int = 24, n_notes: int = 6) -> list[str]:
    """offset_for(utc_datetime) -> seconden servertijd vóór UTC (of None = onbekend → dat item overslaan)."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ai_decisions)")}
    if not cols:
        return [f"H\t{to_nl(now).strftime('%H:%M')}"]
    nsel = "notitie" if "notitie" in cols else "''"
    since = (now - timedelta(hours=hours)).isoformat()
    rows = conn.execute(f"SELECT ts_utc, actie, status, vertrouwen, {nsel}, reden, prijs, voorstel, sl_v, tp_v "
                        "FROM ai_decisions WHERE ts_utc>=? ORDER BY ts_utc", (since,)).fetchall()
    out = [f"H\t{to_nl(now).strftime('%H:%M')}"]
    niets_per_uur: dict[str, str] = {}
    plan = None
    for ts, act, st, conf, note, why, px, vs, slv, tpv in rows:
        t = parse_utc(ts)
        off = offset_for(t) if t else None
        if t is None or off is None or not px:
            continue
        se = int(to_unix(t)) + int(off)
        txt = _clean(note) or (f"niets ({_clean(why)[:40]})" if act not in ("BUY", "SELL") else "")
        line = f"M\t{se}\t{act}\t{_clean(st)}\t{float(conf or 0):.2f}\t{float(px):.2f}\t{txt}"
        if act in ("BUY", "SELL"):
            out.append(line)
        else:
            niets_per_uur[ts[:13]] = line           # 'niets' hooguit één aantekening per uur (overzicht)
        if vs in ("BUY", "SELL") and slv and tpv and (now - t).total_seconds() <= 3600:
            sg = 1 if vs == "BUY" else -1
            plan = (f"P\t{se}\t{vs}\t{px:.2f}\t{px - sg * slv:.2f}\t{px + sg * tpv:.2f}\t{_clean(st)}")
    out.extend(niets_per_uur.values())
    if plan:
        out.append(plan)
    last = conn.execute(f"SELECT ts_utc, actie, {nsel}, reden FROM ai_decisions ORDER BY id DESC LIMIT ?",
                        (n_notes,)).fetchall()
    for ts, act, note, why in last:
        t = parse_utc(ts)
        out.append(f"N\t{to_nl(t).strftime('%H:%M') if t else ''}\t{act}: {_clean(note) or _clean(why)[:70]}")
    return out


def offset_func(broker):
    if getattr(broker, "time_rule", "") == "NY_CLOSE_PLUS_7":
        return ny_close_offset
    off = getattr(broker, "server_offset", None)
    return lambda _t: off


def write(path: Path, lines: list[str]) -> bool:
    """Atomair wegschrijven; lukt het niet (indicator leest net), dan volgende ronde opnieuw."""
    tmp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def install_indicator(data_path: str | None) -> str:
    """Zet de indicator-bron in <MT5-datamap>\\MQL5\\Indicators (alleen als hij ontbreekt of verouderd is)."""
    if not data_path or not SRC.exists():
        return "overgeslagen"
    dst = Path(data_path) / "MQL5" / "Indicators" / INDICATOR
    try:
        if dst.exists() and dst.read_bytes() == SRC.read_bytes():
            return "actueel"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC, dst)
        return "geplaatst"
    except OSError as e:
        log.warning("MT5-indicator plaatsen mislukt: %s", e)
        return "mislukt"


class Exporter:
    def __init__(self, db, broker, every_s: float = 15.0):
        self.db, self.broker, self.every = db, broker, every_s
        self._at = 0.0
        self._installed = False

    def step(self, now: datetime | None = None, mono: float | None = None) -> bool:
        import time
        mono = time.monotonic() if mono is None else mono
        if mono - self._at < self.every:
            return False
        self._at = mono
        info = self.broker.mt5_paths() if hasattr(self.broker, "mt5_paths") else None
        if not info:
            return False
        common, data_path, login = info
        if not self._installed:
            res = install_indicator(data_path)
            self._installed = True
            self.db.event("INFO", "MT5_INDICATOR", f"AI-aantekeningen-indicator: {res}")
        now = now or datetime.now(timezone.utc)
        lines = build_lines(self.db.conn, offset_func(self.broker), now)
        return write(Path(common) / "Files" / file_name(login), lines)
