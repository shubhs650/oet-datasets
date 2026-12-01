"""Tests for scripts/lib/sections.py (designation labels, printed numbers, consensus).

Run all dataset tests:  python -I scripts/run_tests.py
Inputs here are synthetic: they test the rules, not any dataset value.
"""
from __future__ import annotations

import pathlib
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sections as s  # noqa: E402


class Numbers(unittest.TestCase):
    def test_printed_numbers(self):
        # (text, value, half of the last printed digit)
        cases = {
            "79,5": ("79.5", "0.05"), "1 077": ("1077", "0.5"), "13.3": ("13.3", "0.05"),
            "17.25": ("17.25", "0.005"), "6": ("6", "0.5"), "0.85": ("0.85", "0.005"),
            "44,6": ("44.6", "0.05"), "1 194": ("1194", "0.5"),
        }
        for text, (v, h) in cases.items():
            n = s.parse_number(text)
            self.assertIsNotNone(n, text)
            self.assertEqual(n.value, Decimal(v), text)
            self.assertEqual(n.half, Decimal(h), text)
        for bad in ("", "-", "abc", "1,2,3", "√", "12..5"):
            self.assertIsNone(s.parse_number(bad), bad)

    def test_lb_per_ft_conversion(self):
        # 1 lb/ft = 0.45359237 kg / 0.3048 m = 1.488163943569553... kg/m (exact unit definitions)
        m = s.mass("10", "lb/ft")
        self.assertEqual(m.kg.quantize(Decimal("0.000001")), Decimal("14.881639"))
        # half of the last printed digit converts too: 0.5 lb/ft = 0.744082 kg/m
        self.assertEqual(m.half.quantize(Decimal("0.000001")), Decimal("0.744082"))
        k = s.mass("79,5", "kg/m")
        self.assertEqual((k.kg, k.half), (Decimal("79.5"), Decimal("0.05")))


class Agreement(unittest.TestCase):
    def test_interval_overlap(self):
        a = s.mass("5.59", "kg/m")      # [5.585, 5.595]
        b = s.mass("5,6", "kg/m")       # [5.55, 5.65]
        c = s.mass("5.60", "kg/m")      # [5.595, 5.605]: only touches a
        self.assertTrue(s.agree(a, b))
        self.assertFalse(s.agree(a, c))
        self.assertTrue(s.agree(b, c))

    def test_units_mix(self):
        # 105 lb/ft = 156.257 kg/m +- 0.744; 157 kg/m +- 0.5 -> |0.743| < 1.244 agree
        self.assertTrue(s.agree(s.mass("105", "lb/ft"), s.mass("157", "kg/m")))
        # 105 lb/ft vs 158 kg/m -> |1.743| > 1.244 disagree
        self.assertFalse(s.agree(s.mass("105", "lb/ft"), s.mass("158", "kg/m")))


class Labels(unittest.TestCase):
    def test_european(self):
        cases = {
            "IPE 200": ("IPE 200", "IPE"), "IPE A 400": ("IPE A 400", "IPE A"),
            "IPEA 400": ("IPE A 400", "IPE A"), "IPE O 450": ("IPE O 450", "IPE O"),
            "IPE AA 550 #": ("IPE AA 550", "IPE AA"), "IPE 750 x 137": ("IPE 750X137", "IPE"),
            "HE 300 A": ("HEA 300", "HEA"), "HE 300 AA )": ("HEAA 300", "HEAA"),
            "HEB 300": ("HEB 300", "HEB"), "HE 100 M": ("HEM 100", "HEM"),
            "HE 1000 x 584 )": ("HE 1000X584", "HE"), "HE-B 200": ("HEB 200", "HEB"),
            "UPN 200": ("UPN 200", "UPN"), "UPN200": ("UPN 200", "UPN"),
            "L 50 x 50 x 5": ("L 50X50X5", "L equal"), "200 x 100 x 10": ("L 200X100X10", "L unequal"),
            "L 200 x 100 x 16#": ("L 200X100X16", "L unequal"), "L 100 x 100 x 6.5": ("L 100X100X6.5", "L equal"),
        }
        for text, want in cases.items():
            self.assertEqual(s.eu_designation(text), want, text)
        for bad in ("Designation", "W 8 x 31", "UPE 200", "IPN 200", "HL 1000 x 343"):
            self.assertIsNone(s.eu_designation(bad), bad)

    def test_etb_he_suffix(self):
        self.assertEqual(s.eu_designation("340A", series_hint="HE"), ("HEA 340", "HEA"))
        self.assertEqual(s.eu_designation("100M", series_hint="HE"), ("HEM 100", "HEM"))

    def test_american(self):
        cases = {
            "W 8 x 31": ("W8X31", "W"), "W8X31": ("W8X31", "W"), "C 3 x 4.1": ("C3X4.1", "C"),
            "MC18X51.9": ("MC18X51.9", "MC"), "S 24 x 121": ("S24X121", "S"), "HP 14 x 73": ("HP14X73", "HP"),
            "L12X12X1-3/8": ("L12X12X1-3/8", "L equal"), "L 3 1/2 x 3 x 1/4": ("L3-1/2X3X1/4", "L unequal"),
            "M12.5X12.4": ("M12.5X12.4", "M"),
        }
        for text, want in cases.items():
            self.assertEqual(s.us_designation(text), want, text)
        self.assertIsNone(s.us_designation("WT8X25"))
        self.assertIsNone(s.us_designation("IPE 200"))

    def test_indian(self):
        cases = {
            "MB 200": ("ISMB 200", "ISMB"), "ISMB 200": ("ISMB 200", "ISMB"), "ISMB200": ("ISMB 200", "ISMB"),
            "MC 75": ("ISMC 75", "ISMC"), "MCP 200": ("ISMCP 200", "ISMCP"), "JB 150": ("ISJB 150", "ISJB"),
            "SC 200": ("ISSC 200", "ISSC"), "HB 150": ("ISHB 150", "ISHB"), "WB 600": ("ISWB 600", "ISWB"),
            "LC 75": ("ISLC 75", "ISLC"), "JC 100": ("ISJC 100", "ISJC"), "LB 75": ("ISLB 75", "ISLB"),
            "ISA 50X50X6": ("ISA 50X50X6", "ISA equal"), "ISA 200X100X10": ("ISA 200X100X10", "ISA unequal"),
            "HB 150 @ 30.6": ("ISHB 150 @ 30.6", "ISHB"), "ISHB 150 @30.6": ("ISHB 150 @ 30.6", "ISHB"),
        }
        for text, want in cases.items():
            self.assertEqual(s.is_designation(text), want, text)
        self.assertIsNone(s.is_designation("ISMB"))


def _o(source, des, text, unit="kg/m", series="IPE"):
    m = s.mass(text, unit)
    return {"source": source, "designation": des, "series": series, "massText": text, "unit": unit,
            "kgPerM": str(m.kg), "halfKg": str(m.half), "where": "test"}


PREC = {"a": 1, "b": 2, "c": 3}


class Consensus(unittest.TestCase):
    def test_two_agree_one_dissents(self):
        acc, rev = s.consensus([_o("a", "IPE 200", "22,4"), _o("b", "IPE 200", "22.4"),
                                _o("c", "IPE 200", "24.2")], PREC)
        self.assertEqual(len(acc), 1)
        self.assertEqual(acc[0]["massText"], "22,4")
        self.assertEqual(acc[0]["source"], "a")
        self.assertEqual(acc[0]["agree"], ["a", "b"])
        self.assertEqual(acc[0]["dissent"], {"c": "24.2"})
        self.assertEqual(rev, [])

    def test_more_precise_lower_precedence_still_agrees(self):
        acc, _ = s.consensus([_o("b", "UPN 50", "5.59"), _o("c", "UPN 50", "5,6")], PREC)
        self.assertEqual(acc[0]["source"], "b")
        self.assertEqual(acc[0]["agree"], ["b", "c"])

    def test_single_source_left_out(self):
        acc, rev = s.consensus([_o("a", "IPE 80", "6,0")], PREC)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0]["reason"], "single source")

    def test_disagreement_left_out(self):
        acc, rev = s.consensus([_o("a", "IPE 80", "6,0"), _o("b", "IPE 80", "6.4")], PREC)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0]["reason"], "sources disagree")

    def test_tie_two_against_two_left_out(self):
        obs = [_o("a", "X 1", "1.0"), _o("b", "X 1", "1.0"), _o("c", "X 1", "2.0"), _o("d", "X 1", "2.0")]
        acc, rev = s.consensus(obs, {**PREC, "d": 4})
        self.assertEqual(acc, [])
        self.assertEqual(rev[0]["reason"], "sources disagree")

    def test_source_listing_one_designation_twice_counts_once(self):
        acc, rev = s.consensus([_o("a", "IPE 80", "6,0"), _o("a", "IPE 80", "6,0")], PREC)
        self.assertEqual(acc, [])
        self.assertEqual(rev[0]["reason"], "single source")

    def test_source_contradicting_itself_is_ignored(self):
        obs = [_o("a", "IPE 80", "6,0"), _o("a", "IPE 80", "7,0"), _o("b", "IPE 80", "6.0"), _o("c", "IPE 80", "6.0")]
        acc, _ = s.consensus(obs, PREC)
        self.assertEqual(acc[0]["agree"], ["b", "c"])
        self.assertEqual(acc[0]["selfConflict"], {"a": ["6,0", "7,0"]})

    def test_kg_per_m_value(self):
        self.assertEqual(s.kg_per_m_value(_o("a", "W8X31", "31", "lb/ft")), 46.133)
        self.assertEqual(s.kg_per_m_value(_o("a", "IPE 200", "22,4")), 22.4)


if __name__ == "__main__":
    unittest.main(verbosity=1)
