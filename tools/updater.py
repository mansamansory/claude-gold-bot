"""Updates installeren vanaf de hoofd-engine van de beheerder (M3). Alleen op verzoek van de gebruiker (knop in de app).

1. Vraagt /api/versie aan de hub (hub-adres uit settings.json → deelnemen.hub_url).
2. Downloadt het pakket via /download/<bestand> en controleert de SHA-256 uit de versie-informatie.
3. Pakt veilig uit: geen paden buiten de botmap, en NOOIT over: config/secrets.env, data/ (database, deelnemercode),
   logs/, de meegeleverde python/ (runtime). settings.json wordt samengevoegd: nieuwe sleutels uit het pakket,
   maar de eigen keuzes van de gebruiker blijven (MT5-pad, deelnemen, risico, modus, dashboard, hub, AI aan/uit).
4. De draaiende .exe kan niet overschreven worden: die wordt hernoemd naar .old en de nieuwe gaat op zijn plek.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import urllib.request
import zipfile
from pathlib import Path

PROTECTED_PREFIXES = ("config/secrets.env", "data/", "logs/", "python/", "build/", ".venv/", ".git/")
KEEP_SETTINGS = ("deelnemen", "risk", "mode", "dashboard", "hub")
EXE = "Claude Gold Bot.exe"


def vtuple(v: str) -> tuple:
    out = []
    for part in str(v or "0").split("."):
        out.append(int(part) if part.isdigit() else 0)
    return tuple(out)


def current_version(root: Path) -> str:
    try:
        return (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0"


def hub_url(root: Path) -> str:
    try:
        return json.loads((root / "config" / "settings.json").read_text(encoding="utf-8")) \
            .get("deelnemen", {}).get("hub_url", "").rstrip("/")
    except Exception:
        return ""


def check(root: Path, opener=urllib.request.urlopen) -> dict:
    url = hub_url(root)
    if not url:
        return {"beschikbaar": False, "fout": "Geen hub-adres ingesteld (installatiehulp, stap Deelnemen)."}
    try:
        with opener(url + "/api/versie", timeout=10) as r:
            rel = json.loads(r.read().decode("utf-8") or "{}")
    except Exception as e:
        return {"beschikbaar": False, "fout": f"Hub niet bereikbaar ({type(e).__name__})."}
    cur = current_version(root)
    ok = bool(rel.get("versie")) and vtuple(rel["versie"]) > vtuple(cur) and rel.get("bestand") and rel.get("sha256")
    return {"beschikbaar": bool(ok), "huidig": cur, **rel}


def safe_name(name: str) -> str | None:
    """Pad binnen het pakket (zonder bovenmap 'Claude-Gold-Bot/'); None = weigeren."""
    n = name.replace("\\", "/")
    if n.startswith("Claude-Gold-Bot/"):
        n = n[len("Claude-Gold-Bot/"):]
    if not n or n.endswith("/") or n.startswith("/") or ":" in n or any(p == ".." for p in n.split("/")):
        return None
    return n


def merge_settings(new: dict, old: dict) -> dict:
    out = json.loads(json.dumps(new))
    for k in KEEP_SETTINGS:
        if k in old:
            out[k] = old[k]
    if old.get("broker", {}).get("terminal_path"):
        out.setdefault("broker", {})["terminal_path"] = old["broker"]["terminal_path"]
    if "enabled" in old.get("ai_trader", {}):        # AI aan/uit is een keuze van de deelnemer (installatiehulp)
        out.setdefault("ai_trader", {})["enabled"] = old["ai_trader"]["enabled"]
    return out


def apply_zip(zip_path: Path, root: Path) -> list[str]:
    changed = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            n = safe_name(info.filename)
            if n is None or any(n == p or n.startswith(p) for p in PROTECTED_PREFIXES):
                continue
            data = z.read(info)
            if n == "config/settings.json":
                p = root / n
                old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
                data = (json.dumps(merge_settings(json.loads(data.decode("utf-8")), old), indent=2, ensure_ascii=False)
                        + "\n").encode("utf-8")
            target = root / n
            if n == EXE:
                target = root / (EXE + ".new")
            elif n == "VERSION":
                continue                       # als laatste schrijven
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            changed.append(n)
        if "Claude-Gold-Bot/VERSION" in z.namelist() or "VERSION" in z.namelist():
            name = "Claude-Gold-Bot/VERSION" if "Claude-Gold-Bot/VERSION" in z.namelist() else "VERSION"
            (root / "VERSION").write_bytes(z.read(name))
            changed.append("VERSION")
    new_exe = root / (EXE + ".new")
    if new_exe.exists():
        cur, old = root / EXE, root / (EXE + ".old")
        try:
            if old.exists():
                old.unlink()
            if cur.exists():
                cur.rename(old)                # een draaiende .exe mag op Windows wel hernoemd worden
            new_exe.rename(cur)
        except OSError:
            pass                               # lukt het niet, dan bij de volgende start opnieuw
    return changed


def download_and_install(root: Path, rel: dict, opener=urllib.request.urlopen) -> str:
    url = hub_url(root)
    name = Path(rel["bestand"]).name
    dest = root / "data" / "update" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with opener(f"{url}/download/{name}", timeout=120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
            f.write(chunk)
    if h.hexdigest() != rel["sha256"].lower():
        dest.unlink(missing_ok=True)
        return "❌ Controle mislukt (SHA-256 klopt niet). Er is niets geïnstalleerd."
    changed = apply_zip(dest, root)
    shutil.rmtree(dest.parent, ignore_errors=True)
    return f"✅ Versie {rel['versie']} geïnstalleerd ({len(changed)} bestanden). De bot wordt herstart."


def cleanup_old_exe(root: Path) -> None:
    try:
        (root / (EXE + ".old")).unlink(missing_ok=True)
    except OSError:
        pass
