import json
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from strategy.ai_trader import AITrader, parse_decision, validate
from tests.test_core import FakeTG
from tests.test_multi_leg import EngineMultiLegTest

UTC = timezone.utc


def resp(obj, tin=3000, tout=500):
    return {"content": [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": "Hier: " + json.dumps(obj)}],
            "usage": {"input_tokens": tin, "output_tokens": tout}}


class ValidateTest(unittest.TestCase):
    def test_rules_enforced_in_code(self):
        p = 4000.0
        ok = validate({"actie": "BUY", "sl_afstand_usd": 20, "tp_afstand_usd": 40, "vertrouwen": 0.7, "reden": "x"}, p, 0.6)
        self.assertEqual(ok["actie"], "BUY")
        self.assertEqual(validate({"actie": "BUY", "sl_afstand_usd": 2, "tp_afstand_usd": 40, "vertrouwen": .9}, p, .6)["actie"], "NIETS")
        self.assertEqual(validate({"actie": "SELL", "sl_afstand_usd": 20, "tp_afstand_usd": 20, "vertrouwen": .9}, p, .6)["actie"], "NIETS")
        self.assertEqual(validate({"actie": "SELL", "sl_afstand_usd": 20, "tp_afstand_usd": 40, "vertrouwen": .4}, p, .6)["actie"], "NIETS")
        self.assertEqual(validate({"actie": "VERDUBBEL", "vertrouwen": 1}, p, .6)["actie"], "NIETS")
        self.assertEqual(validate(parse_decision("geen json"), p, .6)["actie"], "NIETS")
        self.assertEqual(validate(parse_decision('blabla {"actie":"CLOSE"} x'), p, .6)["actie"], "SLUIT")


class EngineAITest(unittest.TestCase):
    def test_ai_decision_becomes_protected_demo_order(self):
        e, b = EngineMultiLegTest.make(None)
        decision = {"actie": "BUY", "sl_afstand_usd": 10, "tp_afstand_usd": 20, "vertrouwen": 0.8, "reden": "test"}
        e.ai = AITrader({"regels": {"aan": False}, "enabled": True, "minuut": 0, "provider": "anthropic"}, e.db, e.tg, "sk-ant-test", post=lambda body: resp(decision))
        e.strategy.ai = e.ai
        e.strategy.r.evaluate = lambda *a, **k: e.strategy.g1w3.evaluate()
        now = datetime.now(UTC)
        with mock.patch("strategy.ai_trader.NY_TZ", timezone(timedelta(hours=0))):
            ny_ok = now.weekday() < 5 and not (16 <= now.hour < 18)
            self.assertTrue(e.startup())
            if not ny_ok:
                self.skipTest("buiten AI-uren (weekend/dagpauze) in UTC-test")
            e.step()                                   # vraagt de AI (draad)
            for _ in range(50):
                if not e.ai._busy:
                    break
                time.sleep(0.02)
            e.last_eval_candle = None
            e.step()                                   # beslissing → order
        self.assertEqual(len(b.sent_orders), 1)
        o = b.sent_orders[0]
        self.assertTrue(o["comment"].startswith("CGB-AI-"))
        self.assertAlmostEqual(o["tp"] - o["sl"], 30, delta=0.5)   # stop 10, doel 20 (rond de instap)
        self.assertIn("instap", e.ai.command("/ai"))
        e.last_eval_candle = None
        e.step()
        self.assertEqual(len(b.sent_orders), 1)        # geen nieuwe vraag binnen hetzelfde uur

    def test_brake_and_switch(self):
        e, b = EngineMultiLegTest.make(None)
        ai = AITrader({"enabled": True, "provider": "anthropic"}, e.db, FakeTG(), "sk-ant-x", post=lambda body: resp({}))
        self.assertTrue(ai.enabled)
        ai.check_brake([-1.0] * 8)
        self.assertTrue(ai.braked())
        self.assertFalse(ai.should_ask(datetime(2026, 12, 15, 15, 5, tzinfo=UTC)))
        ai.command("/ai aan")
        self.assertFalse(ai.braked())
        ai.command("/ai uit")
        self.assertFalse(ai.enabled)
        self.assertFalse(AITrader({"enabled": True, "provider": "anthropic"}, e.db, FakeTG(), "", post=None).enabled)   # zonder sleutel uit


if __name__ == "__main__":
    unittest.main()


class OllamaTest(unittest.TestCase):
    def test_local_provider_and_model_pull(self):
        import io
        e, b = EngineMultiLegTest.make(None)
        tg = FakeTG()
        calls = []

        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=0):
            url = req if isinstance(req, str) else req.full_url
            calls.append(url)
            if url.endswith("/api/tags"):
                return R(json.dumps({"models": [{"name": "llama3:8b"}] if len(calls) < 3 else [{"name": "qwen3:8b"}]}).encode())
            return R(b"{}")
        ai = AITrader({"enabled": True, "provider": "ollama"}, e.db, tg, None,
                      post=lambda body: resp({"actie": "NIETS", "vertrouwen": 0.2, "reden": "rustig"}))
        self.assertTrue(ai.enabled)                      # gratis: geen sleutel nodig
        self.assertEqual(ai.model, "qwen3:8b")
        st = ai.ensure_model(opener=opener)              # model ontbreekt → download op de achtergrond
        self.assertIn("gedownload", st)
        for _ in range(50):
            if not ai._pulling:
                break
            time.sleep(0.02)
        self.assertTrue(any(c.endswith("/api/pull") for c in calls))
        self.assertTrue(any("staat klaar" in m for m in tg.sent))
        self.assertEqual(ai.ensure_model(opener=opener), "model klaar")
        self.assertIn("gratis lokaal", ai.command("/ai"))

    def test_unreachable_ollama(self):
        e, b = EngineMultiLegTest.make(None)
        ai = AITrader({"enabled": True, "provider": "ollama", "ollama_url": "http://127.0.0.1:1"}, e.db, FakeTG(), None)
        self.assertIn("ollama.com", ai.ensure_model())


class OllamaContextTest(unittest.TestCase):
    """16-12-2026: Ollama knipte de invoer af op 2.048 tokens; het venster moet groot genoeg staan."""

    def test_num_ctx_sent(self):
        import json as _j
        from unittest import mock
        from strategy.ai_trader import AITrader
        from tests.test_core import FakeTG, make_engine
        e = make_engine()[0]
        ai = AITrader({"enabled": True, "provider": "ollama"}, e.db, FakeTG(), None)
        seen = {}

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return _j.dumps({"message": {"content": "{}"}, "prompt_eval_count": 7000}).encode()

        def fake(req, timeout=0):
            seen.update(_j.loads(req.data.decode()))
            return R()

        with mock.patch("urllib.request.urlopen", fake):
            out = ai._ollama_post({"system": "s", "messages": [{"role": "user", "content": "x"}]})
        self.assertGreaterEqual(seen["options"]["num_ctx"], 8192)
        self.assertEqual(out["usage"]["input_tokens"], 7000)
