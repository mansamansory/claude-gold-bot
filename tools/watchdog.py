"""WAAKHOND — controleert elk kwartier (Windows-taak) of de bot nog leeft. Plaatst nooit orders.

- Bot draait (lockbestand bezet) maar al > 90 min geen enkele logregel → Telegram 'BOT HANGT?' (max 1× per 3 uur).
- Bot draait niet en de laatste START/STOP was een STOP → bewust gestopt → niets doen.
- Bot draait niet zonder STOP-afmelding (crash, Windows-update) → START_BOT.bat starten + Telegram-melding.
  Maximaal 3 herstarts per 6 uur; daarna alleen een melding 'kom kijken'.
- Bot bewust uit (laatste = STOP)? Dan leest de waakhond Telegram: /botaan van het geautoriseerde account → START_BOT.bat.
  Alleen als de bot NIET draait (anders leest de bot zelf Telegram; zo nooit twee lezers tegelijk).
- Na elke start 4 minuten niets doen (START_BOT installeert eerst pakketten; voorkomt dubbel starten).
Installeren: WATCHDOG_INSTALL.bat (Windows-taak elke minuut) · verwijderen: WATCHDOG_REMOVE.bat.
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
ALIVE_HANG_MIN = 10        # de bot werkt data/alive elke 30 s bij; > 10 min stil = vastgelopen lus
MAX_RESTARTS, WINDOW_S = 3, 6 * 3600
START_GUARD_S = 240


def decide(bot_running: bool, last_kind: str | None, last_event_age_min: float | None, state: dict, now_s: float,
           alive_age_min: float | None = None):
    """Pure beslisregel → (actie, toelichting). Acties: 'ok', 'hang_alert', 'restart', 'limit_alert', 'stopped',
    'starting'."""
    if not bot_running and now_s < state.get("starting_until", 0):
        return "starting", "bot wordt net gestart"
    if bot_running:
        if alive_age_min is not None:
            hung, what = alive_age_min > ALIVE_HANG_MIN, f"de hoofdlus al {alive_age_min:.0f} min niet gedraaid"
        else:
            hung = last_event_age_min is not None and last_event_age_min > HANG_MIN
            what = f"al {last_event_age_min or 0:.0f} min geen activiteit in het logboek"
        if hung:
            if now_s - state.get("last_hang_alert", 0) >= HANG_REPEAT_S:
                return "hang_alert", what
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
        tok, chat, _ = secrets()
        if not tok or not chat:
            return
        data = urllib.parse.urlencode({"chat_id": chat, "text": "CLAUDE GOLD BOT\n\n🐕 WAAKHOND\n" + text}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=15).read()
    except Exception as e:  # melding mislukt: alleen loggen
        log(f"Telegram mislukt: {e!r}")


def secrets() -> tuple[str, str, str]:
    from core.config import load_config
    s = load_config()["secrets"]
    chat = str(s.get("TELEGRAM_CHAT_ID", ""))
    return s.get("TELEGRAM_TOKEN", ""), chat, str(s.get("TELEGRAM_USER_ID", "") or chat)


def wants_start(updates: list[dict], chat: str, user: str) -> tuple[bool, int | None, bool]:
    """Pure: (startverzoek?, hoogste update_id, andere berichten van eigenaar?). Alleen het geautoriseerde account telt."""
    start, other, last = False, False, None
    for u in updates:
        last = max(last or 0, u.get("update_id", 0))
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != chat or str(m.get("from", {}).get("id")) != user:
            continue
        cmd = (m.get("text") or "").strip().split(" ")[0].split("@")[0].lower()
        if cmd in ("/botaan", "/start_bot", "/startbot"):
            start = True
        elif cmd:
            other = True
    return start, last, other


def telegram_start_request(state: dict) -> bool:
    """Leest openstaande Telegram-berichten (alleen als de bot bewust uit staat). True = eigenaar vroeg /botaan."""
    try:
        tok, chat, user = secrets()
        if not tok or not chat:
            return False
        q = urllib.parse.urlencode({"timeout": 0, "offset": state.get("tg_offset", 0), "allowed_updates": '["message"]'})
        r = json.loads(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getUpdates?{q}", timeout=15).read())
        start, last, other = wants_start(r.get("result", []), chat, user)
        if last is not None:
            state["tg_offset"] = last + 1
            urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getUpdates?"
                                   + urllib.parse.urlencode({"timeout": 0, "offset": last + 1}), timeout=15).read()
        if other and not start:
            telegram("De bot staat UIT. Stuur /botaan om hem te starten (duurt ±1-2 minuten).")
        return start
    except Exception as e:
        log(f"Telegram lezen mislukt: {e!r}")
        return False


def log(msg: str) -> None:
    (ROOT / "logs").mkdir(exist_ok=True)
    with open(ROOT / "logs" / "watchdog.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {msg}\n")


def start_bot(state: dict, now_s: float) -> None:
    state["starting_until"] = now_s + START_GUARD_S
    if sys.platform == "win32":
        pyw = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / "python" / "pythonw.exe") if p.exists()), ROOT / "python" / "pythonw.exe")
        if pyw.exists():   # onzichtbaar starten (geen cmd-venster); status via Claude Gold Bot.exe of Telegram
            subprocess.Popen([str(pyw), str(ROOT / "main.py")], cwd=str(ROOT), creationflags=0x8 | 0x200 | 0x08000000,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["cmd", "/c", "start", "", str(ROOT / "START_BOT.bat")], cwd=str(ROOT))


def ensure_hub() -> str:
    """Bij de beheerder (settings.json → hub.enabled): houdt de hoofd-engine draaiende (poort 8790)."""
    import socket
    try:
        cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    if not cfg.get("hub", {}).get("enabled"):
        return ""
    try:
        with socket.create_connection(("127.0.0.1", 8790), timeout=0.5):
            return "ok"
    except OSError:
        pass
    pyw = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / "python" / "pythonw.exe") if p.exists()), ROOT / "python" / "pythonw.exe")
    if sys.platform == "win32" and pyw.exists():
        subprocess.Popen([str(pyw), str(ROOT / "tools" / "hub.py")], cwd=str(ROOT), creationflags=0x8 | 0x200 | 0x08000000,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log("hoofd-engine (hub) gestart")
        return "gestart"
    return ""


def restart_dashboard_flag() -> str:
    """Eenmalig (bestand data/DASHBOARD_HERSTART, gezet bij een uitrol): stopt het dashboardproces dat op de
    dashboardpoort luistert; ensure_dashboard() start het daarna meteen opnieuw met de nieuwe code."""
    flag = ROOT / "data" / "DASHBOARD_HERSTART"
    if not flag.exists() or sys.platform != "win32":
        return ""
    flag.unlink()
    try:
        cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
        port = int(cfg.get("dashboard", {}).get("port", 8765))
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=20,
                             creationflags=0x08000000).stdout
        pids = {ln.split()[-1] for ln in out.splitlines()
                if "LISTENING" in ln and (f":{port} " in ln or ln.split()[1].endswith(f":{port}"))}
        for pid in pids:
            if pid.isdigit() and pid != "0":
                subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True, timeout=20, creationflags=0x08000000)
        log(f"dashboard herstart na uitrol (gestopt: {', '.join(sorted(pids)) or 'niets'})")
        time.sleep(2)
        return "herstart"
    except Exception as e:
        log(f"dashboard herstart mislukt: {e!r}")
        return "fout"


def ensure_dashboard() -> str:
    """Reserve naast de app: houdt het dashboard draaiende (poort uit settings.json, standaard 8765).
    Uitvoer/fouten naar logs/dashboard.log, zodat een mislukte start zichtbaar is."""
    import socket
    try:
        cfg = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    port = int(cfg.get("dashboard", {}).get("port", 8765))
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return "ok"
    except OSError:
        pass
    pyw = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / "python" / "pythonw.exe") if p.exists()), ROOT / "python" / "pythonw.exe")
    if sys.platform == "win32" and pyw.exists():
        lf = ROOT / "logs" / "dashboard.log"
        if lf.exists() and lf.stat().st_size > 1_000_000:
            lf.unlink()
        with open(lf, "a", encoding="utf-8") as out:
            out.write(f"\n--- start door waakhond {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            out.flush()
            subprocess.Popen([str(pyw), str(ROOT / "tools" / "dashboard.py"), "--geen-browser"], cwd=str(ROOT),
                             creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT)
        log("dashboard was uit → gestart")
        return "gestart"
    return ""


def build_package() -> str:
    """Eenmalig (bestand data/BUILD_PAKKET): bouwt het deelpakket op de ACHTERGROND (de waakhond blijft gewoon werken).
    Klaar-melding via data/PAKKET_KLAAR → Telegram. Start pas als er geen .exe-bouw bezig is."""
    flag, done = ROOT / "data" / "BUILD_PAKKET", ROOT / "data" / "PAKKET_KLAAR"
    if done.exists():
        try:
            rel = json.loads(done.read_text(encoding="utf-8"))
            msg = (f"📦 Deelpakket {rel['versie']} gebouwd ({rel['grootte_mb']} MB, Python meegeleverd: "
                   f"{'ja' if rel.get('met_python') else 'nee'}). Staat in data\\releases. Aanbieden: /publiceer"
                   if rel.get("ok", True) and "versie" in rel else f"⚠️ Deelpakket bouwen mislukt: {rel.get('fout', '?')[:300]}")
        except Exception as e:
            msg = f"⚠️ Deelpakket: resultaat onleesbaar ({e!r})"
        done.unlink()
        log(msg.replace("\n", " "))
        telegram(msg)
        return msg
    busy = any((ROOT / "data" / f).exists() for f in ("BUILD_EXE", "BUILD_BEZIG", "BUILD_KLAAR"))
    if not flag.exists() or busy:
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / "make_package.py"), "--klaarbestand"], cwd=str(ROOT),
                         creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("bouwen deelpakket gestart (achtergrond)")
    return "gestart"


def install_ollama() -> str:
    """Eenmalig (bestand data/OLLAMA_INSTALL, op verzoek eigenaar 14-12-2026): installeert Ollama (gratis lokale AI)
    op de achtergrond via INSTALL_OLLAMA.bat (winget). Resultaat via data/OLLAMA_KLAAR → Telegram. Het model zelf
    downloadt de bot daarna (AI-trader)."""
    flag, done = ROOT / "data" / "OLLAMA_INSTALL", ROOT / "data" / "OLLAMA_KLAAR"
    if done.exists():
        res = done.read_text(encoding="utf-8", errors="replace").strip()
        done.unlink()
        msg = ("✅ Ollama (gratis lokale AI) is geïnstalleerd. De bot downloadt nu zelf het model; je krijgt een "
               "bericht als het klaarstaat." if res.startswith("OK") else f"⚠️ Ollama installeren mislukt: {res[:200]}")
        log(msg)
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", str(ROOT / "INSTALL_OLLAMA.bat")], cwd=str(ROOT), creationflags=0x08000000,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("Ollama-installatie gestart (achtergrond)")
    return "gestart"


def opruimen() -> str:
    """Eenmalig (bestand data/OPRUIMEN, eigenaar 16-12-2026 23:14): overbodige bestanden naar de prullenbak
    (tools/opruimen.py). Resultaat data/OPRUIMEN_KLAAR → Telegram."""
    flag, done = ROOT / "data" / "OPRUIMEN", ROOT / "data" / "OPRUIMEN_KLAAR"
    if done.exists():
        try:
            r = json.loads(done.read_text(encoding="utf-8"))
        except Exception as e:
            r = {"ok": False, "code": repr(e)}
        done.unlink()
        msg = (f"🧹 Opgeruimd: {r.get('aantal')} bestanden/mappen ({r.get('mb')} MB) naar de prullenbak. Ruimte komt vrij "
               "zodra je de prullenbak leegt; terugzetten kan via de prullenbak." if r.get("ok") else
               f"⚠️ Opruimen niet helemaal gelukt (code {r.get('code')}): {r.get('niet_gelukt')}")
        log(msg)
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / "opruimen.py")], cwd=str(ROOT),
                         creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("opruimen gestart (achtergrond)")
    return "gestart"


def export_cobalt() -> str:
    """Eenmalig (bestand data/EXPORT_COBALT, opdracht eigenaar 20-12-2026 13:34): cobalt-data ophalen (broker-symbool +
    IMF-maandprijzen + koper/nikkel). Alleen lezen. Resultaat data/COBALT_KLAAR → Telegram."""
    flag, done = ROOT / "data" / "EXPORT_COBALT", ROOT / "data" / "COBALT_KLAAR"
    arg = flag.read_text(encoding="utf-8", errors="replace").strip() if flag.exists() else ""
    if done.exists():
        try:
            r = json.loads(done.read_text(encoding="utf-8"))
        except Exception as e:
            r = {"ok": False, "fout": repr(e)}
        done.unlink()
        msg = ("🔵 Cobalt-data: " + ("binnen" if r.get("ok") else "deels/niet binnen") + f" · broker-symbool: "
               f"{r.get('broker_cobalt') or 'geen'}")
        log(msg + " " + json.dumps(r, ensure_ascii=False)[:600])
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / ("export_fomc.py" if arg == "fomc" else "export_cobalt.py"))] + ([arg] if arg in ("cny", "metalen") else []), cwd=str(ROOT),
                         creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("cobalt-data ophalen gestart (achtergrond)")
    return "gestart"


def kantoor2_snapshot() -> str:
    """KANTOOR 2 (eigenaar 21-12): elke minuut een momentopname van de FTMO-terminal (alleen lezen) voor het dashboard.
    Alleen als de FTMO-terminal geïnstalleerd is en de vorige opname ouder is dan 45 s."""
    term = Path(r"C:\MT5-ReadOnly\terminal64.exe")
    snap = ROOT / "data" / "k2" / "snapshot.json"
    if sys.platform != "win32" or not term.exists():
        return ""
    if snap.exists() and time.time() - snap.stat().st_mtime < 45:
        return ""
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if not py:
        return ""
    subprocess.Popen([str(py), str(ROOT / "tools" / "kantoor2_monitor.py")], cwd=str(ROOT),
                     creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "gestart"


def ensure_k2_bewaker() -> str:
    """KANTOOR 2-tak van de engine (eigenaar 21-12 11:41): houdt tools/kantoor2_bewaker.py draaiende (bewaken, geen
    eigen trades). Start als de hartslag ouder is dan 90 s; het lockbestand voorkomt een tweede exemplaar."""
    term = Path(r"C:\MT5-ReadOnly\terminal64.exe")
    hb = ROOT / "data" / "k2" / "bewaker_alive"
    if sys.platform != "win32" or not term.exists():
        return ""
    try:
        if not json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8")).get("kantoor2", {}).get("enabled", True):
            return ""
    except Exception:
        return ""
    if hb.exists() and time.time() - hb.stat().st_mtime < 90:
        return "ok"
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if not py:
        return ""
    subprocess.Popen([str(py), str(ROOT / "tools" / "kantoor2_bewaker.py")], cwd=str(ROOT),
                     creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("K2-tak (kantoor2_bewaker) was uit → gestart")
    return "gestart"


def ensure_k3_lezer() -> str:
    """KANTOOR 3 (LIVE Fusion Markets, eigenaar 21-12 12:20): ALLEEN LEZEN. Houdt tools/kantoor3_lezer.py draaiende."""
    term = Path(r"C:\Program Files\Fusion Markets MetaTrader 5\terminal64.exe")
    hb = ROOT / "data" / "k3" / "lezer_alive"
    if sys.platform != "win32" or not term.exists():
        return ""
    if hb.exists() and time.time() - hb.stat().st_mtime < 90:
        return "ok"
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if not py:
        return ""
    subprocess.Popen([str(py), str(ROOT / "tools" / "kantoor3_lezer.py")], cwd=str(ROOT),
                     creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("K3-lezer (alleen lezen) was uit → gestart")
    return "gestart"


def export_histdata() -> str:
    """Eenmalig (bestand data/EXPORT_HISTDATA, eigenaar 16-12-2026 'vind andere wegen'): EURUSD-minuutdata 2003-2024
    via HistData.com (tweede gratis bron; Dukascopy ging te traag). Achtergrond; resultaat data/HISTDATA_KLAAR."""
    flag, done = ROOT / "data" / "EXPORT_HISTDATA", ROOT / "data" / "HISTDATA_KLAAR"
    if done.exists():
        res = done.read_text(encoding="utf-8", errors="replace").strip()
        done.unlink()
        msg = ("💵 EURUSD-minuutdata (HistData) " + ("compleet binnen" if res.startswith("OK") else "deels binnen")
               + f": {res[:600]}")
        log(msg)
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / "export_histdata.py")], cwd=str(ROOT),
                         creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("EURUSD via HistData downloaden gestart (achtergrond)")
    return "gestart"


def export_dollar() -> str:
    """Eenmalig (bestand data/EXPORT_DOLLAR, besluit eigenaar 15-12-2026 'dollar-data koppelen'): downloadt gratis
    EURUSD-minuutdata 2003-nu (Dukascopy, geen account) op de ACHTERGROND. Raakt de bot niet aan; kan uren duren en
    gaat na onderbreking verder. Klaar → data/DOLLAR_KLAAR → Telegram."""
    flag, done = ROOT / "data" / "EXPORT_DOLLAR", ROOT / "data" / "DOLLAR_KLAAR"
    if done.exists():
        res = done.read_text(encoding="utf-8", errors="replace").strip()
        done.unlink()
        msg = ("💵 Dollar-data (EURUSD 2003-nu) is binnen. Claude kan de vooraf vastgelegde toets 'goud volgt de "
               "dollar' nu draaien." if res.startswith("OK") else f"⚠️ Dollar-data downloaden onderbroken: {res[:200]}. "
               "Opnieuw starten gaat verder waar het was.")
        log(msg)
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / "export_dukascopy.py"), "EURUSD", "--van", "2003",
                          "--klaarbestand", "DOLLAR_KLAAR"], cwd=str(ROOT), creationflags=0x8 | 0x200 | 0x08000000,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("dollar-data downloaden gestart (achtergrond)")
    return "gestart"


def install_tailscale() -> str:
    """Eenmalig (bestand data/TAILSCALE_INSTALL, akkoord eigenaar 14-12-2026 20:49): installeert Tailscale via
    INSTALL_TAILSCALE.bat (winget) zodat het dashboard veilig op de telefoon werkt. Resultaat via data/TAILSCALE_KLAAR."""
    flag, done = ROOT / "data" / "TAILSCALE_INSTALL", ROOT / "data" / "TAILSCALE_KLAAR"
    if done.exists():
        res = done.read_text(encoding="utf-8", errors="replace").strip()
        done.unlink()
        msg = ("✅ Tailscale is geïnstalleerd. Log nu in: klik op het Tailscale-icoon naast de klok → Log in (opent je "
               "browser). Zet daarna de Tailscale-app op je telefoon en log in met hetzelfde account."
               if res.startswith("OK") else f"⚠️ Tailscale installeren mislukt: {res[:220]}")
        log(msg)
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", str(ROOT / "INSTALL_TAILSCALE.bat")], cwd=str(ROOT), creationflags=0x08000000,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("Tailscale-installatie gestart (achtergrond)")
    telegram("🔧 Tailscale wordt geïnstalleerd. Vraagt Windows om toestemming (blauw/geel venster)? Kies Ja.")
    return "gestart"


def push_setup() -> str:
    """Eenmalig (bestand data/PUSH_SETUP, opdracht eigenaar 16-12-2026 18:19): meldingen op het vergrendelde scherm van
    de iPhone voorbereiden (cryptography + Tailscale Serve https). Op de achtergrond via tools/push_setup.py."""
    flag, done = ROOT / "data" / "PUSH_SETUP", ROOT / "data" / "PUSH_SETUP_KLAAR"
    if done.exists():
        try:
            r = json.loads(done.read_text(encoding="utf-8"))
        except Exception as e:
            r = {"ok": False, "serve": f"resultaat onleesbaar {e!r}"}
        done.unlink()
        if r.get("ok"):
            msg = (f"✅ Meldingen op je vergrendelde scherm: de pc is klaar.\nOpen op je iPhone in Safari: {r['url']}\n"
                   "Log in → Deel-knop → 'Zet op beginscherm'. Open de app vanaf dát nieuwe icoon → 🔔 Meldingen aanzetten → Sta toe → Test.")
        else:
            msg = (f"⚠️ Meldingen vergrendeld scherm: nog niet klaar.\ncryptography: {r.get('cryptography')}\n"
                   f"Tailscale: {str(r.get('serve'))[:400]}")
        log(msg.replace("\n", " | "))
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    flag.unlink()
    py = next((p for p in (ROOT / ".venv" / "Scripts" / "pythonw.exe", ROOT / ".venv" / "Scripts" / "python.exe")
               if p.exists()), None)
    if sys.platform == "win32" and py:
        subprocess.Popen([str(py), str(ROOT / "tools" / "push_setup.py")], cwd=str(ROOT),
                         creationflags=0x8 | 0x200 | 0x08000000, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("push-voorbereiding gestart (achtergrond)")
    return "gestart"


def app_open() -> bool:
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Claude Gold Bot.exe"], capture_output=True, text=True,
                             timeout=20, creationflags=0x08000000).stdout
    except Exception:
        return False
    return "Claude Gold Bot.exe" in out


def build_exe() -> str:
    """Eenmalig (bestand data/BUILD_EXE, op verzoek eigenaar): bouwt 'Claude Gold Bot.exe' op de achtergrond.
    Klaar-melding via data/BUILD_KLAAR (wordt de volgende minuut via Telegram gemeld)."""
    flag, done = ROOT / "data" / "BUILD_EXE", ROOT / "data" / "BUILD_KLAAR"
    if done.exists():
        res = done.read_text(encoding="utf-8", errors="replace").strip()
        done.unlink()
        ok = res.startswith("OK")
        msg = ("✅ 'Claude Gold Bot.exe' is gebouwd en staat in C:\\Claude-Gold-Bot en als snelkoppeling op je bureaublad."
               if ok else f"⚠️ Bouwen van de .exe mislukt: {res[:300]}\nZie logs\\build_exe.log")
        log(msg.replace("\n", " "))
        telegram(msg)
        return msg
    if not flag.exists():
        return ""
    if app_open():
        if not (ROOT / "data" / "BUILD_WACHT").exists():
            (ROOT / "data" / "BUILD_WACHT").touch()
            telegram("🔧 Nieuwe 'Claude Gold Bot.exe' staat klaar om te bouwen. Sluit de app één keer (rechtsklik het "
                     "icoon naast de klok → App afsluiten); daarna bouwt de waakhond hem vanzelf.")
            log("bouwen .exe wacht tot de app gesloten is")
        return "wacht"
    (ROOT / "data" / "BUILD_WACHT").unlink(missing_ok=True)
    flag.unlink()
    (ROOT / "data" / "BUILD_BEZIG").touch()          # BUILD_EXE.bat haalt dit weg als hij klaar is
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", str(ROOT / "BUILD_EXE.bat"), "auto"], cwd=str(ROOT), creationflags=0x08000000,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("bouwen .exe gestart (BUILD_EXE.bat)")
    return "gestart"


POWER_CMDS = (["powercfg", "/change", "standby-timeout-ac", "0"], ["powercfg", "/change", "hibernate-timeout-ac", "0"],
              ["powercfg", "/change", "standby-timeout-dc", "0"], ["powercfg", "/change", "hibernate-timeout-dc", "0"])


def power_never(run=subprocess.run) -> str:
    """Eenmalige opdracht van de eigenaar (bestand data/POWER_NOOIT): slaapstand en sluimerstand op 'nooit'."""
    flag = ROOT / "data" / "POWER_NOOIT"
    if not flag.exists():
        return ""
    flag.unlink()
    out = []
    for cmd in POWER_CMDS:
        try:
            r = run(cmd, capture_output=True, text=True, timeout=20)
            out.append(f"{' '.join(cmd[2:])}: {'OK' if r.returncode == 0 else 'FOUT ' + (r.stderr or r.stdout).strip()[:80]}")
        except Exception as e:
            out.append(f"{' '.join(cmd[2:])}: FOUT {e!r}"[:100])
    msg = "Slaapstand/sluimerstand op NOOIT gezet:\n" + "\n".join(out)
    log(msg.replace("\n", " | "))
    telegram(msg)
    return msg


def herstart_flag() -> bool:
    """Eenmalig: bestand data/HERSTART (gezet bij een uitrol) → bot weer starten na de bewuste STOP."""
    flag = ROOT / "data" / "HERSTART"
    if not flag.exists():
        return False
    flag.unlink()
    return True


def main() -> int:
    if sys.platform == "win32":
        power_never()
        build_exe()
        ensure_hub()
        restart_dashboard_flag()
        ensure_dashboard()
        build_package()       # wacht vanzelf tot een eventuele .exe-bouw klaar is
        install_ollama()
        install_tailscale()
        push_setup()
        export_dollar()
        export_histdata()
        export_cobalt()
        ensure_k2_bewaker()
        ensure_k3_lezer()
        kantoor2_snapshot()   # reserve: alleen als de K2-tak geen verse momentopname schrijft
        opruimen()
    sp = ROOT / "data" / "watchdog_state.json"
    state = json.loads(sp.read_text()) if sp.exists() else {}
    now_s = time.time()
    running = bot_running()
    kind, age = (None, None)
    try:
        kind, age = last_activity()
    except Exception as e:
        log(f"database niet leesbaar: {e!r}")
    alive = ROOT / "data" / "alive"
    alive_age = (now_s - alive.stat().st_mtime) / 60 if alive.exists() else None
    action, why = decide(running, kind, age, state, now_s, alive_age)
    if action not in ("ok", "stopped", "starting"):   # elke minuut: alleen bijzonderheden loggen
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
        start_bot(state, now_s)
        telegram("De bot draaide niet en had zich niet afgemeld (crash, update of stroom). Ik heb hem opnieuw gestart.")
    elif action == "stopped" and herstart_flag():
        start_bot(state, now_s)
        log("gestart na uitrol (bestand data/HERSTART)")
        telegram("🔄 Update geïnstalleerd: de bot wordt opnieuw gestart. Over ±1-2 minuten komt 'Bot GESTART'.")
    elif action == "stopped" and telegram_start_request(state):
        start_bot(state, now_s)
        log("gestart op verzoek via Telegram (/botaan)")
        telegram("▶️ /botaan ontvangen: de bot wordt gestart. Over ±1-2 minuten komt de melding 'Bot GESTART'.")
    sp.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main())
