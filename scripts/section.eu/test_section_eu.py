"""Tests for section.eu (extraction rules on synthetic lines, and the committed dataset).

Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import pathlib
import sys
import unittest
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import generate  # noqa: E402
import sectiontests as st  # noqa: E402
from sections import eu_designation  # noqa: E402
from sectionsrc import pick_mass  # noqa: E402

DatasetFile = st.make_tests("section.eu", generate, eu_designation)


class Extraction(unittest.TestCase):
    def test_minimum_order_footnote_before_mass(self):
        # 'HE 1000 x 438 40 438 1026,0 ...': '40' is a footnote; 438 is confirmed by area 556,0 (0.785 x 556 = 436.5)
        toks = "40 438 1026,0 305,0 26,9 49,0 30 928,0 868,0 556,0 3,167".split()
        self.assertEqual(pick_mass(toks), ("438", "556,0"))

    def test_mass_first(self):
        # 'IPE 600 122 600,0 220,0 12,0 19,0 24 562,0 514,0 156,0': 0.785 x 156 = 122.5
        toks = "122 600,0 220,0 12,0 19,0 24 562,0 514,0 156,0".split()
        self.assertEqual(pick_mass(toks), ("122", "156,0"))

    def test_no_area_no_mass(self):
        # property tables print no area: nothing is taken from them
        self.assertIsNone(pick_mass("64,4 4893 268,7 7,72 7789 9,74 1997".split()))


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        DatasetFile.setUpClass()
        cls.rows = DatasetFile.rows

    def test_mass_increases_with_size_in_each_series(self):
        for series in ("IPE", "IPE A", "IPE O", "HEAA", "HEA", "HEB", "HEM", "UPN"):
            rows = [r for r in st.by_series(self.rows, series) if "X" not in r["designation"]]  # not IPE 750X137
            rows.sort(key=lambda r: st.number_in(r["designation"], r" (\d+)$"))
            masses = [r["kgPerM"] for r in rows]
            self.assertEqual(masses, sorted(masses), series)
            self.assertGreater(len(rows), 5, series)

    def test_he_variants_order(self):
        by_size = defaultdict(dict)
        for r in self.rows:
            if r["series"] in ("HEAA", "HEA", "HEB", "HEM"):
                by_size[r["designation"].split()[1]][r["series"]] = r["kgPerM"]
        for size, v in by_size.items():
            order = [v[s] for s in ("HEAA", "HEA", "HEB", "HEM") if s in v]
            self.assertEqual(order, sorted(order), size)

    def test_angles_match_their_geometry(self):
        n = 0
        for r in self.rows:
            if r["series"].startswith("L "):
                a, b, t = (float(x) for x in r["designation"][2:].split("X"))
                self.assertTrue(st.angle_geometry_ok(a, b, t, r["kgPerM"]), r["designation"])
                n += 1
        self.assertGreater(n, 20)


if __name__ == "__main__":
    unittest.main(verbosity=1)
