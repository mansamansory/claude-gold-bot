"""Tests: nooit echt naar de hub versturen vanuit test-engines."""
import os

os.environ["CGB_GEEN_DEELNAME"] = "1"

# Tests gaan NOOIT het internet op: de meetmodules (BLS-uitkomsten, Telegram-kanalen) krijgen een offline-versie.
def _offline(url, *a, **k):
    raise OSError(f"geen internet in tests ({url})")


try:
    import news.kanaal_signalen as _ks
    import news.macro_surprise as _ms
    _ks.KanaalVolger._http = staticmethod(_offline)
    _ms.MacroLogger._http = staticmethod(_offline)
except Exception:   # noqa: BLE001 — modules optioneel
    pass
