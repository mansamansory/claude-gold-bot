"""Eenmalige installatie voor meldingen op het vergrendelde scherm (eigenaar 16-12-2026, iPhone).

Gestart door de waakhond (bestand data/PUSH_SETUP). Stappen:
1. Pakket `cryptography` installeren in .venv als het ontbreekt (nodig voor versleutelde pushmeldingen).
2. `tailscale serve --bg 8765`: het dashboard krijgt een https-adres binnen je eigen Tailscale-netwerk
   (https://<pc-naam>.<tailnet>.ts.net). NIET openbaar (geen 'funnel').
3. Het https-adres opzoeken.
Resultaat in data/PUSH_SETUP_KLAAR (JSON); de waakhond meldt het via Telegram.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOWIN = 0x08000000 if sys.platform == "win32" else 0


def _run(args, timeout):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN,
                           stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"") if isinstance(e.stdout, bytes) else (e.stdout or "").encode()).decode("utf-8", "replace")
        return -9, f"tijdslimiet ({timeout}s): {out.strip()}"
    except Exception as e:
        return -1, repr(e)


def main() -> int:
    res = {"ok": False}
    import importlib.util
    missing = [m for m in ("cryptography", "truststore", "certifi") if importlib.util.find_spec(m) is None]
    if not missing:
        res["cryptography"] = "al aanwezig"
    else:   # truststore/certifi: certificaatcontrole van Apple's pushserver op Windows (16-12-2026)
        code, out = _run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *missing], 600)
        res["cryptography"] = f"geïnstalleerd: {', '.join(missing)}" if code == 0 else f"MISLUKT: {out[-300:]}"
    exe = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
    if not os.path.exists(exe):
        res["serve"] = "Tailscale niet gevonden"
    else:
        code, out = _run([exe, "serve", "--bg", "8765"], 60)
        res["serve"] = out[-600:] or f"code {code}"
        res["serve_ok"] = code == 0
        code, out = _run([exe, "status", "--json"], 20)
        try:
            dns = (json.loads(out).get("Self") or {}).get("DNSName", "").rstrip(".")
        except ValueError:
            dns = ""
        res["url"] = f"https://{dns}/m" if dns else None
    res["ok"] = bool(res.get("serve_ok")) and not str(res.get("cryptography")).startswith("MISLUKT") and bool(res.get("url"))
    (ROOT / "data" / "PUSH_SETUP_KLAAR").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
