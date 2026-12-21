"""Claude Gold Bot — Windows-app (wordt 'Claude Gold Bot.exe' via BUILD_EXE.bat).

- Eigen venster met het dashboard erin (pywebview / WebView2), plus bedieningsknoppen die ALLEEN in dit venster
  bestaan (bot aan/uit, logboek, botmap). Via de browser of de telefoon blijft het dashboard alleen-lezen.
- Icoon naast de klok (pystray): venster sluiten = naar de achtergrond; menu met bot aan/uit, dashboard, afsluiten.
- Windows-meldingen bij nieuwe trades, gesloten trades en trendomslagen.
- Ontbreekt WebView2 of pywebview, dan valt de app terug op het eenvoudige statusvenster (launcher.gui).
Veilig: de app plaatst geen orders en wijzigt geen instellingen. Stoppen = STOP-bestand (nette afmelding).
Afsluiten van de app laat bot en dashboard doordraaien.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import threading
import time
import webbrowser

try:
    from tools import launcher as L
except ImportError:            # in de .exe staat launcher naast app
    import launcher as L       # type: ignore

try:
    APP_VERSION = (L.ROOT / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    APP_VERSION = "1.2.0"


def open_settings() -> str:
    """Start de installatiehulp in een eigen proces (de app blijft open)."""
    import subprocess
    args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(L.ROOT / "tools" / "app.py")]
    subprocess.Popen(args + ["--instellingen"], cwd=str(L.ROOT))
    return "Installatiehulp geopend."


class Api:
    """Wordt in het app-venster als window.pywebview.api aangeboden (alleen lokaal)."""

    def status(self) -> dict:
        s = L.status()
        s["versie"] = APP_VERSION
        return s

    _keeper = None          # privé: pywebview biedt alleen openbare namen aan de pagina aan

    def dashboard_opnieuw(self) -> str:
        if self._keeper is not None:
            self._keeper.retry.set()
        return "Dashboard wordt opnieuw gestart…"

    def bot_start(self) -> str:
        return L.start_bot()

    def bot_stop(self) -> str:
        return L.stop_bot()

    def open_log(self) -> str:
        if os.name == "nt":
            os.startfile(str(L.ROOT / "logs" / "bot.log"))
        return ""

    def open_folder(self) -> str:
        if os.name == "nt":
            os.startfile(str(L.ROOT))
        return ""

    def open_settings(self) -> str:
        return open_settings()

    def update_check(self) -> dict:
        return _upd().check(L.ROOT)

    def update_install(self) -> str:
        """Alleen na klik van de gebruiker: bot netjes stoppen, update installeren, bot weer starten."""
        u = _upd()
        rel = u.check(L.ROOT)
        if not rel.get("beschikbaar"):
            return rel.get("fout") or "Je hebt al de nieuwste versie."
        if L.bot_running():
            L.stop_bot()
            for _ in range(120):
                if not L.bot_running():
                    break
                time.sleep(1)
        try:
            msg = u.download_and_install(L.ROOT, rel)
        except Exception as e:
            msg = f"❌ Update mislukt ({type(e).__name__}). Er is niets kapot gegaan; probeer later opnieuw."
        L.start_bot()
        return msg + " Start de app opnieuw om ook het venster bij te werken."

    def open_browser(self) -> str:
        webbrowser.open(f"http://127.0.0.1:{L.port()}")
        return ""


def _upd():
    try:
        from tools import updater
    except ImportError:
        import updater                        # type: ignore
    return updater


class Notifier:
    """Leest de botdatabase (alleen lezen) en geeft Windows-meldingen bij nieuwe gebeurtenissen."""

    QUERIES = {
        "order": ("SELECT rowid, side, volume, price, status FROM orders WHERE rowid > ? ORDER BY rowid",
                  lambda r: (f"Order {r[4]}", f"{r[1]} {r[2]} @ {r[3] or 0:.2f}")),
        "trade": ("SELECT rowid, side, volume, price_open, price_close, profit, close_reason FROM trades WHERE rowid > ? "
                  "ORDER BY rowid", lambda r: ("Trade gesloten", f"{r[1]} {r[2]} · {r[3]:.2f} → {r[4]:.2f} · "
                                                                  f"{(r[5] or 0):+.2f} ({r[6]})")),
        "omslag": ("SELECT id, message FROM events WHERE kind='REGIME_OMSLAG' AND id > ? ORDER BY id",
                   lambda r: ("Trendomslag", r[1])),
        "probleem": ("SELECT id, kind, message FROM events WHERE level IN ('ERROR','CRITICAL') AND id > ? ORDER BY id",
                     lambda r: ("Probleem", f"{r[1]}: {r[2][:120]}")),
    }

    def __init__(self, notify):
        self.notify = notify
        self.marks: dict[str, int] = {}
        self._first = True

    def poll(self) -> list[tuple[str, str]]:
        db = L.ROOT / "data" / "bot.sqlite"
        out = []
        if not db.exists():
            return out
        try:
            c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
            for k, (q, fmt) in self.QUERIES.items():
                try:
                    rows = c.execute(q, (self.marks.get(k, -1),)).fetchall()
                except sqlite3.Error:
                    continue
                if rows:
                    self.marks[k] = rows[-1][0]
                    if not self._first:                    # bij opstarten: oude gebeurtenissen niet melden
                        out += [fmt(r) for r in rows[-3:]]
            c.close()
        except sqlite3.Error:
            return out
        self._first = False
        for title, msg in out:
            try:
                self.notify(title, msg)
            except Exception:
                pass
        return out

    def run(self, stop: threading.Event, every: float = 10.0) -> None:
        while not stop.is_set():
            self.poll()
            stop.wait(every)


def make_tray(window, stop: threading.Event):
    """Icoon naast de klok. Geeft het pystray-icoon terug, of None als pystray/Pillow ontbreekt."""
    try:
        import pystray
        from PIL import Image
    except Exception:
        return None
    ico = L.ROOT / "tools" / "cgb.ico"
    img = Image.open(ico) if ico.exists() else Image.new("RGB", (64, 64), (212, 167, 44))

    def show(icon=None, item=None):
        if window is not None:
            window.show()
            window.restore()

    def toggle(icon, item):
        msg = L.stop_bot() if L.bot_running() else L.start_bot()
        icon.notify(msg, "Claude Gold Bot")

    def quit_app(icon, item):
        stop.set()
        icon.stop()
        if window is not None:
            window.destroy()

    menu = pystray.Menu(
        pystray.MenuItem("Venster openen", show, default=True),
        pystray.MenuItem(lambda item: "Bot stoppen" if L.bot_running() else "Bot starten", toggle),
        pystray.MenuItem("Dashboard in browser", lambda i, it: L.start_dashboard(True)),
        pystray.MenuItem("Logboek", lambda i, it: Api().open_log()),
        pystray.MenuItem("Instellingen (installatiehulp)", lambda i, it: open_settings()),
        pystray.MenuItem("Op updates controleren", lambda i, it: i.notify(
            (lambda r: f"Versie {r.get('versie')} beschikbaar: klik 'Update' in het venster." if r.get("beschikbaar")
             else r.get("fout") or "Je hebt de nieuwste versie.")(_upd().check(L.ROOT)), "Claude Gold Bot")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("App afsluiten (bot draait door)", quit_app))
    return pystray.Icon("ClaudeGoldBot", img, "Claude Gold Bot", menu)


def wizard() -> None:
    try:
        from tools.setup_wizard import run_wizard
    except ImportError:
        from setup_wizard import run_wizard   # type: ignore
    run_wizard()


def needs_setup() -> bool:
    try:
        from tools import setup_core as S
    except ImportError:
        import setup_core as S                # type: ignore
    return S.needs_setup(L.ROOT)


LOADING_HTML = """<!doctype html><html><body style="background:#0e1014;color:#e6e6e6;font-family:Segoe UI,sans-serif;
display:flex;align-items:center;justify-content:center;height:100vh;margin:0"><div style="text-align:center;max-width:720px">
<div style="font-size:22px;margin-bottom:10px">Claude Gold Bot</div><div style="color:#9aa0a6">%s</div>%s</div></body></html>"""


def _page(msg: str, detail: str = "", retry: bool = False) -> str:
    import html
    extra = ""
    if detail:
        extra += ('<pre style="text-align:left;background:#181b21;padding:12px;border-radius:8px;white-space:pre-wrap;'
                  'font-size:12px;color:#f3a1a1;margin-top:16px">' + html.escape(detail) + "</pre>")
    if retry:
        extra += ('<button onclick="window.pywebview.api.dashboard_opnieuw()" style="margin-top:16px;padding:8px 18px;'
                  'border-radius:8px;border:1px solid #3a3f48;background:#1f6feb;color:white;cursor:pointer">'
                  'Opnieuw proberen</button>')
    return LOADING_HTML % (html.escape(msg), extra)


class DashboardKeeper:
    """Zorgt dat het dashboard ALTIJD draait zolang de app open is (opdracht eigenaar 14-12: 'bij klikken op de .exe
    moet het dashboard vanzelf aan, geen amateuristische foutpagina's'):
    - start het dashboard en toont een laadscherm tot het echt antwoordt (max 60 s);
    - lukt het niet: duidelijke melding mét de foutregels uit logs/dashboard.log + knop 'Opnieuw proberen';
    - daarna elke 10 s controle; valt het weg → automatisch herstarten en de pagina opnieuw laden."""

    def __init__(self, window, url: str, launcher=L, sleep=time.sleep, wait_s: int = 60):
        self.window, self.url, self.L, self.sleep, self.wait_s = window, url, launcher, sleep, wait_s
        self.retry = threading.Event()

    def bring_up(self) -> bool:
        if self.L.dashboard_running():
            return True
        self.replaced = True                 # wachtpagina staat er nu: daarna de echte pagina opnieuw laden (fout 21-12)
        self.window.load_html(_page("Dashboard wordt gestart…"))
        self.L.start_dashboard(False)
        for _ in range(self.wait_s * 2):
            if self.L.dashboard_running():
                return True
            self.sleep(0.5)
        return False

    def run(self, stop: threading.Event) -> None:
        shown = False
        while not stop.is_set():
            if self.bring_up():
                if not shown or getattr(self, "replaced", False):
                    self.window.load_url(self.url)
                    shown, self.replaced = True, False
                self.retry.wait(10)
                self.retry.clear()
                continue
            shown = False
            self.window.load_html(_page("Het dashboard start niet.", self.L.dashboard_error_tail()
                                        or "Geen foutregels gevonden in logs/dashboard.log.", retry=True))
            self.retry.wait(60)                     # automatisch opnieuw na 60 s, of direct via de knop
            self.retry.clear()


def main() -> int:
    _upd().cleanup_old_exe(L.ROOT)
    if needs_setup():                         # eerste start: eerst de installatiehulp
        wizard()
        if needs_setup():
            return 0
    L.start_bot()
    L.start_hub()
    try:
        import webview
    except Exception:
        L.gui()                                         # terugval: eenvoudig statusvenster
        return 0
    stop = threading.Event()
    url = f"http://127.0.0.1:{L.port()}/?app=1"
    api = Api()
    window = webview.create_window(f"Claude Gold Bot {APP_VERSION}", html=_page("Dashboard wordt gestart…"), js_api=api,
                                   width=1440, height=920, min_size=(980, 640), background_color="#0e1014")
    keeper = DashboardKeeper(window, url)
    api._keeper = keeper
    tray = make_tray(window, stop)
    if tray is not None:
        def on_closing():                               # kruisje = naar de achtergrond, niet afsluiten
            if stop.is_set():
                return True
            window.hide()
            tray.notify("De app draait op de achtergrond. Rechtsklik het icoon naast de klok voor het menu.",
                        "Claude Gold Bot")
            return False
        window.events.closing += on_closing
        tray.run_detached()
        notify = lambda title, msg: tray.notify(msg, title)
    else:
        notify = lambda title, msg: None
    threading.Thread(target=Notifier(notify).run, args=(stop,), daemon=True).start()
    try:
        webview.start(func=keeper.run, args=(stop,))
    except Exception:
        stop.set()
        if tray is not None:
            tray.stop()
        L.gui()
        return 0
    stop.set()
    if tray is not None:
        try:
            tray.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    if "--instellingen" in sys.argv:
        wizard()
    elif "--status" in sys.argv:
        import json
        print(json.dumps(Api().status(), ensure_ascii=False))
    else:
        sys.exit(main())
