"""Tests for the bolting.b165 generator (written before generate.py; hand-derived values in comments).

Run all dataset tests:  python -I scripts/run_tests.py
(or this file directly:  python -I scripts/bolting.b165/test_bolting_b165.py)
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import unittest
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
from inchfrac import label, parse_inch, snap  # noqa: E402

DATASET = ROOT / "datasets" / "bolting.b165.json"
VERIFICATION = ROOT / "verification" / "bolting.b165.json"
OBS = HERE / "input" / "observations.csv"


class InchText(unittest.TestCase):
    def test_parse_inch(self):
        cases = {"2-1/4": Fraction(9, 4), "2 1/4": Fraction(9, 4), "1.1/16": Fraction(17, 16),
                 "4¼": Fraction(17, 4), "1¼": Fraction(5, 4), "½": Fraction(1, 2), "1/2”": Fraction(1, 2),
                 "1-1/8”": Fraction(9, 8), "0.63": Fraction(63, 100), "3.50": Fraction(7, 2), "3": Fraction(3),
                 "63/64": Fraction(63, 64), "1-7/64": Fraction(71, 64)}
        for text, v in cases.items():
            self.assertEqual(parse_inch(text), v, text)
        for text in ("–", "", "-", "Class 150", "8 x 3/4”"):
            self.assertIsNone(parse_inch(text), text)

    def test_snap_two_decimal_diameters_to_eighths(self):
        # Texas Flange prints diameters to 2 decimals: 0.63 = 5/8 (0.625), 1.13 = 1-1/8 (1.125),
        # 1.88 = 1-7/8 (1.875); each is 0.005 from the eighth. 0.70 is 0.075 from 3/4: refused.
        eighth = Fraction(1, 8)
        self.assertEqual(snap(Fraction("0.63"), eighth, 0.0051), Fraction(5, 8))
        self.assertEqual(snap(Fraction("1.13"), eighth, 0.0051), Fraction(9, 8))
        self.assertEqual(snap(Fraction("1.88"), eighth, 0.0051), Fraction(15, 8))
        self.assertEqual(snap(Fraction("2.00"), eighth, 0.0051), Fraction(2))
        self.assertIsNone(snap(Fraction("0.70"), eighth, 0.0051))

    def test_labels(self):
        self.assertEqual(label(Fraction(9, 8)), "1-1/8")
        self.assertEqual(label(Fraction(1, 2)), "1/2")
        self.assertEqual(label(Fraction(2)), "2")

    def test_multiply_by_count(self):
        # Project Materials prints '8 x 1-1/8”' for count x diameter.
        self.assertEqual(extract.count_by_dia("8 x 1-1/8”"), (8, Fraction(9, 8)))
        self.assertEqual(extract.count_by_dia("12 x 2”"), (12, Fraction(2)))
        self.assertIsNone(extract.count_by_dia("–"))


class Consensus(unittest.TestCase):
    def test_length_window_keeps_longest_agreeing(self):
        # Stud lengths are printed on different bases (gasket allowance, point heights), so values within
        # 1/4 in agree and the longest of them is kept (a stud that fits every agreeing basis).
        v = generate.vote_window({"a": "2-1/4", "b": "2-1/2", "c": "3-1/2"}, {"a": 1, "b": 2, "c": 3})
        self.assertEqual(v["value"], "2-1/2")
        self.assertEqual(v["agree"], ["a", "b"])
        self.assertEqual(v["dissent"], {"c": "3-1/2"})

    def test_length_window_is_not_chained(self):
        # 3, 3-1/4, 3-1/2: a and c are 1/2 in apart, so the best window holds two of the three
        # (a+b or b+c); 2 agree > 1 dissents. Ties between windows go to the higher-precedence source.
        v = generate.vote_window({"a": "3", "b": "3-1/4", "c": "3-1/2"}, {"a": 1, "b": 2, "c": 3})
        self.assertEqual(v["agree"], ["a", "b"])
        self.assertEqual(v["value"], "3-1/4")

    def test_length_window_single_source(self):
        self.assertIsNone(generate.vote_window({"a": "3"}, {"a": 1})["value"])

    def test_majority(self):
        # three sources say 2-1/2, one says 2-1/4, one says 3-1/2: 3 agree > 2 dissent
        v = generate.vote({"a": "2-1/2", "b": "2-1/2", "c": "2-1/4", "d": "2-1/2", "e": "3-1/2"},
                          {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5})
        self.assertEqual(v["value"], "2-1/2")
        self.assertEqual(v["agree"], ["a", "b", "d"])
        self.assertEqual(v["dissent"], {"c": "2-1/4", "e": "3-1/2"})

    def test_tie_is_left_out(self):
        v = generate.vote({"a": "4", "b": "4", "c": "8", "d": "8"}, {"a": 1, "b": 2, "c": 3, "d": 4})
        self.assertIsNone(v["value"])
        self.assertEqual(v["reason"], "sources disagree")

    def test_single_source_is_left_out(self):
        v = generate.vote({"a": "4"}, {"a": 1})
        self.assertIsNone(v["value"])
        self.assertEqual(v["reason"], "single source")

    def test_two_agree_one_dissents(self):
        v = generate.vote({"a": "7/8", "b": "7/8", "c": "3/4"}, {"a": 1, "b": 2, "c": 3})
        self.assertEqual(v["value"], "7/8")


def _o(source, item, key, field, value, text=None, file="f.html"):
    return {"source": source, "file": file, "item": item, "key": key, "field": field, "value": value,
            "text": text if text is not None else value, "where": "test"}


PREC = {"a": 1, "b": 2, "c": 3}


class Build(unittest.TestCase):
    def test_row_needs_count_dia_length_and_nut(self):
        obs = [
            _o("a", "flange", "2|150", "count", "4"), _o("b", "flange", "2|150", "count", "4"),
            _o("a", "flange", "2|150", "dia", "5/8"), _o("b", "flange", "2|150", "dia", "5/8"),
            _o("a", "flange", "2|150", "length", "3-1/2"), _o("c", "flange", "2|150", "length", "3-1/2"),
            _o("a", "nut", "5/8", "F", "1-1/16"), _o("b", "nut", "5/8", "F", "1-1/16"),
            _o("a", "nut", "5/8", "H", "39/64"), _o("b", "nut", "5/8", "H", "39/64"),
            # 3|150 has no length consensus: left out
            _o("a", "flange", "3|150", "count", "4"), _o("b", "flange", "3|150", "count", "4"),
            _o("a", "flange", "3|150", "dia", "5/8"), _o("b", "flange", "3|150", "dia", "5/8"),
            _o("a", "flange", "3|150", "length", "3-1/2"),
        ]
        rows, review, _ = generate.build(obs, PREC)
        self.assertEqual(len(rows), 1)
        r = dict(zip(generate.COLUMNS, rows[0]))
        self.assertEqual((r["nps"], r["cls"], r["count"], r["boltDia"]), ("2", 150, 4, "5/8"))
        # 5/8 in = 15.875 mm; 3-1/2 in = 88.9 mm; 1-1/16 in = 26.9875 mm; 39/64 in = 15.478125 mm
        self.assertEqual(r["boltDiaMm"], 15.875)
        self.assertEqual(r["studLenMm"], 88.9)
        self.assertEqual(r["nutAfMm"], 26.9875)
        self.assertEqual(r["nutHMm"], 15.4781)
        self.assertIn("a+b", r["srcValue"])
        self.assertEqual(r["verifiedBy"], "script:bolting-b165-crosscheck")
        self.assertTrue(any(x["key"] == "3|150" and x["field"] == "length" for x in review))

    def test_nut_without_consensus_drops_row(self):
        obs = [
            _o("a", "flange", "2|150", "count", "4"), _o("b", "flange", "2|150", "count", "4"),
            _o("a", "flange", "2|150", "dia", "5/8"), _o("b", "flange", "2|150", "dia", "5/8"),
            _o("a", "flange", "2|150", "length", "3-1/2"), _o("b", "flange", "2|150", "length", "3-1/2"),
            _o("a", "nut", "5/8", "F", "1-1/16"),
        ]
        rows, review, _ = generate.build(obs, PREC)
        self.assertEqual(rows, [])

    def test_source_files_pool_and_votes_limit(self):
        # source a prints two lengths within 1/4 in on two pages: one vote, the longer; a third page
        # (file x.html) is barred from voting on length by the manifest.
        obs = [_o("a", "flange", "2|150", "length", "3-1/4", file="p.html"),
               _o("a", "flange", "2|150", "length", "3-1/2", file="q.html"),
               _o("a", "flange", "2|150", "length", "9", file="x.html"),
               _o("b", "flange", "2|150", "length", "3-1/2")]
        votes = generate.votes(obs, PREC, {("a", "x.html"): ["count", "dia"]})
        self.assertEqual(votes[("flange", "2|150", "length")]["value"], "3-1/2")
        self.assertEqual(votes[("flange", "2|150", "length")]["agree"], ["a", "b"])

    def test_source_contradicting_itself_has_no_vote(self):
        obs = [_o("a", "flange", "2|150", "count", "4"), _o("a", "flange", "2|150", "count", "8"),
               _o("b", "flange", "2|150", "count", "8"), _o("c", "flange", "2|150", "count", "8")]
        votes = generate.votes(obs, PREC)
        self.assertEqual(votes[("flange", "2|150", "count")]["value"], "8")
        self.assertEqual(votes[("flange", "2|150", "count")]["agree"], ["b", "c"])


class Masses(unittest.TestCase):
    def test_nut_mass_formula(self):
        # 1/2 heavy hex nut, F = 7/8 in = 22.225 mm, H = 31/64 in = 12.3031 mm, bore d = 12.7 mm:
        # hex = sqrt(3)/2 * 22.225^2 = 427.78 mm2; bore = pi/4 * 12.7^2 = 126.68 mm2; net 301.10 mm2
        # V = 301.10 * 12.3031 = 3704.5 mm3; m = 3704.5e-9 * 7850 = 0.02908 kg
        self.assertAlmostEqual(generate.nut_kg(22.225, 12.3031, 12.7, 7850), 0.02908, places=4)

    def test_stud_mass_formula(self):
        # 5/8 stud, 3-1/2 in long: pi/4 * 15.875^2 * 88.9 = 17596 mm3 -> * 7850e-9 = 0.1381 kg
        self.assertAlmostEqual(generate.stud_kg(15.875, 88.9, 7850), 0.1381, places=4)


@unittest.skipUnless(DATASET.exists(), "dataset not generated yet")
class GeneratedDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.rows = [dict(zip(cls.d["columns"], r)) for r in cls.d["rows"]]

    def test_shape(self):
        self.assertEqual(self.d["name"], "bolting.b165")
        self.assertEqual(self.d["kind"], "computed")
        self.assertEqual(self.d["columns"], generate.COLUMNS)
        self.assertEqual(self.d["units"], {"length": "mm"})
        keys = [(r["nps"], r["cls"]) for r in self.rows]
        self.assertEqual(len(keys), len(set(keys)))

    def test_no_mass_columns(self):
        # oet-datasets CLAUDE.md: computed datasets (bolting mass) store dimensions only
        self.assertFalse(any("kg" in c.lower() for c in self.d["columns"]))

    def test_mm_are_exact_inch_conversions(self):
        for r in self.rows:
            self.assertAlmostEqual(r["boltDiaMm"], float(parse_inch(r["boltDia"])) * 25.4, places=4)

    def test_counts_and_ranges(self):
        for r in self.rows:
            self.assertEqual(r["count"] % 4, 0, r)
            self.assertIn(r["cls"], (150, 300, 400, 600, 900, 1500, 2500))
            self.assertGreater(r["studLenMm"], 3 * r["nutHMm"], r)  # stud carries two nuts + flanges
            self.assertGreater(r["nutAfMm"], r["boltDiaMm"], r)
            self.assertTrue(r["verifiedBy"].startswith("script:"), r)

    def test_heavier_class_never_shorter_or_thinner(self):
        order = [150, 300, 400, 600, 900, 1500, 2500]
        by = {(r["nps"], r["cls"]): r for r in self.rows}
        for (nps, cls), r in by.items():
            for c2 in order[order.index(cls) + 1:]:
                r2 = by.get((nps, c2))
                if r2:
                    self.assertGreaterEqual(r2["studLenMm"], r["studLenMm"], (nps, cls, c2))
                    self.assertGreaterEqual(r2["count"] * r2["boltDiaMm"] ** 2,
                                            r["count"] * r["boltDiaMm"] ** 2, (nps, cls, c2))

    def test_covers_core_sizes(self):
        keys = {(r["nps"], r["cls"]) for r in self.rows}
        for cls in (150, 300, 600):
            for nps in ("1/2", "1", "2", "4", "6", "8", "12", "24"):
                self.assertIn((nps, cls), keys)

    def test_verification_rows_match(self):
        v = json.loads(VERIFICATION.read_text())
        self.assertEqual(len(v["rows"]), len(self.rows))
        vc = v["columns"]
        by = {(r["nps"], r["cls"]): r for r in self.rows}
        for row in v["rows"]:
            x = dict(zip(vc, row))
            r = by[(x["nps"], x["cls"])]
            self.assertEqual(x["count"], r["count"])
            self.assertEqual(x["boltDia"], r["boltDia"])
            # the second source's printed length lies within the 1/4 in (6.35 mm) agreement window
            self.assertLessEqual(abs(x["studLenMm"] - r["studLenMm"]), 6.35 + 1e-6)
            self.assertNotEqual(x["source"], "")

    def test_rerun_reproduces_committed_files(self):
        manifest = json.loads((HERE / "sources.json").read_text())
        obs = generate.load_observations(OBS)
        prec = {s["id"]: s["precedence"] for s in manifest["sources"]}
        rows, _, _ = generate.build(obs, prec, manifest["retrieved"], generate.restrictions_of(manifest))
        self.assertEqual(rows, self.d["rows"])

    def test_published_nut_weights_close_to_formula(self):
        # engineersedge prints approximate nut weights (lb); the hex-prism formula at 7850 kg/m3
        # should land within 12 % (chamfers remove a little, threads add a little).
        v = json.loads(VERIFICATION.read_text())
        checked = 0
        for size, pub_lb, comp_kg in v["nuts"]["rows"]:
            pub_kg = pub_lb * 0.45359237
            self.assertLess(abs(comp_kg - pub_kg) / pub_kg, 0.12, size)
            checked += 1
        self.assertGreater(checked, 10)


if __name__ == "__main__":
    unittest.main(verbosity=1)
