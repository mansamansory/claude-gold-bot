"""Beveiliging van het dashboard voor gebruik vanaf de telefoon (via Tailscale, een privé-netwerk).

- Toegang alleen vanaf deze pc (127.0.0.1) of vanuit het eigen Tailscale-netwerk (100.64.0.0/10). Alle andere
  adressen (internet, overige apparaten op de wifi) worden geweigerd, ook als de Windows-firewall de poort openzet.
- Inloggen met een wachtwoord; opgeslagen als PBKDF2-hash (DASHBOARD_PASSWORD_HASH in config/secrets.env, nooit in Git).
- Sessie-cookie: willekeurig token, HttpOnly + SameSite=Strict, verloopt na 12 uur.
- Na 5 foute pogingen vanaf hetzelfde adres: 15 minuten geblokkeerd.
Het dashboard blijft ALLEEN LEZEN; inloggen geeft geen handelsrechten.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time

TAILNET = ipaddress.ip_network("100.64.0.0/10")
SESSION_S = 12 * 3600
MAX_FAILS, LOCK_S = 5, 15 * 60
ITER = 200_000


def make_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITER)
    return f"pbkdf2${ITER}${salt.hex()}${dk.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(got.hex(), dk)
    except Exception:
        return False


def allowed_client(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_loopback or a in TAILNET


class Auth:
    def __init__(self, pw_hash: str | None, require_local: bool = False, now=time.time):
        self.pw_hash, self.require_local, self.now = pw_hash, require_local, now
        self.sessions: dict[str, float] = {}
        self.fails: dict[str, list[float]] = {}

    def needs_login(self, ip: str) -> bool:
        if ipaddress.ip_address(ip).is_loopback and not self.require_local:
            return False
        return True

    def session_ok(self, token: str | None) -> bool:
        exp = self.sessions.get(token or "")
        if exp and exp > self.now():
            return True
        self.sessions.pop(token or "", None)
        return False

    def locked(self, ip: str) -> bool:
        recent = [t for t in self.fails.get(ip, []) if self.now() - t < LOCK_S]
        self.fails[ip] = recent
        return len(recent) >= MAX_FAILS

    def login(self, ip: str, password: str) -> str | None:
        if not self.pw_hash or self.locked(ip):
            return None
        if check_password(password, self.pw_hash):
            self.fails.pop(ip, None)
            tok = secrets.token_urlsafe(32)
            self.sessions[tok] = self.now() + SESSION_S
            return tok
        self.fails.setdefault(ip, []).append(self.now())
        return None


LOGIN_HTML = """<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Claude Gold Bot — inloggen</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#111317;
color:#e7e7e7;font:15px system-ui,sans-serif}form{background:#1a1d23;border:1px solid #2a2e36;border-radius:14px;
padding:24px;width:min(340px,90vw)}h1{font-size:17px;color:#d4a72c;margin:0 0 16px}input{width:100%;box-sizing:border-box;
padding:12px;border-radius:8px;border:1px solid #2a2e36;background:#111317;color:#e7e7e7;font-size:16px;margin-bottom:12px}
button{width:100%;padding:12px;border:0;border-radius:8px;background:#d4a72c;color:#111317;font-weight:600;font-size:16px}
p{color:#dc3c3d;font-size:13px;min-height:18px;margin:8px 0 0}</style></head><body>
<form method="post" action="/login"><h1>CLAUDE GOLD BOT</h1>
<input type="password" name="pw" placeholder="Wachtwoord" autocomplete="current-password" autofocus required>
<button>Inloggen</button><p>{msg}</p></form></body></html>"""


def set_password_cli() -> int:
    """Stel het dashboardwachtwoord in (schrijft alleen de hash in config/secrets.env)."""
    import getpass
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    p1 = getpass.getpass("Nieuw dashboardwachtwoord (min. 10 tekens): ")
    if len(p1) < 10:
        print("Te kort. Gebruik minstens 10 tekens.")
        return 1
    if getpass.getpass("Nog een keer: ") != p1:
        print("Niet gelijk. Probeer opnieuw.")
        return 1
    path = root / "config" / "secrets.env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.strip().startswith("DASHBOARD_PASSWORD_HASH=")]
    lines.append(f"DASHBOARD_PASSWORD_HASH={make_hash(p1)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Wachtwoord ingesteld (alleen de versleutelde hash is opgeslagen). Herstart het dashboard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(set_password_cli())
