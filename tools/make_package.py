"""Bouwt het deelpakket (M3): data/releases/Claude-Gold-Bot-<versie>.zip + release-<versie>.json (concept).

Inhoud: alleen de code die de bot nodig heeft (vaste lijst), de app (.exe), een eigen Python (embeddable, met de
pakketten uit requirements.txt), LEESMIJ.txt, DEELNEMEN.md en een settings.json-sjabloon voor deelnemers.
NOOIT erin: config/secrets.env, databases, logs, deelnemercode, hub-gegevens, onderzoek/data, Git.
Na het bouwen wordt elk bestand gescand op geheimen (Telegram-token, wachtwoordregels, secrets.env); bij een treffer
wordt het pakket NIET gemaakt. Publiceren (deelnemers een update aanbieden) gebeurt apart met /publiceer.

Gebruik (op de pc van de beheerder): python tools/make_package.py [--zonder-python]
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE_DIRS = ("core", "mt5", "mql5", "risk", "strategy", "telegram", "news", "crypto", "ai", "models")
DATA_FILES = ("data/__init__.py", "data/db.py")
TOOLS = ("__init__.py", "app.py", "launcher.py", "setup_core.py", "setup_wizard.py", "check_mt5_login.py", "updater.py",
         "dashboard.py", "dashboard_auth.py", "dashboard.html", "mobile.html", "meldingen.js", "handel.js", "sw.js", "push_setup.py", "hub.py", "watchdog.py", "cgb.ico",
         "telegram_setup.py", "check_connection.py", "reset_safety.py")
ROOT_FILES = ("main.py", "requirements.txt", "VERSION", "DEELNEMEN.md", "HANDLEIDING.md",
              "INSTALL_OLLAMA.bat")   # AI optioneel: de installatiehulp/waakhond start dit alleen als de deelnemer kiest
SECRET_PATTERNS = (re.compile(rb"\d{6,12}:[A-Za-z0-9_-]{30,}"), re.compile(rb"MT5_PASSWORD=[^\s#]{3,}"),
                   re.compile(rb"TELEGRAM_TOKEN=[^\s#]{10,}"))
LEESMIJ = """CLAUDE GOLD BOT {versie} — gedeeld door de beheerder, NIET COMMERCIEEL

Installeren (3 klikken)
1. Pak deze zip uit naar C:\\Claude-Gold-Bot (precies deze map) en dubbelklik 'Claude Gold Bot.exe'.
   Windows kan waarschuwen ('Windows heeft uw pc beschermd'): klik Meer info -> Toch uitvoeren.
2. MetaTrader 5: klik 'MetaTrader 5 downloaden' (officiele pagina), installeer en open het een keer. De hulp vindt
   MetaTrader zelf. Vul loginnummer, wachtwoord en server van je DEMO-account in en klik 'Test verbinding'.
   Alleen een demo-account (nepgeld) wordt geaccepteerd.
3. Telegram is OPTIONEEL: koppel je eigen bot, of klik 'Later instellen'. Zonder Telegram bedien je de bot met de
   knoppen in de app.
4. AI-trader is OPTIONEEL: 'Installeren (+-5 GB, eenmalig)' of 'Overslaan'.
5. 'Opslaan en starten': de bot start en het dashboard opent vanzelf. Desgewenst start de app automatisch met Windows.

Belangrijk
- De bot handelt automatisch, maar alleen op een DEMO-account. Live handelen is technisch geblokkeerd.
- Dit is GEEN beleggingsadvies. Alle strategieen zijn ONBEWEZEN; verwacht geen winst.
- Standaard risico in dit pakket: 0,25% per trade, max 3 posities, daglimiet 1%, drawdown 3%.
- Je wachtwoorden blijven op je eigen pc (config\\secrets.env). Deel die map nooit.
- Delen met de hoofd-engine staat UIT tot jij het aanzet. Zie DEELNEMEN.md.
- Updates: de beheerder biedt ze aan; jij kiest zelf of je installeert (knop 'Update' in de app).

Meer uitleg
- HANDLEIDING.md: installeren (§0), starten/stoppen, Telegram-commando's, dashboard, oefenarena, veiligheid, wat te doen als...
- DEELNEMEN.md: resultaten (anoniem) delen met de hoofd-engine - alleen als jij dat wilt.
"""


def template_settings(cfg: dict) -> dict:
    t = json.loads(json.dumps(cfg))
    t.setdefault("broker", {})["terminal_path"] = ""
    t["deelnemen"] = {**t.get("deelnemen", {}), "enabled": False,
                      "hub_url": t.get("hub", {}).get("deel_hub_url", ""), "interval_minutes": 15}
    t["hub"] = {"enabled": False}
    t["risk"] = {**t.get("risk", {}), "risk_per_trade_pct": 0.25, "max_open_positions": 3, "max_daily_loss_pct": 1.0,
                 "max_total_drawdown_pct": 3.0, "daglimiet_uit_op_demo": False,
                 "_akkoord_eigenaar": "pakketstandaard (voorzichtig)"}
    t["risk"].pop("_daglimiet_uit_op_demo", None)
    if "btc_signals" in t:
        t["btc_signals"]["enabled"] = False
    # AI-trader standaard UIT: de deelnemer kiest zelf in de installatiehulp (Ollama ±5 GB). Zo geeft een verse
    # installatie zonder Ollama nooit een stroom 'Ollama niet bereikbaar'-meldingen.
    t["ai_trader"] = {**t.get("ai_trader", {}), "enabled": False}
    t.setdefault("dashboard", {})["remote"] = False
    return t


def scan_for_secrets(folder: Path) -> list[str]:
    bad = []
    for p in folder.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(folder).as_posix()
        if p.name == "secrets.env" or p.suffix in (".sqlite", ".lock") or "deelnemer_code" in p.name:
            bad.append(rel)
            continue
        if rel.startswith("python/") or p.suffix in (".exe", ".pyd", ".dll", ".zip", ".ico"):
            continue
        data = p.read_bytes()
        if any(rx.search(data) for rx in SECRET_PATTERNS):
            bad.append(rel)
    return bad


def add_python(dest: Path) -> None:
    """Embeddable Python (zelfde versie als deze Python) + pakketten uit requirements.txt."""
    v = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    url = f"https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"
    tmp = ROOT / "build" / f"python-{v}-embed-amd64.zip"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    if not tmp.exists():
        urllib.request.urlretrieve(url, tmp)
    with zipfile.ZipFile(tmp) as z:
        z.extractall(dest)
    pth = next(dest.glob("python*._pth"))
    lines = [x for x in pth.read_text().splitlines() if x.strip() and not x.startswith("#")]
    pth.write_text("\n".join(lines + ["Lib\\site-packages", "..", "import site"]) + "\n")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--target",
                    str(dest / "Lib" / "site-packages"), "-r", str(ROOT / "requirements.txt")], check=True)


def build(with_python: bool = True, out_dir: Path | None = None) -> dict:
    versie = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    out_dir = out_dir or ROOT / "data" / "releases"
    stage = ROOT / "build" / "pakket" / "Claude-Gold-Bot"
    shutil.rmtree(stage.parent, ignore_errors=True)
    stage.mkdir(parents=True)
    ign = shutil.ignore_patterns("__pycache__", "*.pyc")
    for d in CODE_DIRS:
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, stage / d, ignore=ign)
    for f in DATA_FILES + ROOT_FILES:
        if (ROOT / f).exists():
            (stage / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, stage / f)
    (stage / "tools").mkdir(exist_ok=True)
    for f in TOOLS:
        if (ROOT / "tools" / f).exists():
            shutil.copy2(ROOT / "tools" / f, stage / "tools" / f)
    for d in ("logs", "data/backups", "config"):
        (stage / d).mkdir(parents=True, exist_ok=True)
    cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    (stage / "config" / "settings.json").write_text(json.dumps(template_settings(cfg), indent=2, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
    (stage / "LEESMIJ.txt").write_text(LEESMIJ.format(versie=versie), encoding="utf-8")
    exe = ROOT / "Claude Gold Bot.exe"
    if exe.exists():
        shutil.copy2(exe, stage / exe.name)
    if with_python:
        add_python(stage / "python")
    bad = scan_for_secrets(stage)
    if bad:
        raise SystemExit(f"GEWEIGERD: mogelijk geheim in {bad[:5]}. Pakket niet gemaakt.")
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / f"Claude-Gold-Bot-{versie}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                z.write(p, "Claude-Gold-Bot/" + p.relative_to(stage).as_posix())
    sha = hashlib.sha256(zpath.read_bytes()).hexdigest()
    rel = {"versie": versie, "bestand": zpath.name, "sha256": sha, "grootte_mb": round(zpath.stat().st_size / 1e6, 1),
           "notities": f"Versie {versie}", "met_python": with_python, "exe": exe.exists()}
    (out_dir / f"release-{versie}.json").write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    return rel


if __name__ == "__main__":
    out = ROOT / "data" / "PAKKET_KLAAR"
    try:
        r = build(with_python="--zonder-python" not in sys.argv)
    except BaseException as e:          # ook SystemExit (geheimenscan) als resultaat melden
        if "--klaarbestand" in sys.argv:
            out.write_text(json.dumps({"ok": False, "fout": str(e) or repr(e)}, ensure_ascii=False), encoding="utf-8")
        raise
    if "--klaarbestand" in sys.argv:
        out.write_text(json.dumps({"ok": True, **r}, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))
