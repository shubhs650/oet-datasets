"""Tests for the tube.tema generator.

Run all dataset tests:  python -I scripts/run_tests.py
(or run this file directly: python -I scripts/tube.tema/test_tube_tema.py)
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
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import generate  # noqa: E402

DATASET = ROOT / "datasets" / "tube.tema.json"
VERIFICATION = ROOT / "verification" / "tube.tema.json"
OBS = HERE / "input" / "observations.csv"
PREC = {"a": 1, "b": 2, "c": 3}


def _g(source, bwg, value):
    return {"kind": "gauge", "source": source, "odIn": "", "bwg": str(bwg), "valueIn": f"{value:.5f}",
            "text": f"{value:.3f}", "where": "test"}


def _od(source, label):
    return {"kind": "od", "source": source, "odIn": label, "bwg": "", "valueIn": "", "text": label, "where": "test"}


class Consensus(unittest.TestCase):
    def test_gauge_needs_two_agreeing_tables(self):
        ok, review = generate.gauge_consensus([_g("a", 18, 0.049), _g("b", 18, 0.049), _g("c", 18, 0.050)], PREC)
        self.assertEqual(ok[18][0], 0.049)          # 2 of 3 agree; 0.050 (needle/Stubs value) dissents
        self.assertTrue(any("dissent" in line for line in review))
        ok, _ = generate.gauge_consensus([_g("a", 19, 0.042)], PREC)
        self.assertNotIn(19, ok)

    def test_od_needs_two_lists(self):
        ok, review = generate.od_consensus([_od("a", "3/4"), _od("b", "3/4"), _od("a", "1-1/8"),
                                            _od("a", "3/8"), _od("b", "3/8")], PREC)
        self.assertEqual([str(k) for k in ok], ["3/4"])  # 3/8 is outside 1/2-2 in; 1-1/8 single-source
        self.assertTrue(any("1-1/8" in line for line in review))


class GoldenRows(unittest.TestCase):
    """Hand-checked against the gauge tables (Engineering ToolBox d_508 row 'BWG 16 | 0.065 | 1.651')
    and the USA Industries tube ID chart; mm = in x 25.4."""

    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.rows = {(r[0], r[1]): dict(zip(cls.d["columns"], r)) for r in cls.d["rows"]}

    def test_three_quarter_bwg16(self):
        # 0.750 x 25.4 = 19.05 mm; BWG 16 = 0.065 in = 1.651 mm; bore 0.750 - 0.130 = 0.620 in (chart .620)
        r = self.rows[("3/4", 16)]
        self.assertAlmostEqual(r["odMm"], 19.05, places=4)
        self.assertAlmostEqual(r["wallMm"], 1.651, places=4)

    def test_one_inch_bwg14(self):
        # 1.000 x 25.4 = 25.4 mm; BWG 14 = 0.083 in = 2.1082 mm; bore 1.000 - 0.166 = 0.834 in (chart .834)
        r = self.rows[("1", 14)]
        self.assertAlmostEqual(r["odMm"], 25.4, places=4)
        self.assertAlmostEqual(r["wallMm"], 2.1082, places=4)

    def test_extremes(self):
        # BWG 8 = 0.165 in = 4.191 mm; BWG 22 = 0.028 in = 0.7112 mm; 2 in = 50.8 mm; 1/2 in = 12.7 mm
        self.assertAlmostEqual(self.rows[("1/2", 8)]["wallMm"], 4.191, places=4)
        self.assertAlmostEqual(self.rows[("2", 22)]["wallMm"], 0.7112, places=4)
        self.assertAlmostEqual(self.rows[("2", 22)]["odMm"], 50.8, places=4)

    def test_bwg18_is_tube_gauge_not_needle_gauge(self):
        # Tube BWG 18 = 0.049 in (1.2446 mm) in every tube gauge table used here
        self.assertAlmostEqual(self.rows[("3/4", 18)]["wallMm"], 1.2446, places=4)


class DatasetInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.v = json.loads(VERIFICATION.read_text())

    def test_full_grid(self):
        ods = ["1/2", "5/8", "3/4", "7/8", "1", "1-1/4", "1-1/2", "1-3/4", "2"]
        self.assertEqual(sorted({r[0] for r in self.d["rows"]}, key=ods.index), ods)
        self.assertEqual({r[1] for r in self.d["rows"]}, set(range(8, 23)))
        self.assertEqual(len(self.d["rows"]), len(ods) * 15)

    def test_wall_decreases_with_gauge(self):
        walls = {}
        for r in self.d["rows"]:
            walls.setdefault(r[0], []).append((r[1], r[3]))
        for od, lst in walls.items():
            w = [x for _, x in sorted(lst)]
            self.assertEqual(w, sorted(w, reverse=True), od)
            self.assertEqual(len(set(w)), len(w), od)

    def test_bore_matches_second_source_chart(self):
        ds = {(r[0], r[1]): r for r in self.d["rows"]}
        self.assertEqual(len(self.v["rows"]), len(ds))
        for od_in, bwg, od_mm, id_mm, src in self.v["rows"]:
            r = ds[(od_in, bwg)]
            self.assertLessEqual(abs((r[2] - 2 * r[3]) - id_mm), 0.04, (od_in, bwg))

    def test_rows_verified(self):
        for r in self.d["rows"]:
            self.assertEqual(r[5], "script:tube-tema-crosscheck")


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
