"""Tests for the heads.blank extractor and generator.

Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402

DATASET = ROOT / "datasets" / "heads.blank.json"
OBS = HERE / "input" / "observations.csv"

KERNEL_BULLET = ("- **Blank and ordered thickness.** Db: hemispherical √(4/π·A_mid·(1 + thinning)) over the dish; "
                 "2:1 ellipsoidal 1.24·D + 2·sf; torispherical D + D/42 + 2·sf + (2/3)·rk; flat D + 2·sf; each + "
                 "`extraMm` (default 0). Ordered t = t / (1 − thinning) for dished heads (default thinning 0.10), t "
                 "for flat heads.\n")
HEADS_TS = ("export const DEFAULT_HEAD_BLANK: Readonly<HeadBlankFactors> = Object.freeze({\n  thinningPct: 0.1,\n"
            "  ellipFactor: 1.24,\n  toriDivisor: 42,\n  toriKnuckleFactor: 2 / 3,\n  extraMm: 0,\n});\n")


class Parsers(unittest.TestCase):
    def test_kernel_md(self):
        got = {o["factor"]: float(o["value"]) for o in extract.parse_kernel_md(KERNEL_BULLET)}
        self.assertEqual(got, {"thinningPct": 0.1, "ellipFactor": 1.24, "toriDivisor": 42.0,
                               "toriKnuckleFactor": 2 / 3, "extraMm": 0.0})

    def test_kernel_code(self):
        got = {o["factor"]: float(o["value"]) for o in extract.parse_kernel_code(HEADS_TS)}
        self.assertEqual(got["toriKnuckleFactor"], 2 / 3)   # '2 / 3' read as a fraction
        self.assertEqual(got["ellipFactor"], 1.24)

    def test_disagreement_leaves_the_factor_null(self):
        obs = extract.parse_kernel_md(KERNEL_BULLET) + extract.parse_kernel_code(HEADS_TS.replace("1.24", "1.2"))
        rows, review = generate.build(obs)
        ellip = dict(zip(generate.COLUMNS, rows[1]))
        self.assertIsNone(ellip["ellipFactor"])
        self.assertEqual(len(review), 1)


class GoldenRows(unittest.TestCase):
    """KERNEL §2.1: 2:1 ellipsoidal Db = 1.24·D + 2·sf; torispherical D + D/42 + 2·sf + (2/3)·rk; ordered
    t = t/(1 - 0.10) for dished heads, t for flat; extraMm default 0. Worked check for a 2:1 head, D = 2000 mm,
    sf = 50 mm: Db = 1.24 x 2000 + 2 x 50 + 0 = 2580 mm."""

    @classmethod
    def setUpClass(cls):
        d = json.loads(DATASET.read_text())
        cls.d = d
        cls.rows = {r[0]: dict(zip(d["columns"], r)) for r in d["rows"]}

    def test_factors(self):
        e, t, h, f = (self.rows[k] for k in ("head-ellip", "head-tori", "head-hemi", "head-flat"))
        self.assertEqual(e["ellipFactor"] * 2000 + 2 * 50 + e["extraMm"], 2580)
        self.assertEqual((t["toriDivisor"], t["toriKnuckleFactor"]), (42, 2 / 3))
        self.assertEqual([r["thinningPct"] for r in (h, e, t)], [0.1, 0.1, 0.1])
        self.assertIsNone(f["thinningPct"])          # flat heads are not thinned
        self.assertIsNone(h["ellipFactor"])           # factors a rule does not use are null

    def test_shape(self):
        self.assertEqual(self.d["kind"], "preset")
        self.assertEqual(list(self.rows), ["head-hemi", "head-ellip", "head-tori", "head-flat"])
        for r in self.rows.values():
            self.assertTrue(r["srcValue"] and r["rule"])


class Reproducible(unittest.TestCase):
    def test_generate_reproduces_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(OBS), str(t / "d.json"),
                            str(t / "r.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())


if __name__ == "__main__":
    unittest.main()
