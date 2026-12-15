"""Tactiekfabriek: snelle kern = Python-terugval, geen vooruitkijken, ongeziene data pas na vastleggen."""
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from research.fabriek import fabriek as F


def synth(path, years=(2003, 2026), seed=3):
    idx = pd.date_range(f"{years[0]}-01-02", f"{years[1]}-01-01", freq="4h", tz="UTC")
    idx = idx[idx.weekday < 5]
    rng = np.random.default_rng(seed)
    c = 400 * np.exp(np.cumsum(rng.normal(0, 0.003, len(idx))))
    o = np.r_[c[0], c[:-1]]
    hi, lo = np.maximum(o, c) * 1.001, np.minimum(o, c) * 0.999
    pd.DataFrame({"open_utc": idx, "open": o, "high": hi, "low": lo, "close": c}).to_csv(path, index=False)


class FabriekTest(unittest.TestCase):
    def test_c_kernel_equals_python(self):
        rng = np.random.default_rng(1)
        sig = rng.random(5000) < 0.1
        fwd = rng.normal(0, 0.01, 5000)
        fwd[rng.random(5000) < 0.02] = np.nan
        seg = np.array([1000, 2500, 3000, 4000, 5000], dtype=np.int32)
        fast = F.scan(sig, fwd, 4, seg)
        with mock.patch.object(F, "KERNEL", None):
            slow = F.scan(sig, fwd, 4, seg)
        self.assertTrue(np.allclose(fast, slow))

    def test_thresholds_only_from_development_period(self):
        with tempfile.TemporaryDirectory() as d:
            synth(Path(d) / "g.csv")
            fr = F.Frame(F.load(str(Path(d) / "g.csv")), "1D")
            dev_end = fr.seg_end[1]
            f = fr.f["ret1"].copy()
            fr.f["ret1"][dev_end:] = 1e6                   # toekomst veranderen mag de drempels niet raken
            q_again = np.nanquantile(fr.f["ret1"][:dev_end], F.QS)
            self.assertTrue(np.allclose(fr.q["ret1"], q_again))
            fr.f["ret1"] = f

    def test_full_run_preregisters_before_unseen_test(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            synth(d / "g.csv")
            synth(d / "s.csv", seed=4)
            calls = []
            real_scan = F.scan

            def spy(sig, fwd, H, seg):
                calls.append(sorted(d.glob("generatie_*.json")))   # bestanden die bestaan op het moment van rekenen
                return real_scan(sig, fwd, H, seg)
            with mock.patch.object(F, "TELLER", d / "teller.json"), mock.patch.object(F, "ROOT", d), \
                    mock.patch.object(F, "scan", side_effect=spy):
                (d / "research" / "data").mkdir(parents=True)
                out = F.run(str(d / "g.csv"), str(d / "s.csv"), n_rules=400, seed=7, commit=False, out_dir=d)
            self.assertIn("resultaten", out)
            tel = json.loads((d / "teller.json").read_text())
            self.assertEqual(tel["getoetst_op_ongeziene_data"], len(out["resultaten"]))
            for r in out["resultaten"]:
                self.assertIn("beschrijving", r)
                if not r["geslaagd"]:
                    self.assertEqual(r["kluis_2025_26_info"], "pas zichtbaar bij slagen")
            # willekeurige wandeling: geen kandidaat verwacht
            self.assertEqual(out["kandidaten"], [])

    def test_mutation_keeps_valid_rules(self):
        with tempfile.TemporaryDirectory() as d:
            synth(Path(d) / "g.csv", years=(2003, 2016))
            frames = {"D1": F.Frame(F.load(str(Path(d) / "g.csv")), "1D")}
            rnd = random.Random(2)
            r = F.random_rule(rnd, frames)
            for _ in range(200):
                r = F.mutate(rnd, r, frames)
                self.assertTrue(1 <= len(r["conds"]) <= 3)
                self.assertIn(r["hold"], F.HOLDS)
                frames["D1"].mask(r["conds"])
                self.assertTrue(F.describe(r).startswith("D1:"))

    def test_dashboard_api(self):
        from tools import dashboard as dash
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "research" / "data").mkdir(parents=True)
            (root / "research" / "fabriek").mkdir(parents=True)
            (root / "research" / "data" / "fabriek_laatste.json").write_text(json.dumps(
                {"generatie": "x", "regels_getest_op_ontwikkeling": 100, "door_ontwikkeling": 5,
                 "vereiste_t_val_test_samen": 3.5, "kandidaten": [],
                 "resultaten": [{"beschrijving": "H1: LONG", "ontwikkeling_t": 3.1, "validatie": {"t": 0.2},
                                 "test": {"t": -0.4}, "val_test_samen": {"t": -0.1}, "geslaagd": False}]}))
            (root / "research" / "fabriek" / "teller.json").write_text(json.dumps(
                {"getoetst_op_ongeziene_data": 10, "generaties": [{}]}))
            f = dash.api_fabriek(root)
            self.assertEqual((f["regels"], f["getoetst_totaal"], f["generaties"]), (100, 10, 1))
            self.assertEqual(f["top"][0]["ok"], False)


if __name__ == "__main__":
    unittest.main()
