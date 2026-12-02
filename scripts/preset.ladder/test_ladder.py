"""Tests for preset.ladder (ladder and cage kg/m).

Run all dataset tests:  python -I scripts/run_tests.py
Set LADDER_SOURCES=<dir with the pinned snapshots> to also re-run extract.py against them.
"""
from __future__ import annotations

import csv
import json
import os
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402

OBS = HERE / "input" / "observations.csv"


class Parsing(unittest.TestCase):
    def test_frac(self):
        self.assertEqual(extract.frac("2 - 1/2"), 2.5)
        self.assertEqual(extract.frac("3/8"), 0.375)
        self.assertEqual(extract.frac("2 1/2"), 2.5)

    def test_cotterman_rows(self):
        text = ("3' 4 F4S 35 - - - 3'3\" F4W M4W 61 - - - 6'8\"\n"
                "10' 11 F11S 96 F11SC M11SC 156 10'3\" * F11W M11W 123 F11WC M11WC 226 13'8\"\n")
        rows = extract.F_ROW.findall(text)
        self.assertEqual(rows, [("3", "4", "4", "35", ""), ("10", "11", "11", "96", "156")])
        self.assertEqual(extract.C_ROW.findall("7'6\" C075 229"), [("7", "6", "C075", "229")])


class Arithmetic(unittest.TestCase):
    def test_slope(self):
        # y = 3 + 2x through (1, 5), (2, 7), (4, 11) -> 2
        self.assertAlmostEqual(generate.slope([(1, 5), (2, 7), (4, 11)]), 2.0)

    def test_lb_per_ft(self):
        # 1 lb/ft = 0.45359237 / 0.3048 = 1.488164 kg/m
        self.assertAlmostEqual(generate.LB_PER_FT, 1.488164, places=6)

    def test_members(self):
        # rails 2 x 0.0635 x 0.009525 = 0.00120968 m2; rung pi/4 x 0.01905^2 = 0.000285023 m2,
        # x 0.4572 / 0.3048 = 0.000427534 m2; (0.00120968 + 0.000427534) x 7850 = 12.852 kg/m
        m = {"railWidthIn": 2.5, "railThicknessIn": 0.375, "rungDiaIn": 0.75, "ladderWidthIn": 18, "rungSpacingIn": 12}
        self.assertAlmostEqual(generate.ladder_from_members(m, 7850), 12.852, places=3)


class Committed(unittest.TestCase):
    def test_outputs_up_to_date(self):
        d, review = generate.build(OBS)
        self.assertEqual((ROOT / "datasets" / "preset.ladder.json").read_text(encoding="utf-8"), generate.dump(d))
        self.assertEqual((HERE / "REVIEW.md").read_text(encoding="utf-8"), review)

    def test_rows(self):
        d = json.loads((ROOT / "datasets" / "preset.ladder.json").read_text(encoding="utf-8"))
        c = d["columns"]
        by = {r[0]: dict(zip(c, r)) for r in d["rows"]}
        self.assertEqual(set(by), {"STEEL FIXED LADDER", "STEEL LADDER CAGE"})
        for r in by.values():
            self.assertLessEqual(r["kgPerMLo"], r["kgPerM"])
            self.assertLessEqual(r["kgPerM"], r["kgPerMHi"])

    @unittest.skipUnless(os.environ.get("LADDER_SOURCES"), "LADDER_SOURCES not set")
    def test_reextract_matches_committed(self):
        cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        obs = extract.extract(pathlib.Path(os.environ["LADDER_SOURCES"]), cfg)
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t) / "o.csv"
            extract.write(obs, p)
            self.assertEqual(p.read_text(encoding="utf-8"), OBS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
