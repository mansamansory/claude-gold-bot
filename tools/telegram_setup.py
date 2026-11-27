"""Hulp bij Telegram-installatie: vindt je chat-ID en user-ID en stuurt een testbericht.

1. Maak via @BotFather een NIEUWE bot (bijv. 'Claude Gold Bot') en kopieer het token.
2. Zet TELEGRAM_TOKEN=... in config/secrets.env
3. Stuur je nieuwe bot in Telegram het bericht /start
4. Draai:  python tools\\telegram_setup.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import ROOT, load_secrets  # noqa: E402
from telegram.client import TelegramClient  # noqa: E402


def main() -> int:
    s = load_secrets(ROOT / "config" / "secrets.env")
    token = s.get("TELEGRAM_TOKEN")
    if not token:
        print("TELEGRAM_TOKEN ontbreekt in config/secrets.env")
        return 1
    tg = TelegramClient(token, "x")
    try:
        res = tg._call("getUpdates", {"timeout": 0})
    except Exception as e:
        print(f"Telegram gaf een fout ({e}). Controleer of TELEGRAM_TOKEN klopt en secrets.env is opgeslagen.")
        return 1
    seen = {}
    for u in res.get("result", []):
        m = u.get("message") or {}
        if m.get("chat"):
            seen[m["chat"]["id"]] = m.get("from", {}).get("id")
    if not seen:
        print("Geen berichten gevonden. Stuur eerst /start naar je bot en probeer opnieuw.")
        return 1
    for chat, user in seen.items():
        print(f"Gevonden: TELEGRAM_CHAT_ID={chat}  TELEGRAM_USER_ID={user}")
    chat, user = next(iter(seen.items()))
    ok = TelegramClient(token, str(chat), str(user)).send("CLAUDE GOLD BOT\n\nTelegram gekoppeld ✅")
    print("Testbericht verstuurd." if ok else "Versturen mislukt.")
    print("Zet de twee regels hierboven in config/secrets.env.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
