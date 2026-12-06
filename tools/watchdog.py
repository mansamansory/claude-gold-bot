"""WAAKHOND — controleert elk kwartier (Windows-taak) of de bot nog leeft. Plaatst nooit orders.

- Bot draait (lockbestand bezet) maar al > 90 min geen enkele logregel → Telegram 'BOT HANGT?' (max 1× per 3 uur).
- Bot draait niet en de laatste START/STOP was een STOP → bewust gestopt → niets doen.
- Bot draait niet zonder STOP-afmelding (crash, Windows-update) → START_BOT.bat starten + Telegram-melding.
  Maximaal 3 herstarts per 6 uur; daarna alleen een melding 'kom kijken'.
Installeren: WATCHDOG_INSTALL.bat (Windows-taak elke 15 min) · verwijderen: WATCHDOG_REMOVE.bat.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HANG_MIN, HANG_REPEAT_S = 90, 3 * 3600
MAX_RESTARTS, WINDOW_S = 3, 6 * 3600


def decide(bot_running: bool, last_kind: str | None, last_event_age_min: float | None, state: dict, now_s: float):
    """Pure beslisregel → (actie, toelichting). Acties: 'ok', 'hang_alert', 'restart', 'limit_alert', 'stopped'."""
    if bot_running:
        if last_event_age_min is not None and last_event_age_min > HANG_MIN:
            if now_s - state.get("last_hang_alert", 0) >= HANG_REPEAT_S:
                return "hang_alert", f"al {last_event_age_min:.0f} min geen activiteit in het logboek"
        return "ok", "bot draait"
    if last_kind == "STOP":
        return "stopped", "bewust gestopt (laatste afmelding = STOP)"
    recent = [t for t in state.get("restarts", []) if now_s - t < WINDOW_S]
    if len(recent) >= MAX_RESTARTS:
        if now_s - state.get("last_limit_alert", 0) >= HANG_REPEAT_S:
            return "limit_alert", f"{len(recent)} herstarts in 6 uur — niet opnieuw gestart"
        return "ok", "herstartlimiet, melding al verstuurd"
    return "restart", "bot draait niet en meldde zich niet af"


def bot_running() -> bool:
    from core.lock import SingleInstance
    lock = SingleInstance(ROOT / "data" / "bot.lock")
    if lock.acquire():
        lock.release()
        return False
    return True


def last_activity():
    p = ROOT / "data" / "bot.sqlite"
    if not p.exists():
        return None, None
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
    try:
        k = c.execute("SELECT kind FROM events WHERE kind IN ('START','STOP') ORDER BY id DESC LIMIT 1").fetchone()
        ts = c.execute("SELECT MAX(ts_utc) FROM events").fetchone()[0]
    finally:
        c.close()
    age = None
    if ts:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() / 60
    return (k[0] if k else None), age


def telegram(text: str) -> None:
    try:
        from core.config import load_config
        s = load_config()["secrets"]
        tok, chat = s.get("TELEGRAM_TOKEN", ""), s.get("TELEGRAM_CHAT_ID", "")
        if not tok or not chat:
            return
        data = urllib.parse.urlencode({"chat_id": chat, "text": "CLAUDE GOLD BOT\n\n🐕 WAAKHOND\n" + text}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=15).read()
    except Exception as e:  # melding mislukt: alleen loggen
        log(f"Telegram mislukt: {e!r}")


def log(msg: str) -> None:
    (ROOT / "logs").mkdir(exist_ok=True)
    with open(ROOT / "logs" / "watchdog.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {msg}\n")


def main() -> int:
    sp = ROOT / "data" / "watchdog_state.json"
    state = json.loads(sp.read_text()) if sp.exists() else {}
    now_s = time.time()
    running = bot_running()
    kind, age = (None, None)
    try:
        kind, age = last_activity()
    except Exception as e:
        log(f"database niet leesbaar: {e!r}")
    action, why = decide(running, kind, age, state, now_s)
    log(f"{action}: {why}")
    if action == "hang_alert":
        state["last_hang_alert"] = now_s
        telegram(f"De bot draait, maar {why}. Kijk even op de pc (MT5 en het botvenster).")
    elif action == "limit_alert":
        state["last_limit_alert"] = now_s
        telegram(f"{why}. Er gaat iets structureel mis; kom even naar de pc kijken. Open posities blijven "
                 "beschermd door broker-side SL/TP.")
    elif action == "restart":
        state.setdefault("restarts", []).append(now_s)
        state["restarts"] = [t for t in state["restarts"] if now_s - t < WINDOW_S]
        if sys.platform == "win32":
            subprocess.Popen(["cmd", "/c", "start", "", str(ROOT / "START_BOT.bat")], cwd=str(ROOT))
        telegram("De bot draaide niet en had zich niet afgemeld (crash, update of stroom). Ik heb hem opnieuw gestart.")
    sp.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main())
