"""Telegram Bot API via de standaardbibliotheek (geen extra packages).

* Versturen faalt NOOIT hard: een Telegram-storing mag de trading-engine niet stoppen.
* Commando's worden alleen geaccepteerd van de geautoriseerde chat én gebruiker.
* De poll-thread zet commando's in een wachtrij; de hoofdlus verwerkt ze (MT5 is niet
  thread-safe, dus alleen de hoofdlus praat met MT5).
"""
from __future__ import annotations

import json
import logging
import queue
import threading
import time
import urllib.parse
import urllib.request

log = logging.getLogger("cgb.telegram")
API = "https://api.telegram.org/bot{token}/{method}"


class TelegramClient:
    def __init__(self, token: str, chat_id: str, user_id: str = ""):
        self.token = token
        self.chat_id = str(chat_id)
        self.user_id = str(user_id or chat_id)
        self.enabled = bool(token and chat_id)
        self.commands: "queue.Queue[str]" = queue.Queue()
        self.failures = 0
        self._stop = threading.Event()
        self._offset = 0

    def _call(self, method: str, params: dict, timeout: float = 15) -> dict:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(API.format(token=self.token, method=method), data=data)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    def send(self, text: str, retries: int = 2) -> bool:
        if not self.enabled:
            log.info("[Telegram uit] %s", text.replace("\n", " | "))
            return False
        for attempt in range(retries + 1):
            try:
                ok = self._call("sendMessage", {"chat_id": self.chat_id, "text": text}).get("ok", False)
                if ok:
                    self.failures = 0
                    return True
            except Exception as e:  # netwerkfouten nooit doorgeven
                log.warning("Telegram verzenden mislukt (%s/%s): %s", attempt + 1, retries + 1, e)
            time.sleep(1 + attempt)
        self.failures += 1
        return False

    def is_authorized(self, msg: dict) -> bool:
        return (str(msg.get("chat", {}).get("id")) == self.chat_id
                and str(msg.get("from", {}).get("id")) == self.user_id)

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            try:
                res = self._call("getUpdates", {"offset": self._offset, "timeout": 25}, timeout=35)
                for upd in res.get("result", []):
                    self._offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    text = (msg.get("text") or "").strip()
                    if not text.startswith("/"):
                        continue
                    if self.is_authorized(msg):
                        self.commands.put(text)
                    else:
                        log.warning("Onbevoegd commando genegeerd van chat %s", msg.get("chat", {}).get("id"))
            except Exception as e:
                log.warning("Telegram polling fout: %s", e)
                self._stop.wait(10)

    def start_polling(self) -> None:
        if self.enabled:
            threading.Thread(target=self._poll_loop, name="telegram-poll", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
