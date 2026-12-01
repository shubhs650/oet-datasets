"""Checks shared by scripts/section.<region>/test_*.py (standard library only).

Every check derives from relationships (size order, geometry, the AISC weight in the label, kernel
label rules), never from a typed dataset value.
"""
from __future__ import annotations

import json
import pathlib
import re
import tempfile
import unittest
from decimal import Decimal

import sectiongen
from sections import KG_PER_M_PER_LB_PER_FT, agree, mass

ROOT = pathlib.Path(__file__).resolve().parents[2]


def kernel_label(text: str) -> str:
    """Tonnage packages/core datasets/ 'label' key normalisation: upper-case, whitespace collapsed."""
    return re.sub(r"\s+", " ", text.strip()).upper()


def make_tests(name: str, generate_module, label_fn):
    here = ROOT / "scripts" / name
    dataset_path = ROOT / "datasets" / f"{name}.json"
    verification_path = ROOT / "verification" / f"{name}.json"
    obs_path = here / "input" / "observations.csv"

    class DatasetFile(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.d = json.loads(dataset_path.read_text(encoding="utf-8"))
            cls.cols = cls.d["columns"]
            cls.rows = [dict(zip(cls.cols, r)) for r in cls.d["rows"]]

        def test_regenerates_identically(self):
            with tempfile.TemporaryDirectory() as tmp:
                t = pathlib.Path(tmp)
                sectiongen.run(obs_path, here / "sources.json", generate_module.CONFIG,
                               t / "d.json", t / "v.json", t / "r.md", getattr(generate_module, "EDITION_NOTE", ""))
                self.assertEqual((t / "d.json").read_text(encoding="utf-8"), dataset_path.read_text(encoding="utf-8"))
                self.assertEqual((t / "v.json").read_text(encoding="utf-8"),
                                 verification_path.read_text(encoding="utf-8"))
                self.assertEqual((t / "r.md").read_text(encoding="utf-8"),
                                 (here / "REVIEW.md").read_text(encoding="utf-8"))

        def test_kernel_contract(self):
            # Tonnage DATASET_GROUPS.section: key 'designation' (label), required numeric 'kgPerM'.
            self.assertEqual(self.d["name"], name)
            self.assertEqual(self.d["kind"], "transcribed")
            self.assertEqual(self.d["units"], {"mass": "kg", "length": "mm"})
            for c in ("designation", "kgPerM", "srcValue", "verifiedBy", "verifiedOn"):
                self.assertIn(c, self.cols)
            seen = set()
            for r in self.rows:
                self.assertIsInstance(r["kgPerM"], float)
                self.assertGreater(r["kgPerM"], 0)
                self.assertEqual(kernel_label(r["designation"]), r["designation"])
                self.assertNotIn(r["designation"], seen)
                seen.add(r["designation"])

        def test_labels_round_trip(self):
            for r in self.rows:
                self.assertEqual(label_fn(r["designation"]), (r["designation"], r["series"]))

        def test_provenance(self):
            for r in self.rows:
                self.assertEqual(r["verifiedBy"], generate_module.CONFIG["verifier"])
                m = re.fullmatch(r"(\S+) (kg/m|lb/ft) \[(\w+)\]; agree: ([\w+]+)", r["srcValue"])
                self.assertIsNotNone(m, r["srcValue"])
                self.assertGreaterEqual(len(m.group(4).split("+")), 2)
                self.assertEqual(r["kgPerM"], sectiongen.kg_per_m_value({"massText": m.group(1), "unit": m.group(2)}))

        def test_verification_agrees(self):
            v = json.loads(verification_path.read_text(encoding="utf-8"))
            self.assertEqual(len(v["rows"]), len(self.rows))
            by = {r["designation"]: r for r in self.rows}
            for des, _kg, src_text, source in v["rows"]:
                kept = re.match(r"(\S+) (kg/m|lb/ft)", by[des]["srcValue"])
                text, unit = src_text.split(" ")
                self.assertTrue(agree(mass(kept.group(1), kept.group(2)), mass(text, unit)), des)
                self.assertNotEqual(f"[{source}]", re.search(r"\[\w+\]", by[des]["srcValue"]).group(0))

        def test_no_key_shared_with_other_section_datasets(self):
            # The kernel searches every section.* dataset by designation, so keys must not collide.
            mine = {r["designation"] for r in self.rows}
            for other in sorted((ROOT / "datasets").glob("section.*.json")):
                if other == dataset_path:
                    continue
                o = json.loads(other.read_text(encoding="utf-8"))
                theirs = {r[o["columns"].index("designation")] for r in o["rows"]}
                self.assertEqual(mine & theirs, set(), other.name)

    return DatasetFile


def by_series(rows, series):
    return [r for r in rows if r["series"] == series]


def number_in(label: str, pattern: str) -> Decimal:
    return Decimal(re.search(pattern, label).group(1))


def angle_geometry_ok(a_mm: float, b_mm: float, t_mm: float, kg_per_m: float, tol=0.06) -> bool:
    """L section mass ~ 0.00785 t (A + B - t) kg/m (mm); fillets add a few percent."""
    approx = 0.00785 * t_mm * (a_mm + b_mm - t_mm)
    return abs(kg_per_m - approx) <= tol * kg_per_m


def lb_ft_to_kg_m(lb_ft: Decimal) -> float:
    return float((lb_ft * KG_PER_M_PER_LB_PER_FT).quantize(Decimal("0.001")))
