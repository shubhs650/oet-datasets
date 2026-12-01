"""Tests for section.is (extraction rules on synthetic OCR lines, and the committed dataset).

Run all dataset tests:  python -I scripts/run_tests.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
import sectiontests as st  # noqa: E402
from htmltables import sha256_file  # noqa: E402
from sections import is_designation  # noqa: E402

DatasetFile = st.make_tests("section.is", generate, is_designation)


class OcrNumbers(unittest.TestCase):
    def test_repairs(self):
        cases = {"31’1": "31.1", "II’8": "11.8", "IO*21": "10.21", "3-o": "3.0", "IS'0": "15.0", "8.0": "8.0",
                 "IOO": "100", "1 ,o": None, "&O": None, "x4": None, "": None, "MB": None}
        for tok, want in cases.items():
            self.assertEqual(extract.ocr_num(tok), want, tok)

    def test_dropped_decimal_point_variants(self):
        self.assertEqual(extract.num_variants("242"), ["242", "24.2", "2.42"])
        self.assertEqual(extract.num_variants("14"), ["14", "1.4"])
        self.assertEqual(extract.num_variants("30°8"), ["30.8"])
        self.assertEqual(extract.num_variants("1077"), ["1077", "107.7", "10.77"])

    def test_split_numbers_joined(self):
        self.assertEqual(extract._join_split_numbers("6.0 I .45 1.45"), "6.0 I.45 1.45")


class MassArea(unittest.TestCase):
    def test_mass_then_area(self):
        # 0.785 x 30.8 = 24.18 -> mass 24.2 agrees within 1.5 % + 0.05
        self.assertEqual(extract.mass_area("24’2 30’8 200 100".split(), 0, 2), ("24.2", "30.8", 1))

    def test_area_then_mass(self):
        # SP 6(1) angle rows print thickness, area, mass: 0.785 x 2.95 = 2.32 -> 2.3
        self.assertEqual(extract.mass_area("3.0 2.95 2.3".split(), 1, 1, orders="am"), ("2.3", "2.95", 2))
        self.assertIsNone(extract.mass_area("3.0 2.95 2.3".split(), 1, 1, orders="ma"))

    def test_misread_mass_rejected(self):
        # '13’0' printed for 15.0 with area 19.1 (0.785 x 19.1 = 14.99): rejected
        self.assertIsNone(extract.mass_area("13’0 19’1 150 75".split(), 0, 2))

    def test_dropped_decimal_restored_only_when_one_reading_fits(self):
        # '242 30°8' at size 200: only 24.2 fits 0.785 x 30.8 = 24.18
        self.assertEqual(extract.mass_area("242 30°8 100".split(), 0, 2, size=200), ("24.2", "30.8", 1))
        # '363 463' at size 300: 363/463 and 36.3/46.3 and 3.63/4.63 all fit the ratio; the size bound
        # (0.025 x 300 = 7.5 to 0.5 x 300 = 150 kg/m) leaves 36.3 only
        self.assertEqual(extract.mass_area("363 463 300".split(), 0, 2, size=300), ("36.3", "46.3", 1))
        # without a size the reading is ambiguous: refused
        self.assertIsNone(extract.mass_area("363 463 300".split(), 0, 2))

    def test_bare_small_integer_is_not_a_mass(self):
        # '65 65 x 5 6.25': the thickness 5 next to area 6.25 (0.785 x 6.25 = 4.9) is not a printed mass
        self.assertIsNone(extract.mass_area("5 6.25".split(), 0, 1, size=65))


class Beams(unittest.TestCase):
    def test_rows_and_heavier_rollings(self):
        lines = [(9, "HB 150 27’1 34’5 150 150 5’4"),
                 (9, "VI HB 150* 30’6 39’0 150 150 8’4"),     # * row: heavier rolling, labelled by mass
                 (8, "WB 600 134 170 600 250 11’2"),
                 (8, "WE 600 145 185 600 250 11’8"),           # same size again: also labelled by mass
                 (8, "LB(P) 100 8’6 11’0 100 50"),             # provisional: skipped
                 (7, "MB 300 86’9 111 500 180 10’2"),          # depth 500 contradicts size 300: skipped
                 (7, "MB 223 31’1 39’7 223 110")]              # size not a multiple of 5: skipped
        got = [(o["designation"], o["massText"], o["where"]) for o in extract.beams("t", lines)]
        self.assertEqual(got, [("ISHB 150", "27.1", "page 10"), ("ISHB 150 @ 30.6", "30.6", "page 10"),
                               ("ISWB 600", "134", "page 9")])

    def test_ocr_row_with_dropped_decimal(self):
        got = extract.beams("t", [(7, "MB 200 242 30°8 100 5.7 10'0")])
        self.assertEqual([(o["designation"], o["massText"], o["areaText"]) for o in got],
                         [("ISMB 200", "24.2", "30.8")])


class Angles(unittest.TestCase):
    def test_geometry(self):
        # 50 x 50 x 6: t (A + B - t) = 6 x 94 = 564 mm2; printed area 5.68 cm2 within 6 %
        self.assertTrue(extract._angle_ok("50", "50", "6.0", "5.68"))
        # area 8.18 cm2 read as a thickness fails
        self.assertFalse(extract._angle_ok("55", "55", "8.18", "6.4"))

    def test_thickness_label(self):
        self.assertEqual(extract._thickness_label("6.0"), "6")
        self.assertEqual(extract._thickness_label("6.5"), "6.5")

    def test_text_layer_rows(self):
        lines = ["L 2020x 3 0.9 1.12 20x20 3.0 4.0 0’59", "x4 I.1 1.45 4.0 0.63 0.63",
                 "L 100100x 6 9’2 11’7 IOOXIOO 6.0 8’5", "Xl0 14’9 19’0 10’0 2’84"]
        got = [(o["designation"], o["massText"]) for o in extract.angles("t", [(12, x) for x in lines])]
        # 20x20x3: 3 x 37 = 111 mm2 ~ 1.12 cm2; 20x20x4: 4 x 36 = 144 ~ 1.45; 100x100x6: 6 x 194 = 1164 ~ 11.7;
        # 100x100x10: 10 x 190 = 1900 ~ 19.0
        self.assertEqual(got, [("ISA 20X20X3", "0.9"), ("ISA 20X20X4", "1.1"),
                               ("ISA 100X100X6", "9.2"), ("ISA 100X100X10", "14.9")])

    def test_ocr_rows(self):
        lines = ["20 20 × 3 0·9 1·12 20 × 20 3·0 4:0",
                 "30 30 × 3 14 1·73 30 × 30 5-0 0·83",   # t column misread (R1 5.0): designation's 3 fits
                 "12 1.8 2·25 5.0 0·79",                 # 'x 5' lost; t column 5.0 with legs 30 x 30
                 "Z 100 100× 92 117 100 × 100 0.9 8.5",  # mass/area lost their points; no thickness fits
                 "125 95 × 6 10°1 12·9 125 × 95 6-0 0.6", "8× 13'4 170 8'0 3'80"]
        got = [(o["designation"], o["massText"]) for o in extract.angles("t", [(15, x) for x in lines])]
        # 30x30x3: 3 x 57 = 171 ~ 1.73; 30x30x5: 5 x 55 = 275 ~ 2.25 x 1.2 (fails 6 %) -> dropped;
        # 125x95x6: 6 x 214 = 1284 ~ 12.9; 125x95x8: 8 x 212 = 1696 ~ 17.0
        self.assertEqual(got, [("ISA 20X20X3", "0.9"), ("ISA 30X30X3", "1.4"),
                               ("ISA 125X95X6", "10.1"), ("ISA 125X95X8", "13.4")])

    def test_unknown_legs_not_carried_into_a_new_designation(self):
        lines = ["L 2020x 3 0.9 1.12 20x20 3.0", "L 2525X 3 1 .I 1.41 25 x", "x5 22 277 5.0 0.92"]
        got = [o["designation"] for o in extract.angles("t", [(12, x) for x in lines])]
        self.assertEqual(got, ["ISA 20X20X3"])


class CommittedReadings(unittest.TestCase):
    def test_ocr_inputs_match_sources_json(self):
        meta = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        inputs = [s for s in meta["sources"] if s.get("input")]
        self.assertEqual([s["id"] for s in inputs], ["is808ocr", "is808ocr6"])
        for s in inputs:
            self.assertEqual(sha256_file(HERE / s["input"]), s["inputSha256"], s["id"])
            self.assertEqual(s["derivedFrom"], "is808")

    def test_sp6_is_comparison_only(self):
        meta = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual([s["id"] for s in meta["sources"] if s.get("compareOnly")], ["sp6"])
        d = json.loads((HERE.parents[1] / "datasets" / "section.is.json").read_text(encoding="utf-8"))
        for r in d["rows"]:
            self.assertNotIn("sp6", r[d["columns"].index("srcValue")])


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        DatasetFile.setUpClass()
        cls.rows = DatasetFile.rows

    def test_mass_increases_with_size_in_each_series(self):
        for series in ("ISJB", "ISLB", "ISMB", "ISWB", "ISHB", "ISSC", "ISJC", "ISLC", "ISMC", "ISMCP"):
            rows = [r for r in st.by_series(self.rows, series) if "@" not in r["designation"]]
            rows.sort(key=lambda r: st.number_in(r["designation"], r" (\d+)$"))
            masses = [r["kgPerM"] for r in rows]
            self.assertEqual(masses, sorted(masses), series)
            self.assertGreaterEqual(len(rows), 4, series)

    def test_heavier_rolling_is_heavier_and_labelled_by_its_mass(self):
        plain = {r["designation"]: r["kgPerM"] for r in self.rows if "@" not in r["designation"]}
        n = 0
        for r in self.rows:
            m = re.fullmatch(r"(\S+ \d+) @ (\S+)", r["designation"])
            if m:
                self.assertEqual(float(m.group(2)), r["kgPerM"])
                if m.group(1) in plain:
                    self.assertGreater(r["kgPerM"], plain[m.group(1)], r["designation"])
                n += 1
        self.assertGreater(n, 10)

    def test_angles_match_their_geometry(self):
        n = 0
        for r in self.rows:
            if r["series"].startswith("ISA "):
                a, b, t = (float(x) for x in r["designation"][4:].split("X"))
                self.assertTrue(st.angle_geometry_ok(a, b, t, r["kgPerM"]), r["designation"])
                n += 1
        self.assertGreater(n, 100)


if __name__ == "__main__":
    unittest.main(verbosity=1)
