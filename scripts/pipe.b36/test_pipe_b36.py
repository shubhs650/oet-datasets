"""Tests for the pipe.b36 generator.

Run all dataset tests:  python -I scripts/run_tests.py
(or run this file directly: python -I scripts/pipe.b36/test_pipe_b36.py)
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import generate  # noqa: E402
from pipenorm import nps_label, parse_nps, parse_schedules, standard_for  # noqa: E402

DATASET = ROOT / "datasets" / "pipe.b36.json"
VERIFICATION = ROOT / "verification" / "pipe.b36.json"
OBS = HERE / "input" / "observations.csv"


def _row(d, nps, sched):
    cols = d["columns"]
    for r in d["rows"]:
        if r[0] == nps and r[1] == sched:
            return dict(zip(cols, r))
    return None


class Normalisation(unittest.TestCase):
    def test_nps_labels(self):
        cases = {"1⁄8": "1/8", "1+1⁄4": "1-1/4", "1 1/4": "1-1/4", "1.1/4": "1-1/4", "1/8 (6)": "1/8",
                 "40 (1000)": "40", "2-1/2": "2-1/2", "24": "24"}
        for text, label in cases.items():
            self.assertEqual(nps_label(parse_nps(text)), label, text)
        self.assertIsNone(parse_nps("Pipe Size"))
        self.assertIsNone(parse_nps("1.0"))

    def test_schedule_tokens(self):
        self.assertEqual(parse_schedules("Sch. 40s/40 /STD"), ["40S", "40", "STD"])
        self.assertEqual(parse_schedules("80s & E.H."), ["80S", "XS"])
        self.assertEqual(parse_schedules("Dbl. E.H. (XXH)"), ["XXS"])
        self.assertEqual(parse_schedules("XX"), ["XXS"])
        self.assertEqual(parse_schedules("Std. Wt."), ["STD"])
        self.assertEqual(parse_schedules("..."), [])
        self.assertEqual(parse_schedules("Wall Thickness (in)"), [])

    def test_standard(self):
        self.assertEqual(standard_for("40S"), "B36.19M")
        self.assertEqual(standard_for("XXS"), "B36.10M")
        self.assertEqual(standard_for("STD"), "B36.10M")


def _obs(source, nps, sched, wall, od="2.3750", mass="", mass_text="", designations="row:X"):
    return {"source": source, "nps": nps, "schedule": sched, "designations": designations,
            "odIn": od, "wallIn": f"{wall:.5f}", "massKgPerM": mass, "odText": od.rstrip("0"),
            "wallText": f"{wall:.3f}", "massText": mass_text, "where": "test"}


PREC = {"a": 1, "b": 2, "c": 3}


class Consensus(unittest.TestCase):
    def test_two_agree_one_dissents(self):
        acc, rev = generate.consensus([_obs("a", "2", "40", 0.154), _obs("b", "2", "40", 0.154),
                                       _obs("c", "2", "40", 0.164)], PREC)
        self.assertEqual(len(acc), 1)
        self.assertEqual(acc[0]["wallIn"], 0.154)
        self.assertEqual(acc[0]["dissent"], {"c": "0.164"})

    def test_single_source_is_left_out(self):
        acc, rev = generate.consensus([_obs("a", "2", "40", 0.154), _obs("b", "2", "80", 0.218)], PREC)
        self.assertEqual(acc, [])
        self.assertEqual({r[3] for r in rev}, {"single source"})

    def test_even_split_is_left_out(self):
        acc, rev = generate.consensus([_obs("a", "2", "40", 0.154), _obs("b", "2", "40", 0.164)], PREC)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0][3], "sources disagree")

    def test_rounding_difference_agrees_and_majority_text_wins(self):
        # 0.187 vs 0.188 (3/16 in rounded two ways) agree; two sources print 0.188 -> 0.188 kept
        acc, _ = generate.consensus([_obs("a", "1/2", "160", 0.187, od="0.8400"),
                                     _obs("b", "1/2", "160", 0.188, od="0.8400"),
                                     _obs("c", "1/2", "160", 0.188, od="0.8400")], PREC)
        self.assertEqual(acc[0]["wallIn"], 0.188)

    def test_od_must_also_agree(self):
        acc, rev = generate.consensus([_obs("a", "2", "40", 0.154, od="2.3750"),
                                       _obs("b", "2", "40", 0.154, od="2.5000")], PREC)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0][1], "OD")

    def test_mass_rounding_allowance(self):
        # 1/8 Sch 10: computed 0.278 kg/m; a source printing 0.28 (2 decimals) is within half a unit
        self.assertTrue(generate.mass_agrees(0.2784, 0.28, "0.28 kg/m"))
        self.assertTrue(generate.mass_agrees(5.4416, 5.44, "5.44 kg/m"))
        self.assertFalse(generate.mass_agrees(2.554, 2.247, "2.247 kg/m"))


class GoldenRows(unittest.TestCase):
    """Hand-checked against the published tables (printed values quoted from the source rows in
    input/observations.csv). mm = in x 25.4; kg/m = 0.02466 (OD - t) t (Tonnage PRD section 13)."""

    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())

    def check(self, nps, sched, od_mm, wall_mm, standard="B36.10M"):
        r = _row(self.d, nps, sched)
        self.assertIsNotNone(r, f"{nps} {sched} missing")
        self.assertAlmostEqual(r["odMm"], od_mm, places=4)
        self.assertAlmostEqual(r["wallMm"], wall_mm, places=4)
        self.assertEqual(r["standard"], standard)
        self.assertEqual(r["verifiedBy"], "script:pipe-b36-crosscheck")
        return r

    def test_nps2_sch40(self):
        # wermac part b: "2 (50) | STD | 40 | 2.375 (60.3) | 0.154 (3.91) | ... (5.44)"
        # 2.375 x 25.4 = 60.325 mm; 0.154 x 25.4 = 3.9116 mm
        # 0.02466 x (60.325 - 3.9116) x 3.9116 = 5.4416 kg/m vs 5.44 published (+0.03 %)
        r = self.check("2", "40", 60.325, 3.9116)
        self.assertAlmostEqual(generate.steel_kg_per_m(r["odMm"], r["wallMm"]), 5.4416, places=3)
        self.check("2", "STD", 60.325, 3.9116)

    def test_nps6_xs(self):
        # wermac part c: "6 (150) | XS | 80 | 6.625 | 0.432 | (42.56)"
        # 6.625 x 25.4 = 168.275; 0.432 x 25.4 = 10.9728; 0.02466 x 157.3022 x 10.9728 = 42.5643 kg/m
        r = self.check("6", "XS", 168.275, 10.9728)
        self.assertAlmostEqual(generate.steel_kg_per_m(r["odMm"], r["wallMm"]), 42.5643, places=3)

    def test_nps24_sch160_majority_text(self):
        # wermac, tubingchina, engineersedge, engineeringtoolbox print 2.344; Wikipedia prints 2.343
        # 2.344 x 25.4 = 59.5376; 0.02466 x 550.0624 x 59.5376 = 807.60 kg/m vs wermac 808.27 (-0.08 %)
        r = self.check("24", "160", 609.6, 59.5376)
        self.assertAlmostEqual(generate.steel_kg_per_m(r["odMm"], r["wallMm"]), 807.6001, places=2)

    def test_nps48_std(self):
        # wermac part i/j: "48 (1200) | STD | ... | 48.0 | 0.375 | (284.25)"
        # 48 x 25.4 = 1219.2; 0.375 x 25.4 = 9.525; 0.02466 x 1209.675 x 9.525 = 284.1363 kg/m
        r = self.check("48", "STD", 1219.2, 9.525)
        self.assertAlmostEqual(generate.steel_kg_per_m(r["odMm"], r["wallMm"]), 284.1363, places=3)

    def test_nps10_10s_stainless(self):
        # Wikipedia table 5 'Sch. 10s' 0.165; Engineers Edge '10s' .165; 10.75 x 25.4 = 273.05; 0.165 x 25.4 = 4.191
        self.check("10", "10S", 273.05, 4.191, "B36.19M")

    def test_nps_half_xxs(self):
        # 0.840 x 25.4 = 21.336; 0.294 x 25.4 = 7.4676
        self.check("1/2", "XXS", 21.336, 7.4676)

    def test_left_out_rows_stay_out(self):
        # NPS 52-72 STD/XS/XXS appear only in Wikipedia (wermac lists those walls without a designation)
        for key in [("60", "STD"), ("52", "XS"), ("48", "XXS"), ("1/8", "5S"), ("22", "10S")]:
            self.assertIsNone(_row(self.d, *key), key)


class DatasetInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.v = json.loads(VERIFICATION.read_text())

    def test_shape(self):
        self.assertEqual(self.d["kind"], "computed")
        self.assertEqual(self.d["columns"], generate.COLUMNS)
        keys = [(r[0], r[1]) for r in self.d["rows"]]
        self.assertEqual(len(keys), len(set(keys)))
        for r in self.d["rows"]:
            row = dict(zip(self.d["columns"], r))
            self.assertGreater(row["odMm"], 2 * row["wallMm"], r)
            self.assertTrue(row["verifiedBy"].startswith("script:"), r)
            self.assertIn(row["standard"], ("B36.10M", "B36.19M"))

    def test_coverage(self):
        nps = {Fraction(parse_nps(r[0])) for r in self.d["rows"]}
        self.assertEqual(min(nps), Fraction(1, 8))
        self.assertEqual(max(nps), 48)
        self.assertGreaterEqual(len(self.d["rows"]), 400)

    def test_wall_increases_with_schedule_number(self):
        by_nps = {}
        for r in self.d["rows"]:
            if r[1].isdigit():
                by_nps.setdefault(r[0], []).append((int(r[1]), r[4]))
        for nps, lst in by_nps.items():
            walls = [w for _, w in sorted(lst)]
            self.assertEqual(walls, sorted(walls), nps)

    def test_verification_rows_match_dataset(self):
        """Every dataset row has a second-source row agreeing within 0.04 mm (0.0015 in)."""
        ds = {(r[0], r[1]): r for r in self.d["rows"]}
        self.assertEqual(len(self.v["rows"]), len(ds))
        with_mass = 0
        for nps, sched, od, wall, mass, src in self.v["rows"]:
            r = ds[(nps, sched)]
            self.assertLessEqual(abs(r[4] - wall), 0.04, (nps, sched, src))
            self.assertLessEqual(abs(r[3] - od), 0.08, (nps, sched, src))
            if mass is not None:
                with_mass += 1
        self.assertGreaterEqual(with_mass, len(ds) * 0.05)

    def test_mass_within_half_percent_for_most_rows(self):
        """docs/DATASETS.md: kg/m within 0.5 %; exceptions are listed in REVIEW.md."""
        ds = {(r[0], r[1]): r for r in self.d["rows"]}
        checked = bad = 0
        for nps, sched, od, wall, mass, src in self.v["rows"]:
            if mass is None:
                continue
            r = ds[(nps, sched)]
            checked += 1
            bad += not generate.mass_agrees(generate.steel_kg_per_m(r[3], r[4]), mass, f"{mass} kg/m")
        self.assertGreater(checked, 300)
        self.assertLessEqual(bad / checked, 0.05)


class Reproducible(unittest.TestCase):
    def test_generate_reproduces_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(OBS), str(t / "d.json"),
                            str(t / "v.json"), str(t / "r.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "v.json").read_text(), VERIFICATION.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())


if __name__ == "__main__":
    unittest.main()
