"""Rooktests: elk startpunt start met de ECHTE config/settings.json (aanleiding 14-12-2026: dashboard startte niet
door een verkeerde instellingensleutel en niemand zag het). Geen MT5, geen netwerk."""
import importlib
import os
import pkgutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class BotStartTest(unittest.TestCase):
    def test_bot_builds_and_starts_in_sim_with_real_settings(self):
        import main
        from core.config import load_config
        from data.db import Database
        cfg = load_config()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg["secrets"] = {}                                   # nooit echte geheimen in tests
        cfg.setdefault("news", {})["enabled"] = False         # geen netwerk
        cfg.setdefault("btc_signals", {})["enabled"] = False
        with mock.patch.object(main, "Database", lambda p: Database(Path(tmp.name) / "sim.sqlite")):
            engine = main.build(cfg, sim=True)
        self.assertIsNotNone(engine.strategy)
        self.assertTrue(hasattr(engine, "ai"))
        with mock.patch("urllib.request.urlopen", side_effect=OSError("geen netwerk in test")):
            ok = engine.startup()
        self.assertTrue(ok, "engine.startup() faalt met de echte instellingen")
        engine.shutdown("test")


class ToolsImportTest(unittest.TestCase):
    def test_every_tools_module_imports(self):
        fake_mt5 = types.ModuleType("MetaTrader5")
        fails = []
        with mock.patch.dict(sys.modules, {"MetaTrader5": fake_mt5}):
            for m in pkgutil.iter_modules([str(ROOT / "tools")]):
                try:
                    importlib.import_module(f"tools.{m.name}")
                except ImportError as e:            # optionele GUI-pakketten (webview/pystray/tkinter) mogen ontbreken
                    if not any(x in str(e) for x in ("webview", "pystray", "tkinter", "PIL")):
                        fails.append(f"{m.name}: {e!r}")
                except Exception as e:
                    fails.append(f"{m.name}: {e!r}")
        self.assertEqual(fails, [])

    def test_hub_and_watchdog_decide_work_with_real_settings(self):
        from tools import watchdog
        self.assertTrue(callable(watchdog.decide))
        from tools import hub
        self.assertTrue(hasattr(hub, "main"))


if __name__ == "__main__":
    unittest.main()
