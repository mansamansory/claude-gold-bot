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


if __name__ == "__main__":
    unittest.main()
