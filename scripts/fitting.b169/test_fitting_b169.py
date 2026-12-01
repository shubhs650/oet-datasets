"""Tests for the fitting.b169 generator (written before generate.py; hand-derived values in comments).

Run all dataset tests:  python -I scripts/run_tests.py
(or this file directly:  python -I scripts/fitting.b169/test_fitting_b169.py)
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402

DATASET = ROOT / "datasets" / "fitting.b169.json"
VERIFICATION = ROOT / "verification" / "fitting.b169.json"
OBS = HERE / "input" / "observations.csv"
KINDS = ("elbow90", "elbow45", "tee", "cap", "returnBend")  # Tonnage DATA-MODEL FittingKind


class Units(unittest.TestCase):
    def test_lb_to_kg_and_resolution(self):
        # 0.16 lb x 0.45359237 = 0.0725748 kg; printed to 2 decimals, so +/- 0.005 lb = 0.0022680 kg
        m, h = extract.mass_kg("0.16", "lb")
        self.assertAlmostEqual(m, 0.0725748, places=7)
        self.assertAlmostEqual(h, 0.0022680, places=7)
        # '1,039.00' lb -> 471.282 kg, half-resolution 0.005 lb
        m, h = extract.mass_kg("1,039.00", "lb")
        self.assertAlmostEqual(m, 471.28247, places=4)
        # 0.08 kg printed to 2 decimals: +/- 0.005 kg
        self.assertEqual(extract.mass_kg("0.08", "kg"), (0.08, 0.005))
        self.assertIsNone(extract.mass_kg("-", "kg"))
        self.assertIsNone(extract.mass_kg("0.00", "kg"))  # a zero weight is a blank cell


class NpsRepair(unittest.TestCase):
    def test_run_together_mixed_numbers(self):
        # Project Materials prints 1-1/4 as '11/4”' and 2-1/2 as '21/2”'; the OD column (42.2 / 73.0 mm)
        # decides. Reference ODs (mm) from pipe.b36: 1-1/4 = 42.164, 2-1/2 = 73.025, 2 = 60.325.
        ref = {"1-1/4": 42.164, "2-1/2": 73.025, "2": 60.325, "1/2": 21.336}
        self.assertEqual(extract.nps_from("11/4”", 42.2, ref), "1-1/4")
        self.assertEqual(extract.nps_from("21/2”", 73.0, ref), "2-1/2")
        self.assertEqual(extract.nps_from("2”", 60.3, ref), "2")
        self.assertEqual(extract.nps_from("½", None, ref), "1/2")
        self.assertIsNone(extract.nps_from("2”", 73.0, ref))  # OD contradicts the label


def _o(source, kind, nps, sched, kg, half=0.005, text=None):
    return {"source": source, "file": f"{source}.html", "kind": kind, "nps": nps, "schedule": sched,
            "massKg": f"{kg:.6f}", "halfResKg": f"{half:.6f}", "text": text or f"{kg} kg", "where": "test"}


PREC = {"a": 1, "b": 2, "c": 3, "d": 4}
WALLS = {("2", "STD"): 3.9116, ("2", "40"): 3.9116, ("2", "XS"): 5.5372, ("2", "80"): 5.5372,
         ("12", "STD"): 9.525, ("12", "40"): 10.3124}


class Agreement(unittest.TestCase):
    def test_tolerance(self):
        # REL_TOL = 7.5 %. 0.0726 kg (0.16 lb, h 0.00227) vs 0.08 kg (h 0.005): |d| = 0.0074;
        # allowed 0.075 x 0.08 + 0.00227 + 0.005 = 0.01327 -> agree
        self.assertEqual(generate.REL_TOL, 0.075)
        self.assertTrue(generate.agree(0.0725748, 0.0022680, 0.08, 0.005))
        # 0.0726 (0.16 lb) vs 0.0862 (0.19 lb), both h 0.00227: |d| = 0.01361 > 0.075 x 0.0862 + 0.00454 = 0.01100
        self.assertFalse(generate.agree(0.0725748, 0.0022680, 0.0861825, 0.0022680))
        # 20.4 vs 21.0 kg (h 0.05 each): 0.6 <= 1.575 + 0.1 -> agree; 20.4 vs 23 -> 2.6 > 1.725 + 0.1
        self.assertTrue(generate.agree(20.4, 0.05, 21.0, 0.05))
        self.assertFalse(generate.agree(20.4, 0.05, 23.0, 0.05))


class Consensus(unittest.TestCase):
    def test_majority_and_kept_text(self):
        obs = [_o("a", "elbow90", "2", "STD", 0.726, text="1.60 lb"), _o("b", "elbow90", "2", "STD", 0.72),
               _o("c", "elbow90", "2", "STD", 0.95)]
        acc, rev = generate.consensus(obs, PREC, WALLS)
        self.assertEqual(len(acc), 1)
        self.assertEqual(acc[0]["massKg"], 0.726)
        self.assertEqual(acc[0]["agree"], ["a", "b"])
        self.assertEqual(set(acc[0]["dissent"]), {"c"})

    def test_single_source_left_out(self):
        acc, rev = generate.consensus([_o("a", "tee", "2", "160", 3.0)], PREC, WALLS)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0]["reason"], "single source")

    def test_alias_through_equal_pipe_wall(self):
        # NPS 2: STD and Sch 40 share a 3.9116 mm wall in pipe.b36, so source b's STD elbow supports
        # source a's Sch 40 elbow; NPS 12 STD (9.525) is not Sch 40 (10.3124), so no support.
        obs = [_o("a", "elbow90", "2", "40", 0.726), _o("b", "elbow90", "2", "STD", 0.72),
               _o("a", "elbow90", "12", "40", 60.0), _o("b", "elbow90", "12", "STD", 53.1)]
        acc, rev = generate.consensus(obs, PREC, WALLS)
        k = {(a["nps"], a["schedule"]): a for a in acc}
        self.assertIn(("2", "40"), k)
        self.assertEqual(k[("2", "40")]["agree"], ["a", "b"])
        self.assertEqual(k[("2", "40")]["via"], {"b": "STD"})
        self.assertNotIn(("12", "40"), k)

    def test_alias_only_rows_are_not_invented(self):
        # nobody prints Sch 40 at NPS 2: STD evidence alone does not create a Sch 40 row
        obs = [_o("a", "elbow90", "2", "STD", 0.726), _o("b", "elbow90", "2", "STD", 0.72)]
        acc, _ = generate.consensus(obs, PREC, WALLS)
        self.assertEqual({(a["nps"], a["schedule"]) for a in acc}, {("2", "STD")})

    def test_direct_value_beats_alias(self):
        # source b prints both STD and 40 at NPS 2; its own Sch 40 value votes, not its STD one
        obs = [_o("a", "elbow90", "2", "40", 0.726), _o("b", "elbow90", "2", "40", 0.73),
               _o("b", "elbow90", "2", "STD", 5.0)]
        acc, _ = generate.consensus(obs, PREC, WALLS)
        a40 = next(a for a in acc if a["schedule"] == "40")
        self.assertEqual(a40["via"], {})

    def test_agreement_is_pairwise(self):
        # a coarse source c (0.2 lb +/- 0.05 lb) agrees with both a (0.16 lb) and b (0.19 lb), but a and b do
        # not agree (test_tolerance). Only two can stand together; the best-ranked pair a+c wins, b dissents,
        # 2 > 1, and a's printed value is kept.
        lb = 0.45359237
        obs = [_o("a", "elbow90", "1/2", "STD", 0.16 * lb, 0.005 * lb), _o("b", "elbow90", "1/2", "STD", 0.19 * lb, 0.005 * lb),
               _o("c", "elbow90", "1/2", "STD", 0.2 * lb, 0.05 * lb)]
        acc, _ = generate.consensus(obs, PREC, WALLS)
        self.assertEqual(acc[0]["agree"], ["a", "c"])
        self.assertEqual(acc[0]["massKg"], round(0.16 * lb, 4))

    def test_self_contradiction_has_no_vote(self):
        obs = [_o("a", "cap", "2", "STD", 0.3), _o("a", "cap", "2", "STD", 0.6),
               _o("b", "cap", "2", "STD", 0.6), _o("c", "cap", "2", "STD", 0.6)]
        acc, _ = generate.consensus(obs, PREC, WALLS)
        self.assertEqual(acc[0]["agree"], ["b", "c"])


@unittest.skipUnless(DATASET.exists(), "dataset not generated yet")
class GeneratedDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.rows = [dict(zip(cls.d["columns"], r)) for r in cls.d["rows"]]
        cls.by = {(r["kind"], r["nps"], r["schedule"]): r for r in cls.rows}

    def test_shape(self):
        self.assertEqual(self.d["name"], "fitting.b169")
        self.assertEqual(self.d["kind"], "transcribed")
        self.assertEqual(self.d["units"], {"mass": "kg"})
        self.assertEqual(self.d["columns"], generate.COLUMNS)
        self.assertEqual(len(self.by), len(self.rows))
        for r in self.rows:
            self.assertIn(r["kind"], KINDS)
            self.assertGreater(r["massKg"], 0)
            self.assertTrue(r["verifiedBy"].startswith("script:"), r)
            self.assertTrue(r["srcValue"])

    def test_mass_grows_with_nps(self):
        from inchfrac import parse_inch
        series = {}
        for r in self.rows:
            series.setdefault((r["kind"], r["schedule"]), []).append((parse_inch(r["nps"]), r["massKg"], r["nps"]))
        for key, pts in series.items():
            pts.sort()
            for (n1, m1, l1), (n2, m2, l2) in zip(pts, pts[1:]):
                self.assertGreaterEqual(m2, m1, (key, l1, l2))

    def test_elbow45_lighter_than_elbow90_and_xs_heavier_than_std(self):
        for (kind, nps, s), r in self.by.items():
            if kind == "elbow45" and ("elbow90", nps, s) in self.by:
                self.assertLess(r["massKg"], self.by[("elbow90", nps, s)]["massKg"], (nps, s))
            if s == "XS" and (kind, nps, "STD") in self.by:
                self.assertGreater(r["massKg"], self.by[(kind, nps, "STD")]["massKg"], (kind, nps))

    def test_covers_core_rows(self):
        # cap NPS 2 STD has no consensus (0.80 lb / 0.27 kg / 6.0 lb; see REVIEW.md), so caps start at NPS 4
        for kind, sizes in (("elbow90", ("1", "2", "4", "6", "8", "12", "24")), ("elbow45", ("1", "2", "4", "6", "8", "12")),
                            ("tee", ("1", "2", "4", "6", "8", "12")), ("cap", ("4", "6", "8", "12"))):
            for nps in sizes:
                for s in ("STD", "XS"):
                    self.assertIn((kind, nps, s), self.by)

    def test_verification_rows(self):
        v = json.loads(VERIFICATION.read_text())
        vc = v["columns"]
        self.assertEqual(len(v["rows"]), len(self.rows))
        for row in v["rows"]:
            x = dict(zip(vc, row))
            r = self.by[(x["kind"], x["nps"], x["schedule"])]
            self.assertNotEqual(x["source"], r["srcValue"].split("[")[1].split("]")[0])
            self.assertTrue(generate.agree(r["massKg"], x["keptHalfResKg"] + 0.00005, x["massKg"], x["halfResKg"]),
                            (x, r["massKg"]))

    def test_rerun_reproduces_committed_files(self):
        manifest = json.loads((HERE / "sources.json").read_text())
        obs = generate.load_observations(OBS)
        prec = {s["id"]: s["precedence"] for s in manifest["sources"]}
        rows, _, _ = generate.build(obs, prec, generate.pipe_walls(ROOT / "datasets" / "pipe.b36.json"),
                                    manifest["retrieved"])
        self.assertEqual(rows, self.d["rows"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
