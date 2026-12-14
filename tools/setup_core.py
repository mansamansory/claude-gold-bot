"""Logica achter de installatiehulp (M2). Geen GUI hier, zodat alles testbaar is.

Schrijft config/secrets.env (alleen op de pc van de gebruiker zelf, staat in .gitignore) en past een paar velden in
config/settings.json aan. Accepteert alleen DEMO-accounts. Wachtwoorden worden nergens gelogd of getoond.
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
SECRET_KEYS = ("MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "MT5_PATH", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_USER_ID",
               "ANTHROPIC_API_KEY")
TOKEN_RE = re.compile(r"^\d{5,12}:[A-Za-z0-9_-]{30,}$")
TERMINAL_GLOBS = (r"C:\Program Files\*MetaTrader*\terminal64.exe", r"C:\Program Files\*MT5*\terminal64.exe",
                  r"C:\Program Files (x86)\*MetaTrader*\terminal64.exe")


def secrets_path(root: Path = ROOT) -> Path:
    return root / "config" / "secrets.env"


def needs_setup(root: Path = ROOT) -> bool:
    s = read_secrets(root)
    return not (s.get("MT5_LOGIN") and s.get("TELEGRAM_TOKEN") and s.get("TELEGRAM_CHAT_ID"))


def read_secrets(root: Path = ROOT) -> dict:
    out: dict[str, str] = {}
    p = secrets_path(root)
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def write_secrets(values: dict, root: Path = ROOT) -> Path:
    """Lege velden = bestaande waarde houden (zo hoeft een wachtwoord niet opnieuw getypt te worden)."""
    cur = read_secrets(root)
    for k in SECRET_KEYS:
        v = (values.get(k) or "").strip()
        if v:
            cur[k] = v
    p = secrets_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Aangemaakt door de installatiehulp van Claude Gold Bot. NOOIT delen of naar GitHub zetten."]
    lines += [f"{k}={cur.get(k, '')}" for k in SECRET_KEYS]
    lines += [f"{k}={v}" for k, v in cur.items() if k not in SECRET_KEYS]
    tmp = p.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return p


def update_settings(root: Path, terminal_path: str | None, share: bool | None, hub_url: str | None) -> None:
    p = root / "config" / "settings.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if terminal_path:
        cfg.setdefault("broker", {})["terminal_path"] = terminal_path
    if share is not None:
        d = cfg.setdefault("deelnemen", {})
        d["enabled"] = bool(share)
        if hub_url is not None:
            d["hub_url"] = hub_url.strip()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def detect_terminals() -> list[str]:
    found = []
    for g in TERMINAL_GLOBS:
        found += glob.glob(g)
    return sorted(set(found))


def validate(v: dict) -> list[str]:
    errs = []
    if v.get("MT5_LOGIN") and not str(v["MT5_LOGIN"]).isdigit():
        errs.append("MT5-login bestaat alleen uit cijfers.")
    if v.get("MT5_PATH") and not str(v["MT5_PATH"]).lower().endswith("terminal64.exe"):
        errs.append("Kies het bestand terminal64.exe van je MetaTrader 5.")
    if v.get("TELEGRAM_TOKEN") and not TOKEN_RE.match(v["TELEGRAM_TOKEN"]):
        errs.append("Het Telegram-token ziet er niet goed uit (vorm 123456789:ABC…, van @BotFather).")
    if v.get("ANTHROPIC_API_KEY") and not str(v["ANTHROPIC_API_KEY"]).startswith("sk-ant-"):
        errs.append("De Anthropic API-sleutel begint met sk-ant- (maak hem aan op platform.claude.com).")
    for k in ("TELEGRAM_CHAT_ID", "TELEGRAM_USER_ID"):
        if v.get(k) and not re.fullmatch(r"-?\d+", str(v[k])):
            errs.append(f"{k} moet een getal zijn.")
    return errs


# ---------------------------------------------------------------------- MT5-test (via de Python van de bot)
def venv_python(root: Path = ROOT, windowed: bool = False) -> Path:
    """.venv bij de beheerder, of de meegeleverde map python\\ in het deelpakket."""
    name = "pythonw.exe" if windowed else "python.exe"
    for p in (root / ".venv" / "Scripts" / name, root / "python" / name):
        if p.exists():
            return p
    return root / ".venv" / "Scripts" / name


def check_mt5(path: str, login: str, password: str, server: str, root: Path = ROOT, run=subprocess.run) -> dict:
    """Logt in via tools/check_mt5_login.py in de venv (daar staat het MetaTrader5-pakket). Plaatst geen orders."""
    py = venv_python(root)
    if not py.exists():
        return {"ok": False, "fout": "De Python-omgeving van de bot ontbreekt (map python of .venv). Pak het pakket opnieuw uit of draai INSTALL.bat."}
    payload = json.dumps({"path": path, "login": login, "password": password, "server": server})
    try:
        r = run([str(py), str(root / "tools" / "check_mt5_login.py")], input=payload, capture_output=True, text=True,
                timeout=120, cwd=str(root), creationflags=0x08000000 if os.name == "nt" else 0)
        return json.loads((r.stdout or "").strip().splitlines()[-1])
    except Exception as e:
        return {"ok": False, "fout": f"Test mislukt: {type(e).__name__}"}


# ---------------------------------------------------------------------- Telegram
def _tg(token: str, method: str, params: dict | None = None, opener=urllib.request.urlopen) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode() if params else None
    with opener(url, data=data, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def telegram_find(token: str, opener=urllib.request.urlopen) -> dict:
    """Zoekt chat-ID en user-ID uit het /start-bericht dat de gebruiker naar zijn eigen bot stuurde."""
    try:
        me = _tg(token, "getMe", opener=opener).get("result", {})
        res = _tg(token, "getUpdates", {"timeout": 0}, opener=opener).get("result", [])
    except Exception as e:
        return {"ok": False, "fout": f"Token werkt niet ({type(e).__name__}). Kopieer het opnieuw van @BotFather."}
    for u in reversed(res):
        m = u.get("message") or {}
        if m.get("chat", {}).get("type") == "private":
            return {"ok": True, "chat": str(m["chat"]["id"]), "user": str(m.get("from", {}).get("id", "")),
                    "naam": m.get("from", {}).get("first_name", ""), "bot": me.get("username", "")}
    return {"ok": False, "fout": f"Nog geen bericht gevonden. Stuur /start naar @{me.get('username', 'je bot')} en probeer opnieuw.",
            "bot": me.get("username", "")}


def telegram_test(token: str, chat: str, opener=urllib.request.urlopen) -> bool:
    try:
        return bool(_tg(token, "sendMessage", {"chat_id": chat, "text": "CLAUDE GOLD BOT\n\nTelegram gekoppeld ✅"},
                        opener=opener).get("ok"))
    except Exception:
        return False


def anthropic_test(key: str, opener=urllib.request.urlopen) -> dict:
    """Controleert de API-sleutel met de gratis modellenlijst (geen kosten)."""
    req = urllib.request.Request("https://api.anthropic.com/v1/models", headers={"x-api-key": key,
                                                                               "anthropic-version": "2023-06-01"})
    try:
        with opener(req, timeout=20) as r:
            ids = [m.get("id") for m in json.loads(r.read().decode("utf-8")).get("data", [])]
        return {"ok": True, "modellen": ids}
    except Exception as e:
        return {"ok": False, "fout": f"Sleutel werkt niet ({type(e).__name__})."}


# ---------------------------------------------------------------------- Windows-koppelingen
def install_watchdog(root: Path = ROOT, run=subprocess.run) -> bool:
    pyw = venv_python(root, windowed=True)
    cmd = ["schtasks", "/Create", "/F", "/SC", "MINUTE", "/MO", "1", "/TN", "ClaudeGoldBot Waakhond",
           "/TR", f'"{pyw}" "{root / "tools" / "watchdog.py"}"']
    try:
        return run(cmd, capture_output=True, text=True, timeout=30).returncode == 0
    except Exception:
        return False


def install_autostart(target: Path, run=subprocess.run) -> bool:
    """Snelkoppeling naar de app in de Windows-map Opstarten (geen beheerdersrechten nodig)."""
    ps = ("$d=[Environment]::GetFolderPath('Startup'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut($d+"
          f"'\\Claude Gold Bot.lnk'); $s.TargetPath='{target}'; $s.WorkingDirectory='{target.parent}'; $s.Save()")
    try:
        return run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True,
                   text=True, timeout=30).returncode == 0
    except Exception:
        return False
