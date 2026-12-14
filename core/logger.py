"""Logging met UTC-tijdstempels (ISO 8601) naar bestand en console."""
from __future__ import annotations

import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging(log_dir: Path, level: int = logging.INFO) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)sZ %(levelname)s %(name)s: %(message)s",
                            datefmt="%Y-%m-%dT%H:%M:%S")
    fmt.converter = time.gmtime  # altijd UTC, nooit lokale systeemtijd
    root = logging.getLogger("cgb")
    root.setLevel(level)
    if not root.handlers:
        fh = RotatingFileHandler(log_dir / "bot.log", maxBytes=5_000_000, backupCount=5,
                                 encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        if sys.stderr is not None:          # onzichtbaar gestart (pythonw / .exe): geen console
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            root.addHandler(sh)
    return root
