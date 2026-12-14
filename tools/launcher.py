"""Claude Gold Bot — bedieningsvenster (wordt 'Claude Gold Bot.exe' via BUILD_EXE.bat).

Eén dubbelklik: start de bot en het dashboard ONZICHTBAAR (geen zwarte cmd-vensters) en toont de status.
Het venster sluiten laat bot en dashboard gewoon doordraaien. Alleen stdlib (tkinter).
De .exe is alleen een starter: de botcode zelf blijft in de map staan, dus updates hebben geen nieuwe .exe nodig.
Veiligheid: dit venster plaatst geen orders en wijzigt geen instellingen; stoppen gaat via het STOP-bestand
(nette afmelding, open posities houden hun SL/TP bij de broker).
"""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
def python_exe(root: Path = ROOT, windowed: bool = True) -> Path | None:
    """De Python van de bot: .venv bij de beheerder, of de meegeleverde map python\\ in het deelpakket."""
    name = "pythonw.exe" if windowed else "python.exe"
    for p in (root / ".venv" / "Scripts" / name, root / "python" / name):
        if p.exists():
            return p
    return None


PYW = python_exe() or ROOT / ".venv" / "Scripts" / "pythonw.exe"
DETACHED, NEW_GROUP, NO_WINDOW, BREAKAWAY = 0x8, 0x200, 0x08000000, 0x01000000


def port() -> int:
    try:
        return int(json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
                   .get("dashboard", {}).get("port", 8765))
    except Exception:
        return 8765


def bot_running() -> bool:
    """Zelfde controle als de waakhond: is het lockbestand bezet?"""
    p = ROOT / "data" / "bot.lock"
    if not p.exists():
        return False
    try:
        import msvcrt
    except ImportError:
        return False
    try:
        with open(p, "a+") as fh:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 64)
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 64)
        return False
    except OSError:
        return True


def settings() -> dict:
    try:
        return json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def hub_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 8790), timeout=0.5):
            return True
    except OSError:
        return False


def start_hub() -> str:
    """Alleen bij de beheerder (settings.json → hub.enabled): hoofd-engine onzichtbaar starten."""
    if not settings().get("hub", {}).get("enabled") or hub_running():
        return ""
    return spawn([str(ROOT / "tools" / "hub.py")]) or "Hoofd-engine gestart."


def dashboard_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port()), timeout=0.5):
            return True
    except OSError:
        return False


def spawn(args: list[str], logfile: Path | None = None) -> str:
    """Start een Python-programma uit de botmap zonder venster, los van dit venster.
    logfile: uitvoer + foutmeldingen daarheen (zodat een mislukte start zichtbaar is in plaats van stil te falen)."""
    exe = PYW if PYW.exists() else Path(sys.executable)
    if not exe.exists():
        return f"Python niet gevonden ({PYW}). Draai eerst INSTALL.bat."
    out = subprocess.DEVNULL
    if logfile is not None:
        try:
            logfile.parent.mkdir(parents=True, exist_ok=True)
            if logfile.exists() and logfile.stat().st_size > 1_000_000:
                logfile.unlink()
            out = open(logfile, "a", encoding="utf-8")
            out.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            out.flush()
        except OSError:
            out = subprocess.DEVNULL
    try:
        for flags in (DETACHED | NEW_GROUP | NO_WINDOW | BREAKAWAY, DETACHED | NEW_GROUP | NO_WINDOW):
            try:
                subprocess.Popen([str(exe), *args], cwd=str(ROOT), creationflags=flags if os.name == "nt" else 0,
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT if out is not
                                 subprocess.DEVNULL else subprocess.DEVNULL, close_fds=True)
                return ""
            except OSError:
                continue
        return "Starten mislukt."
    finally:
        if out is not subprocess.DEVNULL:
            out.close()


DASH_LOG = ROOT / "logs" / "dashboard.log"


def dashboard_error_tail(n: int = 12) -> str:
    try:
        return "\n".join(DASH_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def start_bot() -> str:
    return "Bot draait al." if bot_running() else (spawn([str(ROOT / "main.py")]) or "Bot wordt gestart…")


def stop_bot() -> str:
    if not bot_running():
        return "Bot staat al uit."
    (ROOT / "data" / "STOP").touch()
    return "Bot stopt binnen ±1 minuut (nette afmelding). Posities houden hun SL/TP."


def start_dashboard(open_browser: bool = True) -> str:
    msg = ""
    if not dashboard_running():
        msg = spawn([str(ROOT / "tools" / "dashboard.py"), "--geen-browser"], DASH_LOG) or "Dashboard wordt gestart…"
        for _ in range(30):
            if dashboard_running():
                break
            time.sleep(0.3)
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{port()}")
    return msg


def status() -> dict:
    alive = ROOT / "data" / "alive"
    s = {"bot": bot_running(), "dashboard": dashboard_running(), "hub": hub_running(), "waakhond": "niet geïnstalleerd",
         "lus_s": round(time.time() - alive.stat().st_mtime) if alive.exists() else None,
         "modus": "—", "laatste": "—", "markt": "—"}
    wd = ROOT / "data" / "watchdog_state.json"
    if wd.exists():
        age = (time.time() - wd.stat().st_mtime) / 60
        s["waakhond"] = "actief" if age < 3 else f"stil ({age:.0f} min)"
    db = ROOT / "data" / "bot.sqlite"
    if db.exists():
        try:
            c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
            r = c.execute("SELECT message FROM events WHERE kind='START' ORDER BY id DESC LIMIT 1").fetchone()
            if r and "mode=" in r[0]:
                s["modus"] = r[0].split("mode=")[1].split()[0]
            r = c.execute("SELECT message FROM events WHERE kind='STATUS' ORDER BY id DESC LIMIT 1").fetchone()
            if r:
                s["markt"] = r[0].split("->")[-1]
            r = c.execute("SELECT ts_utc, action FROM signals WHERE action IN ('BUY','SELL') ORDER BY id DESC LIMIT 1").fetchone()
            if r:
                s["laatste"] = f"{r[1]} {r[0][:16].replace('T', ' ')} UTC"
            c.close()
        except Exception as e:
            s["laatste"] = f"database bezet ({type(e).__name__})"
    return s


def log_tail(n: int = 8) -> str:
    p = ROOT / "logs" / "bot.log"
    try:
        with open(p, "rb") as fh:
            fh.seek(max(0, p.stat().st_size - 6000))
            lines = fh.read().decode("utf-8", "replace").splitlines()[-n:]
        return "\n".join(x[:140] for x in lines)
    except Exception:
        return "Nog geen logboek."


def gui() -> None:
    import tkinter as tk
    from tkinter import messagebox

    BG, PANEL, TXT, MUT, UP, DN, ACC = "#0e1014", "#161a20", "#e8e9eb", "#8b929c", "#16b34a", "#e0484a", "#d4a72c"
    root = tk.Tk()
    root.title("Claude Gold Bot")
    root.configure(bg=BG)
    root.geometry("560x520")
    root.minsize(520, 480)
    ico = ROOT / "tools" / "cgb.ico"
    if ico.exists():
        try:
            root.iconbitmap(str(ico))
        except Exception:
            pass
    tk.Label(root, text="Claude Gold Bot", bg=BG, fg=ACC, font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=18, pady=(14, 0))
    tk.Label(root, text="XAUUSD · Pepperstone DEMO · venster sluiten = bot blijft draaien", bg=BG, fg=MUT,
             font=("Segoe UI", 9)).pack(anchor="w", padx=18)
    card = tk.Frame(root, bg=PANEL, highlightbackground="#262c35", highlightthickness=1)
    card.pack(fill="x", padx=18, pady=12)
    rows = {}
    for i, (k, label) in enumerate((("bot", "Bot"), ("dashboard", "Dashboard"), ("waakhond", "Waakhond"),
                                    ("modus", "Modus"), ("markt", "Markt"), ("laatste", "Laatste signaal"))):
        tk.Label(card, text=label, bg=PANEL, fg=MUT, font=("Segoe UI", 10)).grid(row=i, column=0, sticky="w", padx=14, pady=4)
        v = tk.Label(card, text="…", bg=PANEL, fg=TXT, font=("Segoe UI", 10, "bold"))
        v.grid(row=i, column=1, sticky="w", padx=8)
        rows[k] = v
    btns = tk.Frame(root, bg=BG)
    btns.pack(fill="x", padx=18)
    msg = tk.Label(root, text="", bg=BG, fg=ACC, font=("Segoe UI", 9), anchor="w", justify="left")
    msg.pack(fill="x", padx=18, pady=(8, 0))

    def say(t):
        msg.config(text=t or "")

    def b(text, cmd, col=0):
        w = tk.Button(btns, text=text, command=cmd, bg="#1b2028", fg=TXT, activebackground="#262c35",
                      activeforeground=TXT, relief="flat", font=("Segoe UI", 10), padx=10, pady=6, cursor="hand2")
        w.grid(row=0, column=col, padx=(0, 8), sticky="we")
        return w

    btn_bot = b("Bot starten", lambda: None, 0)

    def toggle_bot():
        if bot_running():
            if messagebox.askyesno("Bot stoppen", "De bot stoppen? Open posities houden hun SL/TP bij de broker.\n"
                                   "Weer aanzetten: hier, of /botaan in Telegram."):
                say(stop_bot())
        else:
            say(start_bot())
    btn_bot.config(command=toggle_bot)
    b("Dashboard openen", lambda: say(start_dashboard(True)), 1)
    b("Logboek", lambda: os.startfile(str(ROOT / "logs" / "bot.log")) if os.name == "nt" else None, 2)
    b("Botmap", lambda: os.startfile(str(ROOT)) if os.name == "nt" else None, 3)
    tk.Label(root, text="Laatste regels uit het logboek", bg=BG, fg=MUT, font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(10, 2))
    logbox = tk.Text(root, height=9, bg=PANEL, fg=MUT, relief="flat", font=("Consolas", 8), wrap="none")
    logbox.pack(fill="both", expand=True, padx=18, pady=(0, 14))

    def refresh():
        s = status()
        hapert = s["bot"] and s.get("lus_s") is not None and s["lus_s"] > 120
        rows["bot"].config(text=("HAPERT (lus staat stil)" if hapert else "draait") if s["bot"] else "UIT",
                           fg=DN if hapert or not s["bot"] else UP)
        rows["dashboard"].config(text="draait" if s["dashboard"] else "uit", fg=UP if s["dashboard"] else MUT)
        rows["waakhond"].config(text=s["waakhond"], fg=UP if s["waakhond"] == "actief" else ACC)
        for k in ("modus", "markt", "laatste"):
            rows[k].config(text=s[k])
        btn_bot.config(text="Bot stoppen" if s["bot"] else "Bot starten")
        logbox.config(state="normal")
        logbox.delete("1.0", "end")
        logbox.insert("end", log_tail())
        logbox.config(state="disabled")
        root.after(3000, refresh)

    def autostart():
        out = [start_bot(), start_hub()]
        if not dashboard_running():
            out.append(start_dashboard(False))
        say(" ".join(x for x in out if x))
    root.after(200, autostart)
    root.after(400, refresh)
    root.mainloop()


if __name__ == "__main__":
    if "--status" in sys.argv:
        print(json.dumps(status(), ensure_ascii=False))
    else:
        gui()
