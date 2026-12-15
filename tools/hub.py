"""Hoofd-engine (hub) van de beheerder: ontvangt gedeelde gegevens van deelnemende bots (opdracht 14-12-2026).

- Luistert op poort 8790, maar accepteert ALLEEN verbindingen van deze pc zelf en uit het eigen Tailscale-netwerk
  (100.64.0.0/10). Niets staat open naar internet.
- Bewaart alles in data/hub.sqlite per anonieme deelnemercode; dubbel ontvangen = één keer opgeslagen.
- Biedt updates aan (data/hub_release.json: {"versie": "1.2.0", "notities": "..."}); deelnemers kiezen zelf.
- Weigert berichten > 2 MB en codes die niet op een deelnemercode lijken. Voert NOOIT iets uit wat binnenkomt.
Gebruik: python tools/hub.py            (start de hub)
         python tools/hub.py --rapport  (overzicht per deelnemer en per poot)
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.dashboard_auth import allowed_client  # noqa: E402

PORT, MAX_BODY = 8790, 2_000_000
CODE = re.compile(r"^[0-9a-f]{8,32}$")
RELEASE = re.compile(r"^/download/(Claude-Gold-Bot-\d+\.\d+\.\d+\.zip)$")
SCHEMA = """
CREATE TABLE IF NOT EXISTS deelnemers (code TEXT PRIMARY KEY, eerst TEXT, laatst TEXT, versie TEXT, strategie TEXT,
  broker TEXT, modus TEXT, risico_pct REAL, max_posities INTEGER, uploads INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS records (code TEXT, soort TEXT, sleutel TEXT, data TEXT, ontvangen TEXT,
  PRIMARY KEY(code, soort, sleutel));
"""


class Hub:
    def __init__(self, db_path: Path):
        self.path = db_path
        self.lock = threading.Lock()
        from data.db import SafeConnection      # gedeeld door de aanvraag-threads van de server
        self.conn = SafeConnection(sqlite3.connect(str(db_path), check_same_thread=False, timeout=15))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def release(self) -> dict:
        p = self.path.parent / "hub_release.json"
        try:
            return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except Exception:
            return {}

    def upload(self, payload: dict) -> tuple[int, dict]:
        code = str(payload.get("code", ""))
        if not CODE.match(code):
            return 400, {"fout": "ongeldige deelnemercode"}
        recs = payload.get("records") or []
        if not isinstance(recs, list) or len(recs) > 5000:
            return 400, {"fout": "ongeldige records"}
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.lock:
            c = self.conn
            c.execute("INSERT OR IGNORE INTO deelnemers(code, eerst) VALUES(?,?)", (code, now))
            c.execute("UPDATE deelnemers SET laatst=?, versie=?, strategie=?, broker=?, modus=?, risico_pct=?, "
                      "max_posities=?, uploads=uploads+1 WHERE code=?",
                      (now, str(payload.get("versie"))[:20], str(payload.get("strategie"))[:60],
                       str(payload.get("broker"))[:80], str(payload.get("modus"))[:20],
                       _num(payload.get("risico_pct")), _num(payload.get("max_posities")), code))
            n = 0
            for r in recs:
                if not isinstance(r, dict):
                    continue
                cur = c.execute("INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)",
                                (code, str(r.get("soort"))[:30], str(r.get("sleutel"))[:80],
                                 json.dumps(r.get("data"), ensure_ascii=False)[:20000], now))
                n += cur.rowcount
            c.commit()
        rel = self.release()
        return 200, {"ok": True, "opgeslagen": n, "nieuwste_versie": rel.get("versie"), "notities": rel.get("notities", "")}

    def report(self) -> str:
        c = self.conn
        L = ["HOOFD-ENGINE — deelnemers"]
        for code, laatst, versie, strat, broker, n in c.execute(
                "SELECT code, laatst, versie, strategie, broker, uploads FROM deelnemers ORDER BY laatst DESC"):
            L.append(f"  {code}: laatst {laatst}, v{versie}, {strat}, {broker}, {n} uploads")
        L.append("Resultaten per poot (bottrades, R):")
        legs: dict = {}
        for (d,) in c.execute("SELECT data FROM records WHERE soort='bottrade'"):
            x = json.loads(d)
            if x.get("resultaat_R") is not None:
                legs.setdefault(x.get("poot") or "?", []).append(x["resultaat_R"])
        for leg, rs in sorted(legs.items()):
            L.append(f"  {leg}: n {len(rs)}, gem {sum(rs) / len(rs):+.2f}R, totaal {sum(rs):+.1f}R")
        man = [json.loads(d).get("resultaat_R") for (d,) in c.execute("SELECT data FROM records WHERE soort='handmatig'")]
        man = [m for m in man if m is not None]
        if man:
            L.append(f"Handmatige trades: n {len(man)}, gem {sum(man) / len(man):+.2f}R")
        return "\n".join(L)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def make_handler(hub: Hub):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, obj: dict):
            b = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if not allowed_client(self.client_address[0]):
                return self._send(403, {"fout": "alleen via Tailscale"})
            if self.path == "/api/versie":
                return self._send(200, hub.release())
            m = RELEASE.match(self.path)
            if m:                                      # updatepakket (alleen bestanden uit data/releases)
                f = hub.path.parent / "releases" / m.group(1)
                if not f.exists():
                    return self._send(404, {"fout": "pakket niet gevonden"})
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.end_headers()
                with open(f, "rb") as fh:
                    shutil.copyfileobj(fh, self.wfile)
                return None
            if self.path == "/api/gezond":
                return self._send(200, {"ok": True})
            return self._send(404, {"fout": "onbekend"})

        def do_POST(self):
            if not allowed_client(self.client_address[0]):
                return self._send(403, {"fout": "alleen via Tailscale"})
            if self.path != "/api/upload":
                return self._send(404, {"fout": "onbekend"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(413, {"fout": "te groot of leeg"})
            try:
                payload = json.loads(self.rfile.read(n).decode("utf-8"))
            except Exception:
                return self._send(400, {"fout": "geen geldige JSON"})
            code, obj = hub.upload(payload if isinstance(payload, dict) else {})
            return self._send(code, obj)
    return H


def main() -> int:
    hub = Hub(ROOT / "data" / "hub.sqlite")
    if "--rapport" in sys.argv:
        print(hub.report())
        return 0
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(hub))
    print(f"Hoofd-engine draait op poort {PORT} (alleen deze pc + Tailscale).")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
