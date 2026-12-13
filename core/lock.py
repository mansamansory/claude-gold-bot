"""Bescherming tegen dubbele processen via een exclusief lockbestand."""
from __future__ import annotations

import os
from pathlib import Path


class SingleInstance:
    def __init__(self, path: Path):
        self.path = path
        self._fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a+")
        # Windows (msvcrt) vergrendelt bytes vanaf de HUIDIGE positie; 'a+' staat aan het eind van het bestand.
        # Zonder seek(0) vergrendelt een tweede proces een ander byte en 'lukt' het dus ten onrechte.
        # 64 bytes: overlapt ook met een slot dat een oudere versie op byte 1..63 zette (lopende bot van 13-12).
        self._fh.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 64)   # 64 bytes vanaf 0: overlapt ook oude sloten
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._fh.close()
            self._fh = None
            return False
        self._fh.seek(0)
        self._fh.truncate()
        self._fh.write(str(os.getpid()))
        self._fh.flush()
        return True

    def release(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None
