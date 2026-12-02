"""Tests for the IS 803:1976 tank rules and Table 7 wind girder extraction (tank.is803).

Run all dataset tests:  python -I scripts/run_tests.py
Set TANK_IS803_SOURCES=<dir holding is.803.1976.pdf> to also re-run extract.py against the scan.
"""
from __future__ import annotations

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
    def test_norm_letter_digit_swaps(self):
        self.assertEqual(extract.norm("75 x 75 x IO.0 mm"), "75 x 75 x 10.0 mm")
        self.assertEqual(extract.norm("100 X 1OOX10~0 mm"), "100 X 100X10~0 mm")
        self.assertEqual(extract.norm("36 rn diameter"), "36 m diameter")
        self.assertEqual(extract.norm("Z = 0·059 D2H"), "Z = 0.059 D2H")
        self.assertEqual(extract.norm("ISA 65 × 65 × 6"), "ISA 65 x 65 x 6")

    def test_angle_and_label(self):
        self.assertEqual(extract.angle("ISA 125x95x 10"), (125, 95, 10))
        self.assertEqual(extract.section((60, 60, 6)), "ISA 60X60X6")

    def test_z_values_one_decimal(self):
        # printed with one decimal: digits / 10, whatever the OCR did to the point
        self.assertEqual(extract.z_values(" 288.5 2960"), [288.5, 296.0])
        self.assertEqual(extract.z_values(" 67-5 70.6"), [67.5, 70.6])
        self.assertEqual(extract.z_values(" 217.6 224. 1"), [217.6, 224.1])
        self.assertEqual(extract.z_values(" 506- 7 518.9"), [506.7, 518.9])

    def test_b_rows(self):
        self.assertEqual(extract.b_row("b=lOOO - 2 166.7")[0], 1000)
        self.assertEqual(extract.b_row("b-l 000 2 082.9")[0], 1000)
        self.assertEqual(extract.b_row("o- 950 1931.8")[0], 950)
        self.assertEqual(extract.b_row("b= 1 050 2 239.1"), (1050, " 2 239.1"))
        self.assertIsNone(extract.b_row("b= 35G 504.6"))   # not a b of Table 7 -> skipped
        self.assertIsNone(extract.b_row("b= 275 504.6"))   # not a multiple of 50

    def test_table_rows_split_details(self):
        lines = ["ISA 65 × 65 × 6 27.2 28.4", "ISA 100 × 100× 6 63.8 66.8", "ISA 65 × 65 × 6 28·3 29.4"]
        rows = extract.table_rows(36, lines)
        self.assertEqual([(r["detail"], r["member"]) for r in rows],
                         [("B", "ISA 65X65X6"), ("B", "ISA 100X100X6"), ("C", "ISA 65X65X6")])

    def test_curb_angles(self):
        text = extract.norm("6.3.6.2 Minimum sizes of top curb angle shall be: a) Tanks up to and including 10 m "
                            "diameter 65x65x6.0 mm b) Tanks over 10 m and up to and including 65x65x8.0 mm 18 m "
                            "diameter c) Tanks over 18 rn and up to and including 75 x 75 x IO.0 mm 36 m diameter "
                            "d) Tanks over 36 m diameter 100 X 1OOX10~0 mm NOTE - Thickness")
        got = [(r["dMaxMm"], r["section"]) for r in extract.curb_angles(text)]
        self.assertEqual(got, [(10000, "ISA 65X65X6"), (18000, "ISA 65X65X8"), (36000, "ISA 75X75X10"),
                               (None, "ISA 100X100X10")])


class Consensus(unittest.TestCase):
    def test_two_of_three(self):
        self.assertEqual(generate.consensus({"textlayer": "8.3", "ppocr-v3": "8.3", "ppocr-v6": "8.8"}), ("8.3", 2))
        self.assertEqual(generate.consensus({"textlayer": "8.3", "ppocr-v6": "8.8"}), (None, 0))
        self.assertEqual(generate.consensus({"ppocr-v6": "8.8"}), (None, 0))

    def test_smooth(self):
        # Table 7 detail F: 335.2, 417.6, 504.6, 596.5, 693.2 -> second differences 4.6, 4.9, 4.8
        s = {250: 335.2, 300: 417.6, 350: 504.6, 400: 596.5, 450: 693.2}
        self.assertTrue(generate.smooth_ok(s, 350))
        self.assertFalse(generate.smooth_ok({**s, 350: 514.6}, 350))
        # quadratic extrapolation from 400, 350, 300: 3 x 596.5 - 3 x 504.6 + 417.6 = 693.3
        self.assertEqual(generate.expected(s, 450), 693.3)


class Committed(unittest.TestCase):
    def test_outputs_up_to_date(self):
        files, review = generate.build(OBS)
        for name, d in files.items():
            self.assertEqual((ROOT / "datasets" / f"{name}.json").read_text(encoding="utf-8"), generate.dump(d), name)
        self.assertEqual((HERE / "REVIEW.md").read_text(encoding="utf-8"), review)

    def test_known_values(self):
        rules = json.loads((ROOT / "datasets" / "rules.tank.json").read_text(encoding="utf-8"))
        c = rules["columns"]
        by = {r[0]: dict(zip(c, r)) for r in rules["rows"]}
        self.assertEqual(by["WIND GIRDER Z COEFFICIENT"]["value"], 0.059)
        self.assertEqual(by["TOP CURB ANGLE 3"]["section"], "ISA 75X75X10")
        self.assertEqual(by["STAIR RISE"]["value"], 200)
        # Fig. 9 Note 3 prints 8.5 m; the scan's text layer misreads it as 6.5 (both OCR readings: 8-5m)
        self.assertEqual(by["ROOF GIRDER LENGTH"]["value"], 8500)
        self.assertEqual((by["ROOF CENTRE COLUMN ONLY"]["dMaxMm"], by["ROOF CENTRE COLUMN ONLY"]["value"]), (15000, 1))
        self.assertEqual((by["ROOF RAFTER OUTER SPACING"]["value"], by["ROOF RAFTER INNER SPACING"]["value"],
                          by["ROOF RAFTER SPAN"]["value"]), (2000, 1750, 7500))
        wg = json.loads((ROOT / "datasets" / "preset.wind-girder.json").read_text(encoding="utf-8"))
        c = wg["columns"]
        by = {r[0]: dict(zip(c, r)) for r in wg["rows"]}
        self.assertEqual(by["D ISA 125X95X8"]["zCm3Shell6"], 296.0)
        self.assertEqual(by["E B 600"]["zCm3Shell6"], 1053.8)
        self.assertIsNone(by["E B 600"]["zCm3Shell5"])
        self.assertTrue(all(r[c.index("verifiedBy")].startswith("script:is803-") for r in wg["rows"]))

    @unittest.skipUnless(os.environ.get("TANK_IS803_SOURCES"), "TANK_IS803_SOURCES not set")
    def test_reextract_matches_committed(self):
        cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        obs = extract.extract(pathlib.Path(os.environ["TANK_IS803_SOURCES"]), cfg)
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t) / "o.csv"
            import csv  # noqa: PLC0415
            with open(p, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, extract.FIELDS, lineterminator="\n")
                w.writeheader()
                w.writerows(obs)
            self.assertEqual(p.read_text(encoding="utf-8"), OBS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
