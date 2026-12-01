"""Tests for the flange.texasflange extractor and generator.

Run all dataset tests:  python -I scripts/run_tests.py
(or run this file directly: python -I scripts/flange.texasflange/test_flange_texasflange.py)

Hand arithmetic in comments uses the exact pound: 1 lb = 0.45359237 kg, 1 in = 25.4 mm.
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
from flangenorm import assign_series_nps, catalogue_nps, weight_value  # noqa: E402

DATASET = ROOT / "datasets" / "flange.texasflange.json"
VERIFICATION = ROOT / "verification" / "flange.texasflange.json"
OBS = HERE / "input" / "observations.csv"


def _obs(source, nps, typ, value, unit="lb", standard="B16.5", cls=150, where="p", text=None,
         length_in="", per_in_lb=""):
    return {"source": source, "standard": standard, "cls": str(cls), "nps": nps, "type": typ,
            "value": "" if value is None else str(value), "unit": unit,
            "text": text if text is not None else ("" if value is None else str(value)),
            "lengthIn": str(length_in), "perInLb": str(per_in_lb), "where": where}


def _row(d, nps, cls, typ):
    cols = d["columns"]
    for r in d["rows"]:
        if r[0] == nps and r[1] == cls and r[2] == typ:
            return dict(zip(cols, r))
    return None


class Normalisation(unittest.TestCase):
    def test_catalogue_nps_glyphs(self):
        # The catalogue prints vulgar fractions; the LWN pages print '1 1/4'.
        cases = {"½": Fraction(1, 2), "¾": Fraction(3, 4), "1¼": Fraction(5, 4), "2½": Fraction(5, 2),
                 "1 1/4": Fraction(5, 4), "1/2": Fraction(1, 2), "24": Fraction(24), "S52": None, "SO": None}
        for text, v in cases.items():
            self.assertEqual(catalogue_nps(text), v, text)

    def test_weight_value(self):
        self.assertEqual(weight_value("11.5"), 11.5)
        self.assertEqual(weight_value("10,529"), 10529.0)
        for garbled in ("27i?", "=2040", "124?", "", "….", "5:75", "86373|x"):
            self.assertIsNone(weight_value(garbled), garbled)

    def test_series_nps_from_row_order(self):
        # B16.47 rows run 26, 28, ... in steps of 2. OCR garbles some first cells ('S52' for 52,
        # 'SO' for 50, or nothing); the row position still fixes the size when most rows agree.
        anchors = [26, 28, None, 32, 34, 36, 38, 40, 42, 44, 46, 48, None, None, 54, 56, 58, 60]
        self.assertEqual(assign_series_nps(anchors), list(range(26, 61, 2)))
        # Rows that do not line up with the majority are refused, not guessed.
        with self.assertRaises(ValueError):
            assign_series_nps([26, 30, 28, 34])


class Agreement(unittest.TestCase):
    def test_lb_against_kg(self):
        # 26 lb x 0.45359237 = 11.7934 kg; wermac prints 11.7 (it converts at 0.45 lb/kg and rounds).
        self.assertTrue(generate.agrees(26, "lb", 11.7, "kg"))
        # 1 lb = 0.4536 kg; wermac 0.5.
        self.assertTrue(generate.agrees(1, "lb", 0.5, "kg"))
        # 4.5 lb = 2.0412 kg; wermac 2.1 (|diff| 0.059 <= 0.1).
        self.assertTrue(generate.agrees(4.5, "lb", 2.1, "kg"))
        # 1608 lb = 729.38 kg; wermac 723.6 (= 1608 x 0.45): 0.8 % off, inside 1 %.
        self.assertTrue(generate.agrees(1608, "lb", 723.6, "kg"))
        # Class 600 NPS 8 threaded: the catalogue prints 15 lb, wermac 51.8 kg (= 115 lb). Refused.
        self.assertFalse(generate.agrees(15, "lb", 51.8, "kg"))

    def test_lb_against_lb_is_exact(self):
        self.assertTrue(generate.agrees(373, "lb", 373.0, "lb"))
        self.assertFalse(generate.agrees(373, "lb", 86373, "lb"))
        self.assertTrue(generate.agrees(6.5, "lb", 6.50, "lb"))


class Consensus(unittest.TestCase):
    def test_kept_single_and_dissent(self):
        obs = [
            _obs("tf-catalogue", "6", "WN", 26), _obs("wermac", "6", "WN", 11.7, unit="kg"),
            _obs("tf-catalogue", "8", "TH", 15, cls=600), _obs("wermac", "8", "TH", 51.8, unit="kg", cls=600),
            _obs("tf-catalogue", "3", "SO", 9),
            _obs("tf-catalogue", "44", "BL", None, standard="B16.47A", text="27i?"),
            _obs("tf-website", "44", "BL", 2717, standard="B16.47A"),
        ]
        res = generate.build(obs)
        keys = [(r["nps"], r["cls"], r["type"]) for r in res.rows]
        self.assertEqual(keys, [("6", 150, "WN")])
        # 26 lb x 0.45359237 = 11.79340162 -> 11.793 kg
        self.assertEqual(res.rows[0]["massKg"], 11.793)
        self.assertEqual(res.rows[0]["verifiedBy"], "script:flange-texasflange-crosscheck")
        reasons = {(l["nps"], l["type"]): l["reason"] for l in res.left_out}
        self.assertEqual(reasons[("8", "TH")], "sources disagree")
        self.assertEqual(reasons[("3", "SO")], "single source")
        self.assertEqual(reasons[("44", "BL")], "catalogue cell unreadable")

    def test_series_b_type_label_and_lwn_columns(self):
        obs = [
            _obs("tf-catalogue", "26", "WN-B", 120, standard="B16.47B"),
            _obs("tf-website", "26", "WN-B", 120, standard="B16.47B"),
            _obs("tf-catalogue", "1/2", "LWN", 3, length_in=9, per_in_lb=0.3),
            _obs("tf-website", "1/2", "LWN", 3, length_in=9, per_in_lb=0.3),
        ]
        res = generate.build(obs)
        by = {(r["nps"], r["type"]): r for r in res.rows}
        self.assertEqual(by[("26", "WN-B")]["standard"], "B16.47 Series B")
        # 120 lb x 0.45359237 = 54.4310844 -> 54.431 kg
        self.assertEqual(by[("26", "WN-B")]["massKg"], 54.431)
        lwn = by[("1/2", "LWN")]
        # 3 lb -> 1.36077711 -> 1.361 kg; L 9 in = 228.6 mm; 0.3 lb/in = 0.136077711 kg / 25.4 mm = 0.00535739 kg/mm
        self.assertEqual((lwn["massKg"], lwn["lengthMm"], lwn["kgPerMm"]), (1.361, 228.6, 0.005357))

    def test_lwn_length_must_agree_too(self):
        obs = [_obs("tf-catalogue", "1/2", "LWN", 3, length_in=9, per_in_lb=0.3),
               _obs("tf-website", "1/2", "LWN", 3, length_in=12, per_in_lb=0.3)]
        res = generate.build(obs)
        self.assertEqual(res.rows, [])
        self.assertEqual(res.left_out[0]["reason"], "sources disagree")


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.v = json.loads(VERIFICATION.read_text())

    def test_shape(self):
        d = self.d
        self.assertEqual(d["name"], "flange.texasflange")
        self.assertEqual(d["kind"], "transcribed")
        self.assertEqual(d["units"], {"mass": "kg", "length": "mm"})
        self.assertEqual(d["columns"][:4], ["nps", "cls", "type", "standard"])
        for c in ("massKg", "srcValue", "verifiedBy", "verifiedOn"):
            self.assertIn(c, d["columns"])
        keys = [(r[0], r[1], r[2]) for r in d["rows"]]
        self.assertEqual(len(keys), len(set(keys)))
        vb = d["columns"].index("verifiedBy")
        self.assertTrue(all(r[vb] for r in d["rows"]))
        self.assertEqual(len(self.v["rows"]), len(d["rows"]))

    def test_golden_rows(self):
        d = self.d
        # p.10, Class 150 NPS 6 weld neck: '26' lb -> 26 x 0.45359237 = 11.793 kg (wermac 11.7 kg)
        self.assertEqual(_row(d, "6", 150, "WN")["massKg"], 11.793)
        # p.10, Class 150 NPS 1/2 slip-on: '1' lb -> 0.454 kg
        self.assertEqual(_row(d, "1/2", 150, "SO")["massKg"], 0.454)
        # p.12, Class 2500 NPS 12 blind: '1464' lb -> 664.059 kg (1464 x 0.45359237 = 664.0592)
        self.assertEqual(_row(d, "12", 2500, "BL")["massKg"], 664.059)
        # p.17, B16.47 Series A Class 150 NPS 26 weld neck '300' lb, blind '702' lb
        #   300 x 0.45359237 = 136.0777 -> 136.078; 702 x 0.45359237 = 318.4218 -> 318.422
        self.assertEqual(_row(d, "26", 150, "WN")["massKg"], 136.078)
        self.assertEqual(_row(d, "26", 150, "BL")["massKg"], 318.422)
        # p.23, Series B Class 150 NPS 60 weld neck '850' lb -> 385.554 kg (850 x 0.45359237 = 385.5535)
        self.assertEqual(_row(d, "60", 150, "WN-B")["massKg"], 385.554)
        # p.56, Class 150 LWN NPS 24: base '423' lb at L '12' in, '25' lb per inch
        #   423 x 0.45359237 = 191.8696 -> 191.870; 12 x 25.4 = 304.8 mm; 25 x 0.45359237 / 25.4 = 0.446449 kg/mm
        r = _row(d, "24", 150, "LWN")
        self.assertEqual((r["massKg"], r["lengthMm"], r["kgPerMm"]), (191.87, 304.8, 0.446449))

    def test_catalogue_typo_left_out(self):
        # p.11 prints Class 600 NPS 8 threaded and socket weld as '15' (slip-on 115); wermac has 51.8 kg.
        self.assertIsNone(_row(self.d, "8", 600, "TH"))
        self.assertIsNone(_row(self.d, "8", 600, "SW"))
        self.assertIsNotNone(_row(self.d, "8", 600, "SO"))

    def test_no_threaded_2500_slip_on(self):
        # p.12 prints '….' for Class 2500 slip-on and socket weld: no rows.
        self.assertFalse([r for r in self.d["rows"] if r[1] == 2500 and r[2] in ("SO", "SW")])

    def test_regenerates_identically(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(OBS), str(t / "d.json"),
                            str(t / "v.json"), str(t / "r.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "v.json").read_text(), VERIFICATION.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())


if __name__ == "__main__":
    unittest.main()
