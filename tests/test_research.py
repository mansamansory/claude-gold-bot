import unittest

import numpy as np
import pandas as pd

from research.edge_scan import evaluate


class EdgeScanTest(unittest.TestCase):
    def _idx(self, n):
        return pd.date_range("2016-01-01", periods=n, freq="D", tz="UTC")

    def test_ruis_slaagt_niet(self):
        rng = np.random.default_rng(1)
        idx = self._idx(3000)
        r = evaluate("ruis", idx, rng.normal(0, 0.01, 3000), (idx[1800], idx[2400]))
        self.assertFalse(r["geslaagd"])

    def test_sterk_effect_slaagt_en_kiest_richting(self):
        rng = np.random.default_rng(2)
        idx = self._idx(3000)
        r = evaluate("short", idx, rng.normal(-0.002, 0.01, 3000), (idx[1800], idx[2400]))
        self.assertEqual(r["richting"], "SHORT")
        self.assertTrue(r["geslaagd"])


class S1AnyTest(unittest.TestCase):
    def test_block_ny_time_and_resolution_filter(self):
        from research.s1_any import blocks, same_resolution
        # H4-reeks waarvan het eerste jaar uit dagcandles bestaat → wordt weggefilterd
        d1 = pd.date_range("2015-01-05 22:00", periods=200, freq="D", tz="UTC")
        h4 = pd.date_range("2016-01-04 22:00", periods=2000, freq="4h", tz="UTC")
        idx = d1.append(h4)
        df = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5}, index=idx)
        f = same_resolution(df)
        self.assertGreaterEqual(f.index[0], pd.Timestamp("2016-01-01", tz="UTC"))
        b = blocks(f)
        h = pd.DatetimeIndex(b.t0).tz_convert("America/New_York").hour
        self.assertTrue(((h >= 17) & (h < 21)).all())
        self.assertTrue((b.r > 0).all())


if __name__ == "__main__":
    unittest.main()
