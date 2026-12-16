"""Installeren in 3 klikken (opdracht eigenaar 16-12-2026): MT5 vinden, Telegram en AI optioneel.

Alles zonder echt Tk-venster en zonder netwerk; het nep-bestandssysteem is een tijdelijke map.
"""
import importlib
import json
import logging
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import make_package as MP
from tools import setup_core as S
from tools import updater as U


def _touch(p: Path, data: bytes = b"MZ") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


class TerminalDetectTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_program_files_appdata_and_origin(self):
        pf, pf86, appdata = self.d / "PF", self.d / "PF86", self.d / "AppData" / "Roaming"
        a = _touch(pf / "MetaTrader 5" / "terminal64.exe")
        _touch(pf86 / "Iets anders" / "programma.exe")                       # geen terminal
        b = _touch(self.d / "Elders" / "Broker MT5" / "terminal64.exe")      # alleen via origin.txt te vinden
        _touch(appdata / "MetaQuotes" / "Terminal" / "D0E8209F" / "origin.txt",
               str(b.parent).encode("utf-16"))                               # MetaQuotes schrijft UTF-16 met BOM
        c = _touch(appdata / "MetaQuotes" / "Terminal" / "PORTABLE" / "terminal64.exe")
        _touch(appdata / "MetaQuotes" / "Terminal" / "KAPOT" / "origin.txt", b"Z:\\bestaat\\niet")
        env = {"ProgramFiles": str(pf), "ProgramFiles(x86)": str(pf86), "APPDATA": str(appdata)}
        self.assertEqual(S.detect_terminals(env), sorted([str(a), str(b), str(c)]))

    def test_dubbel_maar_een_keer(self):
        pf = self.d / "PF"
        a = _touch(pf / "MetaTrader 5" / "terminal64.exe")
        _touch(self.d / "AD" / "MetaQuotes" / "Terminal" / "X" / "origin.txt", str(a.parent).encode("utf-8"))
        env = {"ProgramFiles": str(pf), "ProgramW6432": str(pf), "APPDATA": str(self.d / "AD")}
        self.assertEqual(S.detect_terminals(env), [str(a)])

    def test_niets_gevonden_geeft_hint(self):
        self.assertEqual(S.detect_terminals({"ProgramFiles": str(self.d / "leeg")}), [])
        self.assertEqual(S.detect_terminals({}), [])
        self.assertIn("MetaTrader 5 downloaden", S.MT5_HINT)

    def test_download_link_is_officiele_metaquotes_pagina(self):
        self.assertEqual(S.MT5_DOWNLOAD_URL, "https://www.metatrader5.com/en/download")
        geopend = []
        self.assertTrue(S.open_url(S.MT5_DOWNLOAD_URL, opener=lambda u: geopend.append(u) or True))
        self.assertEqual(geopend, [S.MT5_DOWNLOAD_URL])
        self.assertFalse(S.open_url("x", opener=mock.Mock(side_effect=OSError)))


class SettingsEnSetupTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "config").mkdir()
        (self.root / "config" / "settings.json").write_text(json.dumps(
            {"broker": {"terminal_path": ""}, "ai_trader": {"enabled": True, "provider": "ollama"},
             "deelnemen": {"enabled": False}}))

    def cfg(self):
        return json.loads((self.root / "config" / "settings.json").read_text())

    def test_ai_overslaan_zet_ai_uit_en_laat_rest_staan(self):
        S.update_settings(self.root, r"C:\MT5\terminal64.exe", False, "", ai_enabled=False)
        c = self.cfg()
        self.assertFalse(c["ai_trader"]["enabled"])
        self.assertEqual(c["ai_trader"]["provider"], "ollama")
        self.assertEqual(c["broker"]["terminal_path"], r"C:\MT5\terminal64.exe")

    def test_ai_installeren_en_ongewijzigd(self):
        S.update_settings(self.root, None, None, None, ai_enabled=False)
        S.update_settings(self.root, None, None, None, ai_enabled=True)
        self.assertTrue(self.cfg()["ai_trader"]["enabled"])
        S.update_settings(self.root, None, None, None)                       # None = niet aanraken
        self.assertTrue(self.cfg()["ai_trader"]["enabled"])

    def test_setup_klaar_zonder_telegram(self):
        self.assertTrue(S.needs_setup(self.root))
        S.write_secrets({"MT5_LOGIN": "123", "MT5_PASSWORD": "x", "MT5_SERVER": "X-Demo"}, self.root)
        self.assertFalse(S.needs_setup(self.root))     # anders blijft de app elke start de hulp tonen

    def test_ollama_via_waakhond_vlag(self):
        msg = S.start_ollama_install(self.root, via_watchdog=True, popen=mock.Mock(side_effect=AssertionError))
        self.assertTrue((self.root / "data" / "OLLAMA_INSTALL").exists())
        self.assertIn("±5 GB", msg)

    def test_ollama_zonder_waakhond_start_bat_zelf(self):
        _touch(self.root / "INSTALL_OLLAMA.bat", b"@echo off")
        popen = mock.Mock()
        S.start_ollama_install(self.root, via_watchdog=False, popen=popen, platform="win32")
        self.assertIn(str(self.root / "INSTALL_OLLAMA.bat"), popen.call_args[0][0])
        self.assertFalse((self.root / "data" / "OLLAMA_INSTALL").exists())
        popen2 = mock.Mock()
        self.assertIn("niet gestart", S.start_ollama_install(self.root, via_watchdog=False, popen=popen2, platform="linux"))
        popen2.assert_not_called()

    def test_ollama_installed(self):
        self.assertFalse(S.ollama_installed({}))
        _touch(self.root / "LA" / "Programs" / "Ollama" / "ollama.exe")
        self.assertTrue(S.ollama_installed({"LOCALAPPDATA": str(self.root / "LA")}))


class StapControleTest(unittest.TestCase):
    OK = {"agree": True, "creds_changed": True, "mt5_ok": True, "tg_ok": False, "tg_token": False,
          "ai_choice": "overslaan", "share": False, "hub": ""}

    def test_vijf_stappen(self):
        self.assertEqual(len(S.STEPS), 5)
        self.assertEqual(S.STEPS[S.STEP_TELEGRAM], "Telegram (optioneel)")

    def test_alle_stappen_door_zonder_telegram(self):
        for page in range(len(S.STEPS)):
            self.assertEqual(S.step_error(page, self.OK), "", S.STEPS[page])

    def test_veiligheid_blijft(self):
        self.assertIn("demo-account", S.step_error(S.STEP_WELKOM, {**self.OK, "agree": False}))
        self.assertIn("DEMO", S.step_error(S.STEP_MT5, {**self.OK, "mt5_ok": False}))
        self.assertEqual(S.step_error(S.STEP_MT5, {**self.OK, "mt5_ok": False, "creds_changed": False}), "")
        self.assertIn("hub-adres", S.step_error(S.STEP_AFRONDEN, {**self.OK, "share": True, "hub": ""}))
        self.assertEqual(S.step_error(S.STEP_AFRONDEN, {**self.OK, "share": True, "hub": "http://pc:8790"}), "")

    def test_half_ingevuld_token_vraagt_keuze(self):
        self.assertIn("Later instellen", S.step_error(S.STEP_TELEGRAM, {**self.OK, "tg_token": True}))
        self.assertEqual(S.step_error(S.STEP_TELEGRAM, {**self.OK, "tg_token": True, "tg_ok": True}), "")

    def test_ai_keuze_verplicht(self):
        self.assertIn("Overslaan", S.step_error(S.STEP_AI, {**self.OK, "ai_choice": ""}))
        self.assertEqual(S.step_error(S.STEP_AI, {**self.OK, "ai_choice": "installeren"}), "")


class _Var:
    def __init__(self, value=None, **_):
        self.v = value

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _fake_tk():
    tk = types.ModuleType("tkinter")
    for name in ("Label", "Frame", "Button", "Entry", "Checkbutton", "Radiobutton", "Tk"):
        setattr(tk, name, mock.MagicMock())
    tk.StringVar = tk.BooleanVar = _Var
    fd, mb = types.ModuleType("tkinter.filedialog"), types.ModuleType("tkinter.messagebox")
    fd.askopenfilename = mock.MagicMock(return_value="")
    mb.showinfo = mock.MagicMock()
    tk.filedialog, tk.messagebox = fd, mb
    return {"tkinter": tk, "tkinter.filedialog": fd, "tkinter.messagebox": mb}


class WizardZonderTelegramTest(unittest.TestCase):
    """De echte Wizard-klasse met een nep-tkinter (geen venster, ook op Linux zonder tkinter)."""

    def make(self, cfg=None):
        mods = _fake_tk()
        p = mock.patch.dict(sys.modules, mods)
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("tools.setup_wizard", None)
        self.addCleanup(sys.modules.pop, "tools.setup_wizard", None)
        W = importlib.import_module("tools.setup_wizard")
        patches = [mock.patch.object(W.S, "read_secrets", return_value={}),
                   mock.patch.object(W.L, "settings", return_value=cfg or {}),
                   mock.patch.object(W.S, "detect_terminals", return_value=[]),
                   mock.patch.object(W.S, "ollama_installed", return_value=False)]
        for q in patches:
            q.start()
            self.addCleanup(q.stop)
        w = W.Wizard(mock.MagicMock())
        w.save = mock.Mock()
        return w

    def test_volgende_werkt_zonder_telegram(self):
        w = self.make()
        w.agree.set(True)
        w.forward()
        self.assertEqual(w.page, 1)
        w.mt5_ok = True
        w.forward()
        self.assertEqual(w.page, 2)                    # Telegram-pagina
        w.forward()                                    # niets ingevuld → gewoon door
        self.assertEqual(w.page, 3)
        self.assertEqual(w.ai_choice.get(), "overslaan")   # verse installatie: AI uit tot de deelnemer kiest
        w.forward()
        self.assertEqual(w.page, 4)
        self.assertFalse(w.share.get())                # deelnemen standaard UIT
        w.forward()
        w.save.assert_called_once()

    def test_later_instellen_wist_half_token(self):
        w = self.make()
        w.page = 2
        w.v["TELEGRAM_TOKEN"].set("123:half")
        w.forward()
        self.assertEqual(w.page, 2)
        self.assertIn("Later instellen", w.status.get())
        w.tg_skip()
        self.assertEqual((w.page, w.v["TELEGRAM_TOKEN"].get(), w.tg_later), (3, "", True))

    def test_demo_test_blijft_verplicht(self):
        w = self.make()
        w.page = 1
        w.v["MT5_LOGIN"].set("123")
        w.forward()
        self.assertEqual(w.page, 1)
        self.assertIn("DEMO", w.status.get())

    def test_ai_keuze_volgt_bestaande_config(self):
        self.assertEqual(self.make({"ai_trader": {"enabled": True}}).ai_choice.get(), "installeren")


class EngineZonderTelegramTest(unittest.TestCase):
    def test_client_zonder_token_is_stil_en_uit(self):
        from telegram.client import TelegramClient
        tg = TelegramClient("", "", "")
        self.assertFalse(tg.enabled)
        with mock.patch.object(TelegramClient, "_call", side_effect=AssertionError("geen netwerk")), \
                mock.patch("threading.Thread") as th, self.assertNoLogs("cgb.telegram", level="WARNING"):
            self.assertFalse(tg.send("hallo"))
            self.assertIsNone(tg.send_buttons("x", [[("a", "b")]]))
            self.assertFalse(tg.send_photo(b"png", "grafiek"))
            tg.remove_buttons(5)
            tg.flush(force=True)
            tg.start_polling()
            tg.stop()
        th.assert_not_called()
        self.assertEqual(tg.outbox, [])

    def test_engine_draait_zonder_telegram(self):
        from telegram.client import TelegramClient
        from tests import test_core
        with mock.patch.object(test_core, "FakeTG", lambda: TelegramClient("", "", "")), \
                mock.patch.object(TelegramClient, "_call", side_effect=AssertionError("geen netwerk")), \
                self.assertNoLogs("cgb.telegram", level="WARNING"):
            e, b = test_core.make_engine()
            self.assertFalse(e.tg.enabled)
            self.assertTrue(e.startup())
            e.step()
            e.step()
            e._process_commands()
            e.shutdown("test")
        self.assertEqual(len(b.positions(e.magic)), 1)   # handelen op demo werkt gewoon door

    def test_main_bouwt_uitgeschakelde_client(self):
        import main
        cfg = {"secrets": {}, "broker": {}, "data": {"clock_samples_required": 1}, "strategy": {}, "risk": {}}
        with mock.patch.object(main, "Database"), mock.patch.object(main, "Engine") as E, \
                mock.patch.object(main, "make_strategy"), mock.patch.object(main, "RiskManager"), \
                mock.patch("mt5.sim_adapter.SimBroker"):
            main.build(cfg, sim=True)
        self.assertFalse(E.call_args[0][3].enabled)


class PakketTest(unittest.TestCase):
    def test_template_ai_standaard_uit(self):
        t = MP.template_settings({"ai_trader": {"enabled": True, "provider": "ollama"}, "deelnemen": {"enabled": True}})
        self.assertFalse(t["ai_trader"]["enabled"])
        self.assertEqual(t["ai_trader"]["provider"], "ollama")
        self.assertFalse(t["deelnemen"]["enabled"])
        echt = json.loads((MP.ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
        self.assertFalse(MP.template_settings(echt)["ai_trader"]["enabled"])

    def test_ollama_installer_zit_in_pakket(self):
        self.assertIn("INSTALL_OLLAMA.bat", MP.ROOT_FILES)
        self.assertTrue((MP.ROOT / "INSTALL_OLLAMA.bat").exists())

    def test_leesmij_3_klikken(self):
        txt = MP.LEESMIJ.format(versie="1.4.0")
        for woord in ("3 klikken", "MetaTrader 5 downloaden", "Later instellen", "Overslaan", "DEMO"):
            self.assertIn(woord, txt)

    def test_update_houdt_ai_keuze(self):
        nieuw = {"ai_trader": {"enabled": False, "nieuw": 1}}
        self.assertTrue(U.merge_settings(nieuw, {"ai_trader": {"enabled": True}})["ai_trader"]["enabled"])
        self.assertEqual(U.merge_settings(nieuw, {"ai_trader": {"enabled": True}})["ai_trader"]["nieuw"], 1)
        self.assertFalse(U.merge_settings(nieuw, {})["ai_trader"]["enabled"])

    def test_versie(self):
        self.assertEqual((MP.ROOT / "VERSION").read_text(encoding="utf-8").strip(), "1.5.0")


if __name__ == "__main__":
    logging.basicConfig()
    unittest.main()
