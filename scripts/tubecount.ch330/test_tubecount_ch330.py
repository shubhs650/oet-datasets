"""Tests for tubecount.ch330 (consensus and geometry rules, and the committed dataset).

Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import generate  # noqa: E402


class Rules(unittest.TestCase):
    def test_count_token_repairs(self):
        cases = {"1,098": "1098", "$2": "52", "32!": "321", "-133": "133", "": "", "13t": None, "4S4": "454",
                 "60 2": "602", "号": None}
        for text, want in cases.items():
            self.assertEqual(generate.count_token(text), want, text)

    def test_consensus_needs_two_and_a_majority(self):
        self.assertEqual(generate.consensus({"a": "50", "b": "50", "c": "", "d": None})[0], "50")
        self.assertIsNone(generate.consensus({"a": "86", "b": "86", "c": "98", "d": "98"})[0])  # tie
        self.assertIsNone(generate.consensus({"a": "24", "b": "", "c": "", "d": ""})[0])  # single reading
        top, agree, dissent = generate.consensus({"a": "688", "b": "889", "c": "688", "d": "688"})
        self.assertEqual((top, agree, dissent), ("688", ["a", "c", "d"], ["b"]))

    def test_frac(self):
        self.assertEqual(generate.frac("1-1/4"), 1.25)
        self.assertEqual(generate.frac("13/16"), 0.8125)
        self.assertEqual(generate.frac("8.07"), 8.07)

    def test_lattice_max_small_cases(self):
        # Square pitch 1, tubes of OD 0 inside a circle of radius 1: a centred lattice places the centre and
        # its 4 neighbours (5); an offset of half a pitch both ways places 4. The maximum is 5.
        self.assertEqual(generate.lattice_max(1.0, 1.0, "square"), 5)
        # Triangular pitch 1, radius 1: centre + 6 neighbours = 7 (hexagon).
        self.assertEqual(generate.lattice_max(1.0, 1.0, "triangular"), 7)
        # Radius below half a pitch: one tube at most.
        self.assertEqual(generate.lattice_max(0.4, 1.0, "square"), 1)


class DatasetFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / "datasets/tubecount.ch330.json").read_text(encoding="utf-8"))
        cls.c = cls.d["columns"]

    def col(self, row, name):
        return row[self.c.index(name)]

    def test_regenerates_identically(self):
        _, rows, _, _ = generate.build(HERE)
        self.assertEqual(rows, self.d["rows"])

    def test_keys_unique_and_provenance(self):
        keys = set()
        for r in self.d["rows"]:
            k = tuple(self.col(r, n) for n in ("shellIdIn", "odIn", "pitchIn", "layout", "passes"))
            self.assertNotIn(k, keys)
            keys.add(k)
            self.assertTrue(self.col(r, "srcValue"))
            self.assertEqual(self.col(r, "verifiedBy"), generate.VERIFIED_BY)
            self.assertIn(self.col(r, "passes"), (1, 2, 4, 6, 8))
            self.assertIn(self.col(r, "layout"), ("triangular", "square"))

    def test_mm_columns(self):
        for r in self.d["rows"]:
            self.assertAlmostEqual(self.col(r, "shellIdMm"), generate.frac(self.col(r, "shellIdIn")) * 25.4, 2)
            self.assertAlmostEqual(self.col(r, "odMm"), generate.frac(self.col(r, "odIn")) * 25.4, 3)
            self.assertAlmostEqual(self.col(r, "pitchMm"), generate.frac(self.col(r, "pitchIn")) * 25.4, 3)

    def test_counts_rise_with_shell_size(self):
        series = {}
        for r in self.d["rows"]:
            k = tuple(self.col(r, n) for n in ("odIn", "pitchIn", "layout", "passes"))
            series.setdefault(k, []).append((self.col(r, "shellIdMm"), self.col(r, "count")))
        for k, seq in series.items():
            counts = [n for _, n in sorted(seq)]
            self.assertEqual(counts, sorted(counts), k)

    def test_known_cells(self):
        # Cells every reading agrees on, spread over both pages (page, shell, tube, pitch, layout, passes, count).
        rows = {tuple(self.col(r, n) for n in ("shellIdIn", "odIn", "pitchIn", "layout", "passes")):
                self.col(r, "count") for r in self.d["rows"]}
        self.assertEqual(rows[("8.07", "5/8", "13/16", "triangular", 1)], 50)
        self.assertEqual(rows[("31", "5/8", "13/16", "triangular", 1)], 1098)
        self.assertEqual(rows[("42", "1", "1-1/4", "triangular", 8)], 816)


if __name__ == "__main__":
    unittest.main()
