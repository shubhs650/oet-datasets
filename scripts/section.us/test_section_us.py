"""Tests for section.us (extraction rules on synthetic lines, and the committed dataset).

Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import pathlib
import sys
import unittest
from decimal import Decimal
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
import sectiontests as st  # noqa: E402
from sections import us_designation  # noqa: E402

DatasetFile = st.make_tests("section.us", generate, us_designation)


def _inches(label: str) -> float:
    return float(sum(Fraction(p) for p in label.split("-")))


class Extraction(unittest.TestCase):
    def test_summary_segments(self):
        segs = extract._am_summary_segments("C 380 x 74 60 50.4 C 12 x 30 25 20.7")
        self.assertEqual(segs, [("C", ["380", "x", "74", "60", "50.4"]), ("C", ["12", "x", "30", "25", "20.7"])])
        self.assertEqual(extract._am_summary_segments("S 24 121 106"), [("S", ["24", "121", "106"])])

    def test_float_text(self):
        self.assertEqual(extract._float_text(335.0), "335")
        self.assertEqual(extract._float_text(10.5), "10.5")
        self.assertEqual(extract._float_text(17.25), "17.25")

    def test_angle_key(self):
        self.assertEqual(extract._angle_key("203", "203", "19.0"), extract._angle_key("203", "203", "19"))


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        DatasetFile.setUpClass()
        cls.rows = DatasetFile.rows

    def test_label_weight_is_the_mass(self):
        # W/S/HP/C/MC labels carry the nominal weight in lb/ft: W8X31 -> 31 lb/ft -> 46.133 kg/m
        n = 0
        for r in self.rows:
            if r["series"] in ("W", "S", "HP", "C", "MC"):
                w = Decimal(r["designation"].split("X")[1])
                self.assertEqual(r["kgPerM"], st.lb_ft_to_kg_m(w), r["designation"])
                n += 1
        self.assertGreater(n, 300)

    def test_angles_match_their_geometry(self):
        n = 0
        for r in self.rows:
            if r["series"].startswith("L "):
                a, b, t = (_inches(x) * 25.4 for x in r["designation"][1:].split("X"))
                self.assertTrue(st.angle_geometry_ok(a, b, t, r["kgPerM"]), r["designation"])
                n += 1
        self.assertGreater(n, 50)


if __name__ == "__main__":
    unittest.main(verbosity=1)
