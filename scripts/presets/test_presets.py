"""Tests for the preset / rules.supports extraction and generation.

Run all dataset tests:  python -I scripts/run_tests.py
(or this file:          python -I scripts/presets/test_presets.py)
Set PRESETS_SOURCES=<dir with the pinned snapshots> to also re-run extract.py against the real sources.
"""
from __future__ import annotations

import csv
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
from doctext import dedouble  # noqa: E402

NAMES = ["preset.insulation", "preset.fireproofing", "preset.packing", "preset.demister", "preset.platform",
         "preset.trays", "preset.cladding", "preset.handrail", "preset.otl-clearance", "rules.supports"]


def _o(value, bound="nominal", source="a", key="K", dataset="preset.x", column="kgPerM3"):
    return {"dataset": dataset, "key": key, "column": column, "value": str(value), "unit": "kg/m3",
            "bound": bound, "source": source, "srcText": f"{value}", "where": "test"}


class Numbers(unittest.TestCase):
    def test_parse_number(self):
        self.assertEqual(extract.parse_number("1.000", "de"), 1000.0)   # Raschig: thousands separator
        self.assertEqual(extract.parse_number("0,5", "de"), 0.5)
        self.assertEqual(extract.parse_number("1 1/2"), 1.5)
        self.assertEqual(extract.parse_number("3/16"), 0.1875)
        self.assertEqual(extract.parse_number("62.427"), 62.427)

    def test_units(self):
        # 15 lb/ft3 x 0.45359237 / 0.3048^3 = 15 x 16.018463 = 240.277 kg/m3
        self.assertAlmostEqual(15 * extract.UNITS["lb/ft3"][1], 240.277, places=3)
        # 9.1 lb/ft2 x 0.45359237 / 0.3048^2 = 9.1 x 4.882428 = 44.430 kg/m2
        self.assertAlmostEqual(9.1 * extract.UNITS["lb/ft2"][1], 44.430, places=3)
        # 1.0 kN/m2 / 9.80665 m/s2 = 101.972 kg/m2
        self.assertAlmostEqual(1.0 * extract.UNITS["kN/m2"][1], 101.972, places=3)

    def test_dedouble(self):
        self.assertEqual(dedouble("2255xx00,,55 338855 51.000"), "25x0,5 385 51.000")
        self.assertEqual(dedouble("Size Weight"), "Size Weight")


class Extract(unittest.TestCase):
    def test_value_must_match_once(self):
        spec = {"file": "f", "type": "value", "pattern": r"Density (?P<v>\d+) kg/m3", "dataset": "preset.x",
                "key": "K", "column": "kgPerM3", "unit": "kg/m3"}
        rows = extract.run_extract(spec, ["Nominal Density 100 kg/m3 EN"], "s")
        self.assertEqual((rows[0]["value"], rows[0]["bound"], rows[0]["source"]), ("100", "nominal", "s"))
        with self.assertRaises(ValueError):
            extract.run_extract(spec, ["Density 100 kg/m3 and Density 120 kg/m3"], "s")
        with self.assertRaises(ValueError):
            extract.run_extract(spec, ["nothing here"], "s")

    def test_zip_pairs_labels_and_values(self):
        page = "FLEXIRING\nmm 16 25 38\nBulk weight kg/m3 535 325 208"
        spec = {"file": "f", "type": "zip", "after": "FLEXIRING", "labels": r"^mm (?P<row>[\d ]+)$",
                "values": r"^Bulk weight kg/m3 (?P<row>[\d ]+)$", "take": 2, "dataset": "preset.packing",
                "key": "PALL RING {label} METAL", "column": "kgPerM3", "unit": "kg/m3"}
        rows = extract.run_extract(spec, [page], "kg")
        self.assertEqual([(r["key"], r["value"]) for r in rows],
                         [("PALL RING 16 METAL", "535"), ("PALL RING 25 METAL", "325")])

    def test_findall_lines_with_region(self):
        page = "Pall-Ring\n25 75 54.600\n90 50 1.240\nSaddle\n1 70 36.600"
        spec = {"file": "f", "type": "findall", "lines": True, "after": r"^Pall-Ring$", "before": r"^Saddle$",
                "pattern": r"^(?P<label>\d+) (?P<v>\d+) ", "dataset": "preset.packing",
                "key": "PALL RING {label} PLASTIC", "column": "kgPerM3", "unit": "kg/m3"}
        self.assertEqual([r["key"] for r in extract.run_extract(spec, [page], "r")],
                         ["PALL RING 25 PLASTIC", "PALL RING 90 PLASTIC"])


class Aggregate(unittest.TestCase):
    def test_median_of_nominal(self):
        a = generate.aggregate([_o(325, source="kg"), _o(385, source="r"), _o(460, source="r")], 1)
        self.assertEqual((a["value"], a["lo"], a["hi"], a["nSources"]), (385, 325, 460, 2))
        self.assertEqual(a["basis"], "median of 3 published nominal values")

    def test_limits_used_only_without_nominal(self):
        a = generate.aggregate([_o(240.277, "max")], 1)
        self.assertEqual((a["value"], a["basis"]), (240.3, "published upper limit"))
        a = generate.aggregate([_o(100, "min"), _o(128.148)], 1)
        self.assertEqual((a["value"], a["lo"], a["hi"]), (128.1, 100, 128.1))   # nominal wins; range keeps min

    def test_handrail_formula(self):
        # 4.0 kg/m x (2 rails + 1066.8 / 2438.4) = 4.0 x 2.4375 = 9.75 kg/m
        self.assertAlmostEqual(generate.handrail_kg_per_m(4.0, 1066.8, 2438.4), 9.75, places=9)
        self.assertEqual(generate.nps_label("1 1/2"), "1-1/2")


class GoldenRows(unittest.TestCase):
    """Hand-derived from the cited pages (see SOURCE.md)."""

    @classmethod
    def setUpClass(cls):
        cls.d = {n: json.loads((ROOT / "datasets" / f"{n}.json").read_text()) for n in NAMES}

    def row(self, name, key):
        d = self.d[name]
        return dict(zip(d["columns"], next(r for r in d["rows"] if r[0] == key)))

    def test_cementitious_fireproofing(self):
        # Pyrocrete 241: 55 lb/ft3 = 881.0 kg/m3; Fendolite MII: 775 kg/m3; median = (881.0 + 775) / 2 = 828.0
        r = self.row("preset.fireproofing", "CEMENTITIOUS")
        self.assertEqual((r["kgPerM3"], r["kgPerM3Lo"], r["kgPerM3Hi"], r["nSources"]), (828, 775, 881, 2))

    def test_pall_ring_25_metal(self):
        # Koch-Glitsch FLEXIRING 25 mm 325; Raschig Pall-Ring 25x0,5 385 and 25x0,6 460 -> median 385
        self.assertEqual(self.row("preset.packing", "PALL RING 25 METAL")["kgPerM3"], 385)

    def test_grating(self):
        # McNichols GW 1-1/4" x 3/16" 19-W-4: 9.1 lb/sf x 4.882428 = 44.43 kg/m2
        self.assertEqual(self.row("preset.platform", "BAR GRATING 1-1/4 X 3/16 IN 19-W-4")["kgPerM2"], 44.43)
        self.assertEqual(self.row("preset.platform", "BAR GRATING 30X3 MM 30X100")["kgPerM2"], 23.6)

    def test_cladding(self):
        # 0.016 in = 0.4064 mm; x 2700 kg/m3 = 1.097 kg/m2
        r = self.row("preset.cladding", "ALUMINIUM 0.016 IN")
        self.assertEqual((r["thicknessMm"], r["kgPerM2"]), (0.4064, 1.097))

    def test_handrail(self):
        # NPS 1-1/2 sch 40 published masses 4.038, 4.0448 (2.718 lb/ft), 4.05 -> median 4.0448 kg/m
        # 4.0448 x (2 + 1066.8 / 2438.4) = 4.0448 x 2.4375 = 9.859 kg/m
        r = self.row("preset.handrail", "PIPE RAILING 1-1/2 SCH 40")
        self.assertEqual((r["pipeKgPerM"], r["kgPerM"]), (4.0448, 9.859))

    def test_trays_and_demister(self):
        self.assertEqual(self.row("preset.trays", "GENERIC")["kgPerM2"], 102.0)   # 1.0 kN/m2 = 101.97
        self.assertEqual(self.row("preset.demister", "METAL MESH 144")["kgPerM3"], 144)

    def test_supports_rules(self):
        r = self.row("rules.supports", "SKIRT ANCHOR CHAIRS 2")
        self.assertEqual((r["odMaxMm"], r["value"], r["unit"]), (2000, 8, "count"))
        self.assertEqual(self.row("rules.supports", "SKIRT ANCHOR CHAIRS 4")["odMaxMm"], None)
        self.assertEqual(self.row("rules.supports", "SKIRT BASE RING WIDTH PER OD")["value"], 0.08)
        r = self.row("preset.otl-clearance", "FIXED")
        self.assertEqual((r["idBreakMm"], r["clearanceSmallMm"], r["clearanceLargeMm"]), (600, 16, 24))


class KernelContract(unittest.TestCase):
    """docs/DATASETS.md §3 of oet-tonnage: preset group keyed by `key`; units kg/mm; kind preset."""

    def test_shape(self):
        for n in NAMES:
            d = json.loads((ROOT / "datasets" / f"{n}.json").read_text())
            self.assertEqual(d["columns"][0], "key", n)
            self.assertEqual(d["units"], {"mass": "kg", "length": "mm"}, n)
            self.assertEqual(d["kind"], "preset", n)
            keys = [str(r[0]).upper() for r in d["rows"]]
            self.assertEqual(len(keys), len(set(keys)), n)
            for r in d["rows"]:
                self.assertEqual(len(r), len(d["columns"]), n)
                self.assertTrue(r[d["columns"].index("srcValue")], n)
                for c, v in zip(d["columns"], r):
                    if c in ("kgPerM3", "kgPerM2", "kgPerM"):
                        self.assertIsInstance(v, (int, float), f"{n} {r[0]} {c}")
                        self.assertGreater(v, 0, f"{n} {r[0]} {c}")


class Reproducible(unittest.TestCase):
    def test_committed_files_match_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            files, review = generate.build()
            for name, d in files.items():
                self.assertEqual((ROOT / "datasets" / f"{name}.json").read_text(encoding="utf-8"),
                                 generate.dump(d), name)
            self.assertEqual((HERE / "REVIEW.md").read_text(encoding="utf-8"), review)

    @unittest.skipUnless(os.environ.get("PRESETS_SOURCES"), "set PRESETS_SOURCES to re-extract")
    def test_extract_reproduces_observations(self):
        cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        rows = extract.extract_all(cfg, pathlib.Path(os.environ["PRESETS_SOURCES"]))
        buf = io.StringIO()
        w = csv.DictWriter(buf, extract.FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        self.assertEqual(buf.getvalue(), (HERE / "input" / "observations.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
