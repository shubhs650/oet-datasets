"""Tests for the materials extractor and generator.

Run all dataset tests:  python -I scripts/run_tests.py
(or run this file directly: python -I scripts/materials/test_materials.py)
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
sys.path.insert(0, str(HERE))
import generate  # noqa: E402
import prd  # noqa: E402

DATASET = ROOT / "datasets" / "materials.json"
VERIFICATION = ROOT / "verification" / "materials.json"
INPUT = HERE / "input"
FORMS = {"plate", "forging", "pipe", "tube", "fitting", "bolting", "section", "casting"}


class PrdCells(unittest.TestCase):
    """PRD §14 cell grammar, on cells written like the PRD's."""

    def names(self, cell):
        specs, notes = prd.parse_specs(cell)
        return [(s["name"], s["forms"]) for s in specs], notes

    def test_explicit_forms_and_spaced_slash(self):
        got, _ = self.names("SA-516 Gr.70 (plate), SA-193 B7 / SA-194 2H (bolting), IS 2062 (plate/section)")
        self.assertEqual(got, [("SA-516 Gr.70", ["plate"]), ("SA-193 B7", ["bolting"]),
                               ("SA-194 2H", ["bolting"]), ("IS 2062", ["plate", "section"])])

    def test_grade_lists_split_but_l_grades_stay_dual(self):
        got, _ = self.names("SA-387 Gr.11/22 (plate), SA-182 F11/F22, SA-240 304/304L")
        self.assertEqual([n for n, _ in got], ["SA-387 Gr.11", "SA-387 Gr.22", "SA-182 F11", "SA-182 F22",
                                               "SA-240 304/304L"])

    def test_bare_grade_inherits_the_spec_and_trailing_form_word(self):
        got, _ = self.names("SA-240 S31803/S32205, S32750; SA-182 F51/F53; SA-790 pipe; SA-789 tube")
        self.assertEqual(got, [("SA-240 S31803", []), ("SA-240 S32205", []), ("SA-240 S32750", []),
                               ("SA-182 F51", []), ("SA-182 F53", []), ("SA-790", ["pipe"]), ("SA-789", ["tube"])])

    def test_trade_names_ratios_and_notes(self):
        got, notes = self.names("Monel 400, Inconel 600/625, Hastelloy C-276 (SB specs by form)")
        self.assertEqual([n for n, _ in got], ["Monel 400", "Inconel 600", "Inconel 625", "Hastelloy C-276"])
        self.assertEqual(len(notes), 1)  # '(SB specs by form)' is not a form list
        got, _ = self.names("Admiralty brass, 90/10 Cu-Ni tubes")
        self.assertEqual(got, [("Admiralty brass", []), ("90/10 Cu-Ni", ["tube"])])  # 90/10 is not two grades
        got, notes = self.names("SA-240 321/347 and matching forging/pipe/tube")
        self.assertEqual([n for n, _ in got], ["SA-240 321", "SA-240 347"])
        self.assertIn("names no spec", notes[0])

    def test_density_cells(self):
        self.assertEqual(prd.parse_density("7850"), {"values": [7850]})
        self.assertEqual(prd.parse_density("7850 / 7200"), {"values": [7850, 7200]})
        self.assertEqual(prd.parse_density("8100–8900 per spec"), {"lo": 8100, "hi": 8900, "perSpec": True})

    def test_designation(self):
        self.assertEqual(prd.designation("SA-516 Gr.70"), "A516")
        self.assertEqual(prd.designation("SB-265 Gr.2"), "B265")
        self.assertIsNone(prd.designation("IS 2062"))

    def test_table_reader(self):
        md = ("## 14. Material library\n\ntext\n\n| Family | Example specs (form) | Density kg/m³ (default) |\n"
              "| --- | --- | --- |\n| Titanium | SB-265 Gr.2 (plate), SB-338 (tube) | 4510 |\n\nRules:\n")
        fams, specs, _ = prd.parse_prd(md)
        self.assertEqual(fams, [{"label": "Titanium", "density": {"values": [4510]}, "text": "4510"}])
        self.assertEqual([(s["name"], s["forms"]) for s in specs], [("SB-265 Gr.2", ["plate"]), ("SB-338", ["tube"])])


class Rules(unittest.TestCase):
    def test_title_form_takes_the_first_product_word(self):
        f = generate.title_form
        self.assertEqual(f("Standard Specification for Forged or Rolled Alloy and Stainless Steel Pipe Flanges, "
                           "Forged Fittings, and Valves"), "forging")
        self.assertEqual(f("Standard Specification for Piping Fittings of Wrought Carbon Steel"), "fitting")
        self.assertEqual(f("Standard Specification for Carbon Steel, Alloy Steel, and Stainless Steel Nuts for "
                           "Bolts"), "bolting")
        self.assertEqual(f("Standard Specification for Titanium and Titanium Alloy Strip, Sheet, and Plate"), "plate")
        self.assertEqual(f("Standard Specification for Seamless and Welded Ferritic/Austenitic Stainless Steel "
                           "Tubing for General Service"), "tube")

    def test_slug(self):
        self.assertEqual(generate.slug("SA-516 Gr.70"), "sa-516-70")
        self.assertEqual(generate.slug("SA-106 Gr.B"), "sa-106-b")
        self.assertEqual(generate.slug("SA-240 304/304L"), "sa-240-304-304l")
        self.assertEqual(generate.slug("90/10 Cu-Ni"), "90-10-cu-ni")

    def test_agreement_tolerance(self):
        o = {"source": "s", "subject": "x", "value": "7900", "lo": "", "hi": ""}
        self.assertTrue(generate.agrees(8000, o)[0])          # -1.25 % is inside 1.5 %
        o["value"] = "7880"
        self.assertTrue(generate.agrees(8000, o)[0])          # -1.5 % exactly is inside
        o["value"] = "7870"
        self.assertFalse(generate.agrees(8000, o)[0])         # -1.625 % is outside
        r = {"source": "s", "subject": "x", "value": "", "lo": "7480", "hi": "8000"}
        self.assertTrue(generate.agrees(8000, r)[0])
        self.assertFalse(generate.agrees(8010, r)[0])


class GoldenRows(unittest.TestCase):
    """Tonnage's reference catalogue (oet-tonnage reference-cases/materials.json, ADR-0021) names family cs
    (Carbon steel, 7850, alias CS), castings (Cast iron / castings, 7850) and these spec ids/forms; the dataset
    must carry them so the CLI can drop that file. Densities: PRD §14 'Carbon steel ... 7850', 'Cast iron /
    castings ... 7850 / 7200'; Special Metals INCONEL 625 bulletin Table 2 '8.44 g/cc' -> 8440 kg/m3."""

    REFERENCE_SPECS = {"sa-516-70": ("SA-516 Gr.70", "cs", "plate"), "sa-105": ("SA-105", "cs", "forging"),
                       "sa-106-b": ("SA-106 Gr.B", "cs", "pipe"), "sa-179": ("SA-179", "cs", "tube"),
                       "sa-234-wpb": ("SA-234 WPB", "cs", "fitting"), "sa-193-b7": ("SA-193 B7", "cs", "bolting"),
                       "is-2062": ("IS 2062", "cs", "section"),
                       "sa-216-wcb": ("SA-216 WCB", "castings", "casting")}

    @classmethod
    def setUpClass(cls):
        d = json.loads(DATASET.read_text())
        cls.rows = {r[0]: dict(zip(d["columns"], r)) for r in d["rows"]}

    def test_reference_catalogue_rows(self):
        cs = self.rows["cs"]
        self.assertEqual((cs["kind"], cs["name"], cs["density"]), ("family", "Carbon steel", 7850))
        self.assertIn("CS", cs["aliases"].split("; "))
        self.assertEqual(self.rows["castings"]["density"], 7850)
        self.assertEqual(self.rows["castings"]["name"], "Cast iron / castings")
        for sid, (name, fam, form) in self.REFERENCE_SPECS.items():
            r = self.rows[sid]
            self.assertEqual((r["kind"], r["name"], r["familyId"], r["form"], r["density"]),
                             ("spec", name, fam, form, None), sid)

    def test_spec_densities(self):
        self.assertEqual(self.rows["cast-iron"]["density"], 7200)        # PRD second value
        self.assertEqual(self.rows["inconel-625-tube"]["density"], 8440)  # 8.44 g/cc x 1000
        self.assertEqual(self.rows["admiralty-brass"]["density"], 8530)   # CDA C44300 SG 8.53
        self.assertIsNone(self.rows["nickel"]["density"])

    def test_forms_from_astm_titles(self):
        # A350 'Forgings ...', A333 '... Pipe ...', A334 '... Tubes ...', A320 '... Bolting ...'
        self.assertEqual([self.rows[i]["form"] for i in ("sa-350-lf2", "sa-333-6", "sa-334-6", "sa-320-l7")],
                         ["forging", "pipe", "tube", "bolting"])


class DatasetInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.v = json.loads(VERIFICATION.read_text())
        cls.rows = [dict(zip(cls.d["columns"], r)) for r in cls.d["rows"]]

    def test_ids_unique_and_specs_point_at_families(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        fams = {r["id"]: r for r in self.rows if r["kind"] == "family"}
        self.assertEqual(len(fams), 12)
        for r in self.rows:
            if r["kind"] == "spec":
                self.assertIn(r["familyId"], fams, r["id"])
                self.assertIn(r["form"], FORMS, r["id"])
                if fams[r["familyId"]]["density"] is None:
                    self.assertIsNotNone(r["density"], f"{r['id']}: its family has no density")

    def test_densities_plausible(self):
        for r in self.rows:
            if r["density"] is not None:
                self.assertTrue(2000 <= r["density"] <= 9500, r["id"])

    def test_every_density_and_form_has_an_agreeing_check(self):
        agreeing = {}
        for row, source, *_, agrees in self.v["rows"]:
            agreeing.setdefault(row, set())
            if agrees:
                agreeing[row].add(source)
        for r in self.rows:
            if r["kind"] == "family" and r["density"] is not None:
                self.assertTrue(agreeing.get(r["id"]), r["id"])
            if r["kind"] == "spec" and r["srcValue"].find("ASTM") >= 0:
                self.assertIn("astm", agreeing.get(r["id"], set()), r["id"])
            if r["kind"] == "spec" and r["density"] is not None:
                self.assertTrue(agreeing.get(r["name"]), r["id"])

    def test_rows_verified(self):
        for r in self.rows:
            self.assertEqual(r["verifiedBy"], "script:materials-crosscheck")
            self.assertTrue(r["srcValue"])


class Reproducible(unittest.TestCase):
    def test_generate_reproduces_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(INPUT / "observations.csv"),
                            str(INPUT / "naming.csv"), str(INPUT / "checks.csv"), str(t / "d.json"),
                            str(t / "v.json"), str(t / "r.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "v.json").read_text(), VERIFICATION.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())


if __name__ == "__main__":
    unittest.main()
