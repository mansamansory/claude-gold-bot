"""Web Push naar de telefoon-app (eigenaar 16-12-2026: meldingen ook op het vergrendelde scherm van de iPhone).

Standaarden: VAPID (RFC 8292) en berichtversleuteling aes128gcm (RFC 8291/8188). Alleen het pakket `cryptography`
is nodig; verzenden gaat via urllib. Sleutels en abonnementen staan in data/ (niet in Git):
  data/push_vapid.json         — eigen VAPID-sleutelpaar (privésleutel blijft op de pc)
  data/push_abonnementen.json  — abonnementen van de telefoon(s) (endpoint + sleutels)
Meldingen zijn alleen informatief: ze openen nooit een order.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import struct
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
KEYS = ROOT / "data" / "push_vapid.json"
SUBS = ROOT / "data" / "push_abonnementen.json"
SUBJECT = "https://github.com/mansamansory/claude-gold-bot"
_lock = threading.Lock()


def available() -> bool:
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _ec():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec


def keys(path: Path = KEYS) -> dict:
    """Eigen VAPID-sleutelpaar; wordt één keer gemaakt."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    from cryptography.hazmat.primitives import serialization
    ec = _ec()
    priv = ec.generate_private_key(ec.SECP256R1())
    raw_priv = priv.private_numbers().private_value.to_bytes(32, "big")
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    k = {"private": b64u(raw_priv), "public": b64u(pub)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(k), encoding="utf-8")
    return k


def _priv(k: dict):
    ec = _ec()
    return ec.derive_private_key(int.from_bytes(unb64u(k["private"]), "big"), ec.SECP256R1())


def vapid_header(endpoint: str, k: dict, now: float | None = None) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    u = urlparse(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int((now or time.time()) + 12 * 3600),
                            "sub": SUBJECT}, separators=(",", ":")).encode())
    der = _priv(k).sign(f"{head}.{body}".encode(), _ec().ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={head}.{body}.{sig}, k={k['public']}"


def encrypt(payload: bytes, p256dh: str, auth: str, salt: bytes | None = None, eph=None) -> bytes:
    """aes128gcm-inhoud volgens RFC 8291 (één record)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ec = _ec()
    ua_pub = unb64u(p256dh)
    secret = unb64u(auth)
    eph = eph or ec.generate_private_key(ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = HKDF(hashes.SHA256(), 32, secret, b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    salt = salt or os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!IB", 4096, len(as_pub)) + as_pub + ct


def load_subs(path: Path = SUBS) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except (OSError, ValueError):
        return []


def add_sub(sub: dict, path: Path = SUBS) -> bool:
    ep = str(sub.get("endpoint", ""))
    ks = sub.get("keys") or {}
    if not ep.startswith("https://") or not ks.get("p256dh") or not ks.get("auth") or len(ep) > 1000:
        return False
    with _lock:
        subs = [s for s in load_subs(path) if s.get("endpoint") != ep]
        subs.append({"endpoint": ep, "keys": {"p256dh": str(ks["p256dh"]), "auth": str(ks["auth"])},
                     "sinds": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(subs[-5:]), encoding="utf-8")     # max. 5 apparaten
    return True


def _remove(ep: str, path: Path = SUBS) -> None:
    with _lock:
        path.write_text(json.dumps([s for s in load_subs(path) if s.get("endpoint") != ep]), encoding="utf-8")


_CTX = None


def ssl_context():
    """Certificaatcontrole die ook op Windows werkt: Windows-Python vindt niet altijd de rootcertificaten van
    Apple's pushserver (CERTIFICATE_VERIFY_FAILED, 16-12-2026). Voorkeur: truststore (laat Windows zelf controleren),
    anders certifi, anders de standaard. Controle blijft altijd AAN."""
    global _CTX
    if _CTX is None:
        import ssl
        try:
            import truststore
            _CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        except ImportError:
            try:
                import certifi
                _CTX = ssl.create_default_context(cafile=certifi.where())
            except ImportError:
                _CTX = ssl.create_default_context()
    return _CTX


def _urlopen(req, timeout):
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


def send_one(sub: dict, data: dict, k: dict, opener=None) -> int:
    body = encrypt(json.dumps(data, ensure_ascii=False).encode(), sub["keys"]["p256dh"], sub["keys"]["auth"])
    req = urllib.request.Request(sub["endpoint"], data=body, method="POST", headers={
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "900",
        "Urgency": "high", "Authorization": vapid_header(sub["endpoint"], k)})
    opener = opener or _urlopen
    try:
        with opener(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def send_all(data: dict, subs_path: Path = SUBS, keys_path: Path = KEYS, opener=None) -> list[int]:
    if not available():
        return []
    subs = load_subs(subs_path)
    if not subs:
        return []
    k = keys(keys_path)
    codes = []
    for s in subs:
        try:
            code = send_one(s, data, k, opener)
        except Exception as e:                       # netwerk: nooit de bot hinderen
            log.warning("Push mislukt: %r", e)
            code = -1
        if code in (404, 410):                       # abonnement verlopen → opruimen
            _remove(s["endpoint"], subs_path)
        elif code >= 300 or code < 0:
            log.warning("Push: antwoord %s van %s", code, urlparse(s["endpoint"]).netloc)
        codes.append(code)
    return codes


def send_async(data: dict) -> None:
    threading.Thread(target=send_all, args=(data,), daemon=True).start()


def order_payload(side: str, leg: str, price: float, sl: float | None, tp: float | None, when_nl: str,
                  until_nl: str, trend_kort: str = "—", trend_mid: str = "—") -> dict:
    stop = abs(price - sl) if sl else 0.0
    band = 0.25 * stop
    lo, hi = (price - band, price) if side == "BUY" else (price, price + band)
    tegen = (side == "BUY" and trend_mid == "NEER") or (side == "SELL" and trend_mid == "OP")
    body = (f"Instap {lo:.2f}–{hi:.2f} · SL {sl:.2f} · TP {tp:.2f}" if sl and tp else f"Instap {price:.2f}")
    body += f"\nGeldig {when_nl}–{until_nl} · trend {trend_kort}/{trend_mid}"
    if tegen:
        body += " ⚠️ tegen trend"
    body += "\nONBEWEZEN · demo — bot handelt dit zelf al"
    return {"title": f"🔔 {side} XAUUSD ({leg})", "body": body, "tag": f"cgb-{when_nl}-{side}", "url": "/m"}
