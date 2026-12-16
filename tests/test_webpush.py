"""Pushmeldingen vergrendeld scherm (eigenaar 16-12-2026, iPhone): versleuteling, VAPID, abonnementen."""
import json
import tempfile
import unittest
from pathlib import Path

from core import webpush as w


@unittest.skipUnless(w.available(), "cryptography ontbreekt")
class WebPushTest(unittest.TestCase):
    def test_rfc8291_vector(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        eph = ec.derive_private_key(int.from_bytes(w.unb64u("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"),
                                    ec.SECP256R1())
        out = w.encrypt(b"When I grow up, I want to be a watermelon",
                        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                        "BTBZMqHH6r4Tts7J_aSIgg", salt=w.unb64u("DGv6ra1nlYgDCS1FRnbzlw"), eph=eph)
        self.assertEqual(w.b64u(out), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vC"
                         "YLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexS"
                         "gSxsj_Qulcy4a-fN")

    def test_vapid_signature_verifies(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        with tempfile.TemporaryDirectory() as d:
            k = w.keys(Path(d) / "k.json")
            self.assertEqual(w.keys(Path(d) / "k.json"), k)            # één keer gemaakt
            h = w.vapid_header("https://web.push.apple.com/abc", k, now=1_800_000_000)
            tok = h.split("t=")[1].split(",")[0]
            head, body, sig = tok.split(".")
            claims = json.loads(w.unb64u(body))
            self.assertEqual(claims["aud"], "https://web.push.apple.com")
            self.assertTrue(claims["sub"].startswith("https://"))
            raw = w.unb64u(sig)
            pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), w.unb64u(k["public"]))
            pub.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
                       f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256()))

    def test_subs_and_cleanup(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        ua = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        with tempfile.TemporaryDirectory() as d:
            sp, kp = Path(d) / "s.json", Path(d) / "k.json"
            self.assertFalse(w.add_sub({"endpoint": "http://x", "keys": {"p256dh": "a", "auth": "b"}}, sp))
            good = {"endpoint": "https://web.push.apple.com/1", "keys": {"p256dh": w.b64u(ua), "auth": w.b64u(b"1" * 16)}}
            gone = {**good, "endpoint": "https://web.push.apple.com/2"}
            self.assertTrue(w.add_sub(good, sp))
            self.assertTrue(w.add_sub(gone, sp))
            seen = []

            class R:
                def __init__(self, code): self.status = code
                def __enter__(self): return self
                def __exit__(self, *a): return False

            def opener(req, timeout):
                seen.append((req.full_url, dict(req.header_items())))
                if req.full_url.endswith("/2"):
                    import urllib.error
                    raise urllib.error.HTTPError(req.full_url, 410, "gone", {}, None)
                return R(201)
            codes = w.send_all({"title": "t", "body": "b"}, sp, kp, opener)
            self.assertEqual(codes, [201, 410])
            self.assertEqual([s["endpoint"] for s in w.load_subs(sp)], ["https://web.push.apple.com/1"])
            hdr = seen[0][1]
            self.assertEqual(hdr["Content-encoding"], "aes128gcm")
            self.assertTrue(hdr["Authorization"].startswith("vapid t="))

    def test_order_payload(self):
        p = w.order_payload("SELL", "AI", 3600.0, 3620.0, 3580.0, "18:00", "18:15", "NEER", "OP")
        self.assertIn("SELL XAUUSD (AI)", p["title"])
        self.assertIn("Instap 3600.00–3605.00 · SL 3620.00 · TP 3580.00", p["body"])
        self.assertIn("Geldig 18:00–18:15", p["body"])
        self.assertIn("tegen trend", p["body"])
        self.assertIn("ONBEWEZEN", p["body"])
