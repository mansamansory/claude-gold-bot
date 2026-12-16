"""Installatiehulp (M2): eerste start of 'Instellingen' in de app. tkinter (stdlib), 5 stappen ('in 3 klikken',
opdracht eigenaar 16-12-2026):

1 Welkom + voorwaarden (demo, geen advies)
2 MetaTrader 5: downloaden, automatisch vinden, inloggen + 'Test verbinding' (alleen DEMO wordt geaccepteerd)
3 Telegram (OPTIONEEL: 'Later instellen'; bediening kan ook met de knoppen in de app)
4 AI-trader (OPTIONEEL: Ollama installeren ±5 GB, of overslaan → ai_trader.enabled = false)
5 Afronden: deelnemen (standaard UIT), waakhond, automatisch starten met Windows; daarna opent het dashboard.
De controles per stap staan in setup_core.step_error (zonder GUI, getest).
"""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

try:
    from tools import launcher as L, setup_core as S
except ImportError:
    import launcher as L          # type: ignore
    import setup_core as S        # type: ignore

BG, PANEL, TXT, MUT, UP, DN, ACC = "#0e1014", "#161a20", "#e8e9eb", "#8b929c", "#16b34a", "#e0484a", "#d4a72c"
FONT = ("Segoe UI", 10)


class Wizard:
    def __init__(self, root: tk.Tk, on_done=None):
        self.root, self.on_done = root, on_done
        self.cur = S.read_secrets(S.ROOT)
        self.cfg = L.settings()
        self.page = 0
        self.mt5_ok = False
        self.tg_ok = bool(self.cur.get("TELEGRAM_TOKEN") and self.cur.get("TELEGRAM_CHAT_ID"))
        self.tg_later = False
        root.title("Claude Gold Bot — installatiehulp")
        root.configure(bg=BG)
        root.geometry("660x600")
        root.minsize(620, 560)
        self.v = {k: tk.StringVar(value="" if k == "MT5_PASSWORD" else self.cur.get(k, "")) for k in S.SECRET_KEYS}
        if not self.v["MT5_PATH"].get():
            self.v["MT5_PATH"].set(self.cfg.get("broker", {}).get("terminal_path", "") or (S.detect_terminals() or [""])[0])
        ai_on = bool(self.cfg.get("ai_trader", {}).get("enabled"))
        self.ai_choice = tk.StringVar(value="installeren" if ai_on else "overslaan")
        d = self.cfg.get("deelnemen", {})
        self.share = tk.BooleanVar(value=bool(d.get("enabled")) and bool(self.cur))
        self.hub = tk.StringVar(value=d.get("hub_url", ""))
        self.agree = tk.BooleanVar(value=bool(self.cur))
        self.watch = tk.BooleanVar(value=True)
        self.auto = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="")
        tk.Label(root, text="Claude Gold Bot", bg=BG, fg=ACC, font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=20, pady=(14, 0))
        self.step_lbl = tk.Label(root, text="", bg=BG, fg=MUT, font=("Segoe UI", 9))
        self.step_lbl.pack(anchor="w", padx=20)
        self.body = tk.Frame(root, bg=PANEL, highlightbackground="#262c35", highlightthickness=1)
        self.body.pack(fill="both", expand=True, padx=20, pady=12)
        tk.Label(root, textvariable=self.status, bg=BG, fg=ACC, font=("Segoe UI", 9), wraplength=590, justify="left",
                 anchor="w").pack(fill="x", padx=20)
        nav = tk.Frame(root, bg=BG)
        nav.pack(fill="x", padx=20, pady=(6, 14))
        self.back = self._btn(nav, "← Terug", self.prev)
        self.back.pack(side="left")
        self.next = self._btn(nav, "Volgende →", self.forward, primary=True)
        self.next.pack(side="right")
        self.show()

    # ------------------------------------------------------------------ bouwstenen
    def _btn(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, bg=ACC if primary else "#1b2028", fg="#1a1405" if primary else TXT,
                         activebackground="#262c35", relief="flat", font=FONT, padx=12, pady=5, cursor="hand2")

    def _text(self, txt, fg=TXT, bold=False):
        tk.Label(self.body, text=txt, bg=PANEL, fg=fg, font=("Segoe UI", 10, "bold" if bold else "normal"),
                 wraplength=570, justify="left", anchor="w").pack(fill="x", padx=16, pady=(10, 0))

    def _field(self, label, key=None, var=None, show=None, browse=False):
        f = tk.Frame(self.body, bg=PANEL)
        f.pack(fill="x", padx=16, pady=(8, 0))
        tk.Label(f, text=label, bg=PANEL, fg=MUT, font=("Segoe UI", 9), width=18, anchor="w").pack(side="left")
        e = tk.Entry(f, textvariable=var or self.v[key], show=show or "", bg="#0e1014", fg=TXT, insertbackground=TXT,
                     relief="flat", font=FONT)
        e.pack(side="left", fill="x", expand=True, ipady=4)
        if browse:
            self._btn(f, "Kies…", lambda: self.v["MT5_PATH"].set(filedialog.askopenfilename(
                title="Kies terminal64.exe", filetypes=[("MetaTrader 5", "terminal64.exe")]) or self.v["MT5_PATH"].get())
            ).pack(side="left", padx=(6, 0))
        return e

    # ------------------------------------------------------------------ pagina's
    def show(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.status.set("")
        titles = S.STEPS
        self.step_lbl.config(text=f"Stap {self.page + 1} van {len(titles)} · {titles[self.page]}")
        self.back.config(state="normal" if self.page else "disabled")
        self.next.config(text="Opslaan en starten" if self.page == S.STEP_AFRONDEN else "Volgende →")
        getattr(self, f"p{self.page}")()

    def p0(self):
        self._text("Welkom! Deze hulp stelt de bot in op jouw pc in 3 stappen: MetaTrader 5 (verplicht), Telegram "
                   "(optioneel) en de AI-trader (optioneel).", bold=True)
        self._text("• De bot handelt AUTOMATISCH, maar alleen op een DEMO-account (nepgeld). Live is geblokkeerd.\n"
                   "• Dit is geen beleggingsadvies. Alle strategieën zijn ONBEWEZEN.\n"
                   "• Je wachtwoorden blijven op deze pc (config\\secrets.env) en worden nooit gedeeld.\n"
                   "• Je hebt nodig: een demo-account bij een broker met MetaTrader 5. Telegram is niet verplicht: de bot\n"
                   "  aan- en uitzetten kan ook met de knoppen in de app.")
        tk.Checkbutton(self.body, text="Ik begrijp dit en gebruik alleen een demo-account", variable=self.agree,
                       bg=PANEL, fg=TXT, selectcolor=BG, activebackground=PANEL, font=FONT).pack(anchor="w", padx=12, pady=14)

    def p1(self):
        found = S.detect_terminals()
        f0 = tk.Frame(self.body, bg=PANEL)
        f0.pack(fill="x", padx=16, pady=(10, 0))
        self._btn(f0, "MetaTrader 5 downloaden", self.download_mt5).pack(side="left")
        self._btn(f0, "Opnieuw zoeken", self.rescan_mt5).pack(side="left", padx=(6, 0))
        if found and not self.v["MT5_PATH"].get():
            self.v["MT5_PATH"].set(found[0])
        if found:
            self._text(f"MetaTrader 5 gevonden ✅ ({len(found)}×). Log in met je DEMO-gegevens (staan in de welkomstmail "
                       "van je broker).", fg=UP)
        elif self.v["MT5_PATH"].get():
            self._text("Vul je MetaTrader 5 demo-gegevens in (staan in de welkomstmail van je broker).")
        else:
            self._text(S.MT5_HINT, fg=ACC)
        self._field("terminal64.exe", "MT5_PATH", browse=True)
        self._field("Loginnummer", "MT5_LOGIN")
        self._field("Wachtwoord", "MT5_PASSWORD", show="•")
        self._field("Server", "MT5_SERVER")
        if self.cur.get("MT5_PASSWORD"):
            self._text("Wachtwoord leeg laten = het huidige wachtwoord houden.", fg=MUT)
        f = tk.Frame(self.body, bg=PANEL)
        f.pack(fill="x", padx=16, pady=12)
        self._btn(f, "Test verbinding", self.test_mt5, primary=True).pack(side="left")
        self.mt5_lbl = tk.Label(f, text="✅ getest" if self.mt5_ok else "", bg=PANEL, fg=UP, font=FONT)
        self.mt5_lbl.pack(side="left", padx=10)

    def download_mt5(self):
        ok = S.open_url(S.MT5_DOWNLOAD_URL)
        self.status.set("Downloadpagina geopend in je browser. Installeer MetaTrader 5, open het één keer en klik dan "
                        "'Opnieuw zoeken'." if ok else f"Browser openen mislukt. Ga zelf naar {S.MT5_DOWNLOAD_URL}")

    def rescan_mt5(self):
        found = S.detect_terminals()
        if found:
            self.v["MT5_PATH"].set(found[0])
            self.status.set(f"Gevonden: {found[0]}")
        else:
            self.status.set(S.MT5_HINT)

    def p2(self):
        self._text("1. Open Telegram, zoek @BotFather, stuur /newbot en kies een naam. Je krijgt een token.\n"
                   "2. Plak het token hieronder.\n3. Open je nieuwe bot in Telegram en stuur /start.\n"
                   "4. Klik op 'Zoek mijn chat'.")
        self._field("Bot-token", "TELEGRAM_TOKEN", show="•")
        f = tk.Frame(self.body, bg=PANEL)
        f.pack(fill="x", padx=16, pady=12)
        self._btn(f, "Zoek mijn chat", self.find_tg, primary=True).pack(side="left")
        self._btn(f, "Later instellen", self.tg_skip).pack(side="right")
        self.tg_lbl = tk.Label(f, text=f"✅ gekoppeld (chat {self.v['TELEGRAM_CHAT_ID'].get()})" if self.tg_ok else "",
                               bg=PANEL, fg=UP, font=FONT)
        self.tg_lbl.pack(side="left", padx=10)
        self._text("Optioneel. Zonder Telegram werkt de bot gewoon; bedienen doe je dan met de knoppen in de app. "
                   "Alleen jouw Telegram-account kan de bot bedienen. Later koppelen kan via 'Instellingen'.", fg=MUT)

    def tg_skip(self):
        """'Later instellen': Telegram blijft uit; een half ingevuld token wordt niet bewaard."""
        if not self.tg_ok:
            self.v["TELEGRAM_TOKEN"].set("")
        self.tg_later = not self.tg_ok
        self.page = S.STEP_AI
        self.show()

    def p3(self):
        self._text("AI-trader (optioneel): een AI beslist elk kwartier zelf (kopen/verkopen/niets), altijd met stop en "
                   "binnen de vaste limieten. ONBEWEZEN; resultaten in /bewijs.", bold=True)
        if S.ollama_installed():
            self._text("Ollama (gratis lokale AI) staat al op deze pc ✅", fg=UP)
        for val, txt in (("installeren", "Installeren (±5 GB, eenmalig) — gratis, gebeurt op de achtergrond"),
                         ("overslaan", "Overslaan — de bot handelt dan zonder AI (later aan te zetten)")):
            tk.Radiobutton(self.body, text=txt, value=val, variable=self.ai_choice, bg=PANEL, fg=TXT, selectcolor=BG,
                           activebackground=PANEL, font=FONT, anchor="w").pack(anchor="w", padx=12, pady=(8, 0))
        self._text("Optioneel (betaald, slimmer): een Claude API-sleutel van platform.claude.com. Zet daarna in "
                   "settings.json bij ai_trader de provider op \"anthropic\"." + (" Huidige sleutel blijft." if self.cur.get("ANTHROPIC_API_KEY") else ""), fg=MUT)
        self._field("API-sleutel", "ANTHROPIC_API_KEY", show="•")
        f = tk.Frame(self.body, bg=PANEL)
        f.pack(fill="x", padx=16, pady=12)
        self._btn(f, "Test sleutel", self.test_ai, primary=True).pack(side="left")
        self.ai_lbl = tk.Label(f, text="", bg=PANEL, fg=UP, font=FONT)
        self.ai_lbl.pack(side="left", padx=10)

    def test_ai(self):
        key = self.v["ANTHROPIC_API_KEY"].get().strip() or self.cur.get("ANTHROPIC_API_KEY", "")
        errs = S.validate({"ANTHROPIC_API_KEY": key})
        if errs or not key:
            return self.status.set(" ".join(errs) or "Plak eerst de sleutel.")
        self.status.set("Controleren…")

        def run():
            r = S.anthropic_test(key)
            self.root.after(0, lambda: (self.ai_lbl.config(text="✅ sleutel werkt" if r.get("ok") else ""),
                                        self.status.set("Sleutel werkt." if r.get("ok") else "❌ " + r.get("fout", ""))))
        threading.Thread(target=run, daemon=True).start()

    def p4(self):
        self._text("Bijna klaar.", bold=True)
        for var, txt in ((self.watch, "Waakhond installeren (herstart de bot na een crash, /botaan in Telegram)"),
                         (self.auto, "De app automatisch starten met Windows (bij inloggen)")):
            tk.Checkbutton(self.body, text=txt, variable=var, bg=PANEL, fg=TXT, selectcolor=BG, activebackground=PANEL,
                           font=FONT, wraplength=560, justify="left").pack(anchor="w", padx=12, pady=4)
        tk.Checkbutton(self.body, text="Resultaten anoniem delen met de hoofd-engine van de beheerder (standaard UIT; "
                       "nooit wachtwoorden, tokens, accountnummer of saldo — zie DEELNEMEN.md)", variable=self.share,
                       bg=PANEL, fg=TXT, selectcolor=BG, activebackground=PANEL, font=FONT, wraplength=560,
                       justify="left").pack(anchor="w", padx=12, pady=4)
        self._field("Hub-adres", var=self.hub)
        self._text("Alleen nodig als je deelt: het hub-adres krijg je van de beheerder (Tailscale).", fg=MUT)
        tg = "gekoppeld ✅" if self.tg_ok else "uit (later in te stellen)"
        ai = "installeren" if self.ai_choice.get() == "installeren" else "overgeslagen"
        self._text(f"MT5: {'getest ✅' if self.mt5_ok else 'ongewijzigd'} · Telegram: {tg} · AI: {ai}\n"
                   "Na 'Opslaan en starten' start de bot en opent het dashboard vanzelf.", fg=MUT)

    # ------------------------------------------------------------------ acties
    def _creds_changed(self) -> bool:
        return any((self.v[k].get().strip() or self.cur.get(k, "")) != self.cur.get(k, "")
                   for k in ("MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "MT5_PATH")) or not self.cur.get("MT5_LOGIN")

    def test_mt5(self):
        vals = {k: self.v[k].get().strip() for k in S.SECRET_KEYS}
        errs = S.validate(vals)
        if errs:
            return self.status.set(" ".join(errs))
        if L.bot_running():
            return self.status.set("De bot gebruikt MetaTrader nu. Stop eerst de bot (in de app) en test dan opnieuw.")
        pw = vals["MT5_PASSWORD"] or self.cur.get("MT5_PASSWORD", "")
        if not (vals["MT5_PATH"] and vals["MT5_LOGIN"] and pw and vals["MT5_SERVER"]):
            return self.status.set("Vul alle vier de velden in.")
        self.status.set("Bezig met inloggen bij MetaTrader 5… (kan tot een minuut duren)")

        def run():
            r = S.check_mt5(vals["MT5_PATH"], vals["MT5_LOGIN"], pw, vals["MT5_SERVER"])
            self.root.after(0, lambda: self._mt5_result(r))
        threading.Thread(target=run, daemon=True).start()

    def _mt5_result(self, r):
        if not r.get("ok"):
            self.mt5_ok = False
            return self.status.set("❌ " + r.get("fout", "onbekende fout"))
        if not r.get("demo"):
            self.mt5_ok = False
            return self.status.set("❌ Dit is een LIVE-account. De bot accepteert alleen demo-accounts. Open een demo bij je broker.")
        self.mt5_ok = True
        self.mt5_lbl.config(text="✅ demo-account werkt")
        self.status.set(f"Ingelogd bij {r.get('broker')} ({r.get('server')}, {r.get('valuta')}). Demo ✅")

    def find_tg(self):
        tok = self.v["TELEGRAM_TOKEN"].get().strip() or self.cur.get("TELEGRAM_TOKEN", "")
        errs = S.validate({"TELEGRAM_TOKEN": tok})
        if errs or not tok:
            return self.status.set(" ".join(errs) or "Plak eerst het token.")
        self.status.set("Zoeken…")

        def run():
            r = S.telegram_find(tok)
            if r.get("ok"):
                r["test"] = S.telegram_test(tok, r["chat"])
            self.root.after(0, lambda: self._tg_result(r))
        threading.Thread(target=run, daemon=True).start()

    def _tg_result(self, r):
        if not r.get("ok"):
            return self.status.set("❌ " + r.get("fout", ""))
        self.v["TELEGRAM_CHAT_ID"].set(r["chat"])
        self.v["TELEGRAM_USER_ID"].set(r["user"])
        self.tg_ok = True
        self.tg_lbl.config(text=f"✅ gekoppeld met {r.get('naam')}")
        self.status.set("Testbericht verstuurd — kijk in Telegram." if r.get("test") else "Gekoppeld, maar testbericht mislukt.")

    def prev(self):
        self.page = max(0, self.page - 1)
        self.show()

    def step_state(self) -> dict:
        return {"agree": self.agree.get(), "creds_changed": self._creds_changed(), "mt5_ok": self.mt5_ok,
                "tg_ok": self.tg_ok, "tg_token": bool(self.v["TELEGRAM_TOKEN"].get().strip()),
                "ai_choice": self.ai_choice.get(), "share": self.share.get(), "hub": self.hub.get()}

    def forward(self):
        err = S.step_error(self.page, self.step_state())
        if err:
            return self.status.set(err)
        if self.page < S.STEP_AFRONDEN:
            self.page += 1
            return self.show()
        self.save()

    def save(self):
        vals = {k: self.v[k].get().strip() for k in S.SECRET_KEYS}
        errs = S.validate(vals)
        if errs:
            return self.status.set(" ".join(errs))
        was_running = L.bot_running()
        S.write_secrets(vals, S.ROOT)
        ai_on = self.ai_choice.get() == "installeren"
        S.update_settings(S.ROOT, vals.get("MT5_PATH"), self.share.get(), self.hub.get(), ai_enabled=ai_on)
        notes = ["Instellingen opgeslagen."]
        if not self.tg_ok:
            notes.append("Telegram staat uit (later in te stellen via Instellingen). Bediening via de app.")
        watch_ok = False
        if self.watch.get():
            watch_ok = S.install_watchdog()
            notes.append("Waakhond " + ("geïnstalleerd." if watch_ok else "installeren mislukt."))
        if ai_on and not S.ollama_installed():          # zonder werkende waakhond start de hulp het zelf
            notes.append(S.start_ollama_install(S.ROOT, via_watchdog=watch_ok))
        if self.auto.get():
            target = L.ROOT / "Claude Gold Bot.exe"
            if target.exists():
                notes.append("Automatisch starten " + ("ingesteld." if S.install_autostart(target) else "mislukt."))
        if was_running:
            L.stop_bot()
            for _ in range(90):
                if not L.bot_running():
                    break
                self.root.update()
                time.sleep(1)
        notes.append(L.start_bot())
        messagebox.showinfo("Claude Gold Bot", "\n".join(n for n in notes if n))
        self.root.destroy()
        if self.on_done:
            self.on_done()


def run_wizard(on_done=None) -> None:
    root = tk.Tk()
    ico = L.ROOT / "tools" / "cgb.ico"
    if ico.exists():
        try:
            root.iconbitmap(str(ico))
        except Exception:
            pass
    Wizard(root, on_done)
    root.mainloop()


if __name__ == "__main__":
    run_wizard()
