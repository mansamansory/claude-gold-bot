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
        self.outbox: list[tuple[float, str]] = []   # niet-bezorgde berichten (max 50)
        self._last_flush = 0.0
        self._stop = threading.Event()
        self._offset = 0

    def _call(self, method: str, params: dict, timeout: float = 15) -> dict:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(API.format(token=self.token, method=method), data=data)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    def _post(self, text: str) -> bool:
        return self._call("sendMessage", {"chat_id": self.chat_id, "text": text}).get("ok", False)

    def send(self, text: str, retries: int = 2) -> bool:
        if not self.enabled:
            log.info("[Telegram uit] %s", text.replace("\n", " | "))
            return False
        for attempt in range(retries + 1):
            try:
                if self._post(text):
                    self.failures = 0
                    self.flush(force=True)  # verbinding werkt weer: achterstand meteen versturen
                    return True
            except Exception as e:  # netwerkfouten nooit doorgeven
                log.warning("Telegram verzenden mislukt (%s/%s): %s", attempt + 1, retries + 1, e)
            if attempt < retries:
                time.sleep(1 + attempt)
        self.failures += 1
        self.outbox = (self.outbox + [(time.time(), text)])[-50:]
        log.warning("Bericht in wachtrij gezet (%s wachtend)", len(self.outbox))
        return False

    def flush(self, force: bool = False) -> None:
        """Probeert wachtende berichten te bezorgen (max 1× per 30 s, zonder te blokkeren)."""
        if not self.outbox or (not force and time.time() - self._last_flush < 30):
            return
        self._last_flush = time.time()
        while self.outbox:
            ts, text = self.outbox[0]
            stamp = time.strftime("%H:%M", time.localtime(ts))
            try:
                if not self._post(f"(vertraagd bezorgd, oorspronkelijk {stamp})\n{text}"):
                    return
            except Exception:
                return
            self.outbox.pop(0)

    def send_photo(self, png: bytes, caption: str = "") -> bool:
        """Verstuurt een PNG (multipart, alleen stdlib). Mislukt nooit hard; bij een fout gaat de tekst als bericht."""
        if not self.enabled:
            log.info("[Telegram uit] foto: %s", caption.replace("\n", " | "))
            return False
        boundary = "cgb" + str(int(time.time() * 1000))
        parts = []
        for k, v in (("chat_id", self.chat_id), ("caption", caption[:1000])):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="grafiek.png"\r\n'
                     f'Content-Type: image/png\r\n\r\n'.encode() + png + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(API.format(token=self.token, method="sendPhoto"), data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if json.loads(r.read().decode()).get("ok"):
                    self.failures = 0
                    return True
        except Exception as e:
            log.warning("Telegram foto mislukt: %s", e)
        self.send(caption + "\n(grafiek kon niet worden verstuurd)")
        return False

    # ------------------------------------------------------------------ knoppen (inline keyboard)
    def send_buttons(self, text: str, buttons: list[list[tuple[str, str]]]) -> int | None:
        """Verstuurt een bericht met knoppen. Geeft message_id terug, of None (dan zonder knoppen in de wachtrij)."""
        if not self.enabled:
            log.info("[Telegram uit] %s", text.replace("\n", " | "))
            return None
        markup = json.dumps({"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]})
        try:
            res = self._call("sendMessage", {"chat_id": self.chat_id, "text": text, "reply_markup": markup})
            if res.get("ok"):
                self.failures = 0
                return res["result"]["message_id"]
        except Exception as e:
            log.warning("Telegram knoppenbericht mislukt: %s", e)
        self.send(text + "\n(knoppen niet beschikbaar — Telegram-storing)")
        return None

    def answer_callback(self, callback_id: str, text: str) -> None:
        try:
            self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:190]})
        except Exception as e:
            log.warning("answerCallbackQuery mislukt: %s", e)

    def remove_buttons(self, message_id: int | None) -> None:
        if not message_id or not self.enabled:
            return
        try:
            self._call("editMessageReplyMarkup", {"chat_id": self.chat_id, "message_id": message_id,
                                                  "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception as e:
            log.warning("Knoppen verwijderen mislukt: %s", e)

    def is_authorized(self, msg: dict) -> bool:
        return (str(msg.get("chat", {}).get("id")) == self.chat_id
                and str(msg.get("from", {}).get("id")) == self.user_id)

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            try:
                res = self._call("getUpdates", {"offset": self._offset, "timeout": 25,
                                                 "allowed_updates": json.dumps(["message", "callback_query"])}, timeout=35)
                for upd in res.get("result", []):
                    self._offset = upd["update_id"] + 1
                    cb = upd.get("callback_query")
                    if cb:
                        m = cb.get("message") or {}
                        if self.is_authorized({"chat": m.get("chat", {}), "from": cb.get("from", {})}):
                            self.commands.put(("CB", cb.get("data", ""), cb.get("id"), m.get("message_id")))
                        else:
                            log.warning("Onbevoegde knopdruk genegeerd van %s", cb.get("from", {}).get("id"))
                            self.answer_callback(cb.get("id"), "Niet geautoriseerd.")
                        continue
                    msg = upd.get("message") or {}
                    text = (msg.get("text") or "").strip()
                    if not text.startswith("/"):
                        continue
                    if self.is_authorized(msg):
                        self.commands.put(text)
                    else:
                        log.warning("Onbevoegd commando genegeerd van chat %s", msg.get("chat", {}).get("id"))
            except Exception as e:   # losse verbrekingen (WinError 10054) zijn normaal: pas na 3× op rij waarschuwen
                self._poll_fails = getattr(self, "_poll_fails", 0) + 1
                (log.warning if self._poll_fails >= 3 else log.info)("Telegram polling fout (%d× op rij): %s",
                                                                       self._poll_fails, e)
                self._stop.wait(10)
                continue
            self._poll_fails = 0

    def start_polling(self) -> None:
        if self.enabled:
            threading.Thread(target=self._poll_loop, name="telegram-poll", daemon=True).start()
        else:   # Telegram is optioneel (installatiehulp 'Later instellen'): één regel, geen foutmeldingen
            log.info("Telegram staat uit (geen token/chat-ID). Bediening via de app; koppelen kan via Instellingen.")

    def stop(self) -> None:
        self._stop.set()
