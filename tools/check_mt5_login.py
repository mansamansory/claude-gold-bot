"""Test een MT5-login voor de installatiehulp. Leest {"path","login","password","server"} van stdin en print één
JSON-regel: {"ok", "demo", "server", "broker", "valuta", "fout"}. Plaatst GEEN orders; print nooit het wachtwoord."""
from __future__ import annotations

import json
import sys


def main() -> int:
    try:
        req = json.loads(sys.stdin.read())
        import MetaTrader5 as mt5
    except Exception as e:
        print(json.dumps({"ok": False, "fout": f"MetaTrader5-pakket niet beschikbaar ({type(e).__name__})"}))
        return 1
    try:
        ok = mt5.initialize(path=req["path"], login=int(req["login"]), password=req["password"],
                            server=req["server"], timeout=60000)
        if not ok:
            print(json.dumps({"ok": False, "fout": f"Inloggen mislukt: {mt5.last_error()[1]}"}))
            return 1
        ai = mt5.account_info()
        if ai is None:
            print(json.dumps({"ok": False, "fout": "Geen accountgegevens ontvangen."}))
            return 1
        print(json.dumps({"ok": True, "demo": ai.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO, "server": ai.server,
                          "broker": ai.company, "valuta": ai.currency}))
        return 0
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
