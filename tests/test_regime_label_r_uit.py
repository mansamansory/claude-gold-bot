"""Fout 18-12-2026: met R uit (besluit eigenaar 16-12) bleef het H1-regime staan → uurlabel vast op BEARISH.
Ook: positie_in_dagrange viel buiten 0–1 omdat het lopende uur niet in de afgeronde H1-candles zit."""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from core.models import Candle
from strategy.ai_trader import _levels, _movement
from strategy.multi_leg import MultiLegStrategy
from strategy.regime_r import BULL
from tests.test_multi_leg import flip_series

UTC = timezone.utc


class RegimeMetRUit(unittest.TestCase):
    def test_regime_wordt_bijgewerkt_ook_als_r_uit_staat(self):
        end = datetime(2026, 12, 18, 10, tzinfo=UTC)
        h1 = flip_series(end, up=True)
        m1 = [Candle(end - timedelta(minutes=1), h1[-1].close, h1[-1].close, h1[-1].close, h1[-1].close)]
        st = MultiLegStrategy({"r_enabled": False, "g1w3_enabled": False})
        sigs = st.evaluate_all(m1, m1, m1, h1, {})
        self.assertEqual(st.r.state["regime"], BULL)
        self.assertIsNotNone(st.r.state["omslag"])
        self.assertFalse(any(s.meta.get("leg") == "R" for s in sigs))   # R opent niets


class DagrangePositie(unittest.TestCase):
    def test_positie_binnen_0_en_1(self):
        t0 = datetime(2026, 12, 17, 0, tzinfo=UTC)
        h1 = [Candle(t0 + timedelta(hours=i), 3650.0, 3660.0, 3640.0, 3650.0) for i in range(40)]
        for px, want in ((3700.0, 1.0), (3600.0, 0.0), (3650.0, None)):
            tick = SimpleNamespace(bid=px, ask=px)
            pos = _movement(h1, tick)["positie_in_dagrange"]
            self.assertTrue(0.0 <= pos <= 1.0, pos)
            if want is not None:
                self.assertEqual(pos, want)
            lv = _levels(h1, tick)["vandaag"]
            self.assertGreaterEqual(lv["nu_onder_hoog_usd"], 0)
            self.assertGreaterEqual(lv["nu_boven_laag_usd"], 0)


if __name__ == "__main__":
    unittest.main()
