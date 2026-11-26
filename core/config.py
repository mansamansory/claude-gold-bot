"""Laadt het centrale configuratiebestand en de lokale geheimen.

* config/settings.json  — alle instellingen (gaat WEL in Git, bevat geen geheimen)
* config/secrets.env    — tokens/wachtwoorden (staat in .gitignore, gaat NOOIT in Git)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VALID_MODES = ("READ_ONLY", "SIGNAL_ONLY", "AUTO_DEMO")
BLOCKED_MODES = ("AUTO_LIVE",)


def load_secrets(path: Path) -> dict:
    secrets: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            secrets[k.strip()] = v.strip().strip('"').strip("'")
    # Omgevingsvariabelen gaan voor (handig op een VPS)
    for k in ("MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "MT5_PATH",
              "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_USER_ID"):
        if os.environ.get(k):
            secrets[k] = os.environ[k]
    return secrets


def load_config(settings_path: Path | None = None, secrets_path: Path | None = None) -> dict:
    settings_path = settings_path or ROOT / "config" / "settings.json"
    secrets_path = secrets_path or ROOT / "config" / "secrets.env"
    cfg = json.loads(settings_path.read_text(encoding="utf-8"))
    cfg["secrets"] = load_secrets(secrets_path)
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    mode = cfg["mode"]
    if mode in BLOCKED_MODES:
        raise SystemExit("AUTO_LIVE is technisch geblokkeerd in versie 1.0.")
    if mode not in VALID_MODES:
        raise SystemExit(f"Onbekende modus {mode!r}. Kies uit {VALID_MODES}.")
    r = cfg["risk"]
    # Harde plafonds: configuratie kan deze niet overschrijden in v1.0
    if r["risk_per_trade_pct"] > 0.5:
        raise SystemExit("risk_per_trade_pct > 0,5% is in v1.0 niet toegestaan.")
    if r["max_open_positions"] != 1:
        raise SystemExit("v1.0 ondersteunt exact één gelijktijdige botpositie.")
    if r["max_daily_loss_pct"] > 2 or r["max_total_drawdown_pct"] > 5:
        raise SystemExit("Dag- of drawdownlimiet boven het v1.0-plafond.")
