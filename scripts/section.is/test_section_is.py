"""Tests for the section.is extraction rules (synthetic OCR lines) and generator.

datasets/section.is.json is not published yet (see REVIEW.md), so there is no dataset file to check.
Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
import sectiongen  # noqa: E402


class OcrNumbers(unittest.TestCase):
    def test_repairs(self):
        cases = {"31’1": "31.1", "II’8": "11.8", "IO*21": "10.21", "3-o": "3.0", "IS'0": "15.0", "8.0": "8.0",
                 "1 ,o": None, "&O": None, "x4": None, "": None}
        for tok, want in cases.items():
            self.assertEqual(extract.ocr_num(tok), want, tok)

    def test_split_numbers_joined(self):
        self.assertEqual(extract._join_split_numbers("6.0 I .45 1.45"), "6.0 I.45 1.45")


class MassArea(unittest.TestCase):
    def test_mass_then_area(self):
        # 0.785 x 30.8 = 24.18 -> mass 24.2 agrees within 1.5 % + 0.05
        self.assertEqual(extract.mass_area("24’2 30’8 200 100".split(), 0, 2), ("24.2", "30.8", 1))

    def test_area_then_mass(self):
        # SP 6(1) angle rows print thickness, area, mass: 0.785 x 2.95 = 2.32 -> 2.3
        self.assertEqual(extract.mass_area("3.0 2.95 2.3".split(), 1, 1), ("2.3", "2.95", 2))

    def test_misread_mass_rejected(self):
        # '13’0' printed for 15.0 with area 19.1 (0.785 x 19.1 = 14.99): rejected
        self.assertIsNone(extract.mass_area("13’0 19’1 150 75".split(), 0, 2))


class Angles(unittest.TestCase):
    def test_geometry(self):
        # 50 x 50 x 6: t (A + B - t) = 6 x 94 = 564 mm2; printed area 5.68 cm2 within 6 %
        self.assertTrue(extract._angle_ok("50", "50", "6.0", "5.68"))
        # area 8.18 cm2 read as a thickness fails
        self.assertFalse(extract._angle_ok("55", "55", "8.18", "6.4"))

    def test_thickness_label(self):
        self.assertEqual(extract._thickness_label("6.0"), "6")
        self.assertEqual(extract._thickness_label("6.5"), "6.5")


class Generator(unittest.TestCase):
    def test_runs_on_committed_observations_and_review_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            sectiongen.run(HERE / "input" / "observations.csv", HERE / "sources.json", generate.CONFIG,
                           t / "d.json", t / "v.json", t / "r.md", generate.EDITION_NOTE)
            d = json.loads((t / "d.json").read_text(encoding="utf-8"))
            self.assertEqual(d["name"], "section.is")
            for r in d["rows"]:
                self.assertTrue(r[3].endswith("agree: is808+sp6"), r)
            self.assertEqual((t / "r.md").read_text(encoding="utf-8"), (HERE / "REVIEW.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
