"""Naspeeltest volledige AI-keten (research/replay_ai_keten.py) op 1 week echte historische koersen.
Wordt overgeslagen als het historische databestand niet aanwezig is (bv. op de pc van de eigenaar)."""
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from research import replay_ai_keten as R


@unittest.skipUnless(Path(R.SRC).exists(), "historische M1-data niet aanwezig")
class ReplayChainTest(unittest.TestCase):
    def test_one_week_no_violations(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = R.main("2025-02-03", "2025-02-10", seed=3)
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("overtredingen: 0", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
