"""Beveiliging van het dashboard voor gebruik vanaf de telefoon (via Tailscale, een privé-netwerk).

- Toegang alleen vanaf deze pc (127.0.0.1) of vanaf apparaten van het EIGEN Tailscale-account (100.64.0.0/10 + tailscale
  whois). Mensen met wie de pc gedeeld is (deelnemers, voor de hub) komen er niet in. Alle andere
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


def allowed_client(ip: str, owner_check=None) -> bool:
    """owner_check(ip) -> bool: extra eis voor Tailscale-adressen (alleen apparaten van de eigenaar)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.is_loopback:
        return True
    if a not in TAILNET:
        return False
    return owner_check(ip) if owner_check is not None else True


class TailscaleOwner:
    """Alleen apparaten van het EIGEN Tailscale-account van deze pc (niet: mensen met wie de pc gedeeld is voor de hub).
    Gebruikt `tailscale whois`; bij twijfel (CLI ontbreekt, fout) → geweigerd. Resultaat 10 minuten onthouden."""

    def __init__(self, run=None, exe: str | None = None, now=time.time):
        import subprocess
        self.run = run or (lambda args: subprocess.run(args, capture_output=True, text=True, timeout=10,
                                                       creationflags=0x08000000 if hasattr(subprocess, "CREATE_NO_WINDOW") else 0))
        self.exe = exe or self._find_exe()
        self.now = now
        self.cache: dict[str, tuple[bool, float]] = {}
        self._self_user = None

    @staticmethod
    def _find_exe() -> str:
        import os
        import shutil
        p = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
        return p if os.path.exists(p) else (shutil.which("tailscale") or "tailscale")

    def _json(self, args):
        import json
        r = self.run([self.exe, *args])
        if getattr(r, "returncode", 1) != 0:
            raise RuntimeError(getattr(r, "stderr", "") or "tailscale-fout")
        return json.loads(r.stdout)

    def self_user(self):
        if self._self_user is None:
            st = self._json(["status", "--json"])
            self._self_user = st["Self"]["UserID"]
        return self._self_user

    def __call__(self, ip: str) -> bool:
        hit = self.cache.get(ip)
        if hit and hit[1] > self.now():
            return hit[0]
        try:
            w = self._json(["whois", "--json", ip])
            ok = (w.get("UserProfile") or {}).get("ID") == self.self_user()
        except Exception:
            ok = False
        self.cache[ip] = (ok, self.now() + 600)
        return ok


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


def save_password(root, pw: str) -> str:
    """Slaat alleen de hash op in config/secrets.env en vraagt de waakhond het dashboard te herstarten.
    Geeft een foutmelding terug, of "" als het gelukt is."""
    from pathlib import Path
    root = Path(root)
    if len(pw) < 10:
        return "Te kort: gebruik minstens 10 tekens."
    path = root / "config" / "secrets.env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.strip().startswith("DASHBOARD_PASSWORD_HASH=")]
    lines.append(f"DASHBOARD_PASSWORD_HASH={make_hash(pw)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        (root / "data").mkdir(exist_ok=True)
        (root / "data" / "DASHBOARD_HERSTART").touch()     # waakhond herstart het dashboard binnen 1 minuut
    except OSError:
        pass
    return ""


def set_password_gui() -> int:
    """Venster met wachtwoordvelden die bolletjes tonen (melding eigenaar 14-12: in het zwarte venster zag je niets
    tijdens het typen en leek invoeren onmogelijk)."""
    import tkinter as tk
    from pathlib import Path
    root_dir = Path(__file__).resolve().parent.parent
    w = tk.Tk()
    w.title("Dashboardwachtwoord — Claude Gold Bot")
    w.configure(bg="#0e1014", padx=22, pady=18)
    w.resizable(False, False)
    st = {"bg": "#0e1014", "fg": "#e6e6e6", "font": ("Segoe UI", 11)}
    tk.Label(w, text="Kies een wachtwoord voor het dashboard op je telefoon", **{**st, "font": ("Segoe UI", 12, "bold")}).grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
    tk.Label(w, text="Wachtwoord (min. 10 tekens)", **st).grid(row=1, column=0, sticky="w")
    tk.Label(w, text="Nog een keer", **st).grid(row=2, column=0, sticky="w", pady=(6, 0))
    e1 = tk.Entry(w, show="•", width=28, font=("Segoe UI", 12))
    e2 = tk.Entry(w, show="•", width=28, font=("Segoe UI", 12))
    e1.grid(row=1, column=1, padx=(12, 0))
    e2.grid(row=2, column=1, padx=(12, 0), pady=(6, 0))
    show = tk.BooleanVar(value=False)

    def toggle():
        e1.config(show="" if show.get() else "•")
        e2.config(show="" if show.get() else "•")
    tk.Checkbutton(w, text="Wachtwoord tonen", variable=show, command=toggle, bg="#0e1014", fg="#9aa0a6",
                   selectcolor="#181b21", activebackground="#0e1014", activeforeground="#e6e6e6").grid(
        row=3, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
    msg = tk.Label(w, text="", **{**st, "fg": "#f3a1a1", "wraplength": 420, "justify": "left"})
    msg.grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))
    result = {"code": 1}

    def save(*_):
        if e1.get() != e2.get():
            msg.config(text="De twee wachtwoorden zijn niet gelijk.", fg="#f3a1a1")
            return
        err = save_password(root_dir, e1.get())
        if err:
            msg.config(text=err, fg="#f3a1a1")
            return
        result["code"] = 0
        msg.config(text="✓ Opgeslagen (alleen versleuteld). Het dashboard herstart binnen 1 minuut. "
                        "Dit venster sluit vanzelf.", fg="#7ee2a0")
        btn.config(state="disabled")
        w.after(3500, w.destroy)
    btn = tk.Button(w, text="Opslaan", command=save, bg="#1f6feb", fg="white", relief="flat", padx=16, pady=4,
                    font=("Segoe UI", 11), activebackground="#2b7bff", activeforeground="white")
    btn.grid(row=4, column=1, sticky="e", pady=(10, 0))
    w.bind("<Return>", save)
    e1.focus_set()
    w.mainloop()
    return result["code"]


def set_password_cli() -> int:
    """Terugval zonder venster. Let op: tijdens het typen zie je NIETS (ook geen sterretjes) — dat is normaal."""
    import getpass
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    print("Tijdens het typen zie je niets (ook geen sterretjes). Dat is normaal: typ en druk op Enter.")
    p1 = getpass.getpass("Nieuw dashboardwachtwoord (min. 10 tekens): ")
    if getpass.getpass("Nog een keer: ") != p1:
        print("Niet gelijk. Probeer opnieuw.")
        return 1
    err = save_password(root, p1)
    print(err or "Wachtwoord ingesteld (alleen de versleutelde hash). Het dashboard herstart binnen 1 minuut.")
    return 1 if err else 0


if __name__ == "__main__":
    import sys
    if "--console" in sys.argv:
        raise SystemExit(set_password_cli())
    try:
        raise SystemExit(set_password_gui())
    except ImportError:
        raise SystemExit(set_password_cli())
