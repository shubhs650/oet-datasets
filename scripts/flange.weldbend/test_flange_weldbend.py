"""Tests for the flange.weldbend extractor, generator and the cross-check against flange.texasflange.

Run all dataset tests:  python -I scripts/run_tests.py
(or run this file directly: python -I scripts/flange.weldbend/test_flange_weldbend.py)

Hand arithmetic in comments uses the exact pound: 1 lb = 0.45359237 kg. The Weldbend metric
catalogue converts at 0.45359 kg/lb and prints kilograms to 0.01 kg.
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
import crosscheck  # noqa: E402
import extract  # noqa: E402
import generate  # noqa: E402

DATASET = ROOT / "datasets" / "flange.weldbend.json"
VERIFICATION = ROOT / "verification" / "flange.weldbend.json"
TEXASFLANGE = ROOT / "datasets" / "flange.texasflange.json"
OBS = HERE / "input" / "observations.csv"


def _w(text, x0, top, width=None):
    """A pdfplumber-like word dict."""
    width = width if width is not None else 6 * len(text)
    return {"text": text, "x0": float(x0), "x1": float(x0 + width), "top": float(top), "bottom": float(top + 9)}


def _page_words(rows, cls="150"):
    """Synthetic 'calculated flange weights' page laid out like p.99: header words at the x
    positions the catalogue uses, one line per (section marker | data row)."""
    ws = [_w("calculated", 401, 37), _w("Flange", 483, 37), _w("weights", 535, 37),
          _w("class", 282, 81), _w(cls, 335, 81),
          _w("diameter", 172, 119, 39), _w("threaded", 260, 117, 40), _w("weld", 347.5, 123, 20),
          _w("neck", 369, 123, 20), _w("blind", 446, 123, 21), _w("lap", 527, 123, 15),
          _w("joint", 543, 123, 20), _w("&", 261, 129, 6), _w("slip-on", 269, 129, 30)]
    top = 155
    for r in rows:
        if isinstance(r, str):
            ws += [_w(t, 62 + 30 * i, top) for i, t in enumerate(r.split())]
        else:
            nps, od, *vals = r
            parts = nps.split()
            if len(parts) == 2:
                ws += [_w(parts[0], 128.7, top, 5), _w(parts[1], 135.7, top, 8)]
            else:
                ws.append(_w(parts[0], 143.7 - 6 * len(parts[0]), top, 6 * len(parts[0])))
            ws.append(_w(od, 182.4, top, 18))
            for x, v in zip((270.7, 359.1, 447.4, 535.8), vals):
                ws.append(_w(v, x + 9 - 3 * len(v), top, 6 * len(v)))
        top += 16
    return ws


def _obs(source, nps, typ, value, unit=None, standard="B16.5", cls=150, column=None, where=None):
    unit = unit or ("lb" if source == "wb-catalogue" else "kg")
    where = where or ("catalogue p.99" if source == "wb-catalogue" else "metric catalogue p.99")
    column = column or {"SO": "threaded & slip-on", "TH": "threaded & slip-on", "WN": "weld neck",
                        "BL": "blind", "LJ": "lap joint"}.get(typ.split("-")[0], typ)
    return {"source": source, "standard": standard, "cls": str(cls), "nps": nps, "type": typ,
            "value": "" if value is None else f"{value:g}", "unit": unit,
            "text": "" if value is None else str(value), "column": column, "where": where}


def _row(d, nps, cls, typ):
    cols = d["columns"]
    for r in d["rows"]:
        if r[0] == nps and r[1] == cls and r[2] == typ:
            return dict(zip(cols, r))
    return None


class PageParsing(unittest.TestCase):
    def test_columns_sections_and_shared_slip_on_cell(self):
        words = _page_words(["asme b16.5", ("1/2", "3.50", "2.00", "2.00", "2.00", "1.00"),
                             ("1 1/4", "4.62", "3.00", "3.00", "3.00", "3.00"),
                             ("24", "32.00", "220.00", "268.00", "430.00", "275.00"),
                             "asme b16.47 series a", ("30", "38.75", "—", "400.00", "982.00", "—"),
                             "asme b16.47 series b", ("30", "34.94", "—", "150.00", "543.00", "—")])
        cls, rows = extract.parse_weight_page(words)
        self.assertEqual(cls, 150)
        got = [(std, nps, cells) for std, nps, od, cells in rows]
        self.assertEqual(got[0], ("B16.5", "1/2", {"threaded & slip-on": "2.00", "weld neck": "2.00",
                                                   "blind": "2.00", "lap joint": "1.00"}))
        # '1' and '1/4' are two words in the NPS column: one size, 1-1/4.
        self.assertEqual(got[1][1], "1-1/4")
        # '—' cells (B16.47 slip-on and lap joint are not made) are not observations.
        self.assertEqual(got[3], ("B16.47A", "30", {"weld neck": "400.00", "blind": "982.00"}))
        self.assertEqual(got[4][0], "B16.47B")

    def test_observations_split_threaded_and_slip_on(self):
        rows = [("B16.5", "6", "11.00", {"threaded & slip-on": "19.00", "weld neck": "26.00"}),
                ("B16.47B", "36", "41.62", {"weld neck": "240.00", "blind": "890.00"})]
        obs = extract.observations("wb-catalogue", "lb", 99, 150, rows)
        keys = [(o["nps"], o["type"], o["value"], o["column"]) for o in obs]
        self.assertEqual(keys, [("6", "SO", "19", "threaded & slip-on"), ("6", "TH", "19", "threaded & slip-on"),
                                ("6", "WN", "26", "weld neck"), ("36", "WN-B", "240", "weld neck"),
                                ("36", "BL-B", "890", "blind")])
        self.assertEqual(obs[0]["where"], "catalogue p.99")
        # Class 2500 has no slip-on (p.97 lists threaded, lap joint, weld neck): the shared cell is TH only.
        obs = extract.observations("wb-catalogue", "lb", 104, 2500, rows[:1])
        self.assertEqual([o["type"] for o in obs], ["TH", "WN"])

    def test_misaligned_value_is_refused(self):
        # A value sitting between two column centres belongs to neither: the page is refused.
        words = _page_words(["asme b16.5", ("1/2", "3.50", "2.00", "2.00", "2.00", "1.00")])
        words[-1]["x0"] += 45
        words[-1]["x1"] += 45
        with self.assertRaises(ValueError):
            extract.parse_weight_page(words)

    def test_missing_cell_is_refused(self):
        words = _page_words(["asme b16.5", ("1/2", "3.50", "2.00", "2.00", "2.00", "1.00")])
        with self.assertRaises(ValueError):
            extract.parse_weight_page(words[:-1])


class MetricAgreement(unittest.TestCase):
    def test_single_conversion(self):
        # 26 lb x 0.45359 = 11.7933 -> metric prints 11.79
        self.assertEqual(generate.metric_fit(26, 11.79), {"single"})
        # 1185 lb x 0.45359 = 537.504 -> 537.50 (x 0.45359237 = 537.507 would print 537.51)
        self.assertEqual(generate.metric_fit(1185, 537.50), {"single"})
        # 11398 lb x 0.45359 = 5170.018 -> 5170.02
        self.assertEqual(generate.metric_fit(11398, 5170.02), {"single"})
        # 1 lb -> 0.45
        self.assertEqual(generate.metric_fit(1, 0.45), {"single"})

    def test_double_conversion(self):
        # The metric Class 600 B16.5 page multiplies by 0.45359 twice: 2 lb x 0.205744 = 0.411 -> 0.41
        self.assertEqual(generate.metric_fit(2, 0.41), {"double"})
        # 37 lb x 0.205744 = 7.6125 -> 7.61
        self.assertEqual(generate.metric_fit(37, 7.61), {"double"})
        # 81 lb x 0.205744 = 16.6652; the page prints 16.66 (truncated): within one unit in the last place.
        self.assertEqual(generate.metric_fit(81, 16.66), {"double"})

    def test_no_fit(self):
        # 15 lb would print 6.80 (single) or 3.09 (double); 52.16 kg (= 115 lb) fits neither.
        self.assertEqual(generate.metric_fit(15, 52.16), set())
        # 26 lb x 0.45359 = 11.7933: 11.81 is more than one unit in the last place away.
        self.assertEqual(generate.metric_fit(26, 11.81), set())


class Consensus(unittest.TestCase):
    def test_kept_left_out_and_values(self):
        obs = [
            _obs("wb-catalogue", "6", "WN", 26), _obs("wb-metric", "6", "WN", 11.79),
            _obs("wb-catalogue", "6", "SO", 19), _obs("wb-metric", "6", "SO", 8.62),
            _obs("wb-catalogue", "8", "BL", 47), _obs("wb-metric", "8", "BL", 31.75),
            _obs("wb-catalogue", "10", "BL", 70),
        ]
        res = generate.build(obs)
        keys = [(r["nps"], r["cls"], r["type"]) for r in res.rows]
        self.assertEqual(keys, [("6", 150, "WN"), ("6", 150, "SO")])
        by = {r["type"]: r for r in res.rows}
        # 26 lb x 0.45359237 = 11.79340162 -> 11.793 kg
        self.assertEqual(by["WN"]["massKg"], 11.793)
        # 19 lb x 0.45359237 = 8.61825503 -> 8.618 kg; metric 19 x 0.45359 = 8.618 -> 8.62
        self.assertEqual(by["SO"]["massKg"], 8.618)
        self.assertEqual(by["WN"]["verifiedBy"], "script:flange-weldbend-crosscheck")
        self.assertEqual(by["WN"]["srcValue"], "26 lb [catalogue p.99, weld neck]; agree: wb-metric 11.79 kg")
        reasons = {(l["nps"], l["type"]): l["reason"] for l in res.left_out}
        # 47 lb -> 21.32 kg expected; 31.75 is the 70 lb cell (a shifted row): refused.
        self.assertEqual(reasons[("8", "BL")], "readings disagree")
        self.assertEqual(reasons[("10", "BL")], "single reading")

    def test_double_converted_block_is_accepted_as_a_block(self):
        # Every cell of the (Class 600, B16.5) block fits lb x 0.45359^2: the block is read as a
        # double-converted page, and each kept row says so. The dataset value is still lb x 0.45359237.
        obs = [_obs("wb-catalogue", "1/2", "WN", 3, cls=600), _obs("wb-metric", "1/2", "WN", 0.62, cls=600),
               _obs("wb-catalogue", "4", "WN", 42, cls=600), _obs("wb-metric", "4", "WN", 8.64, cls=600),
               _obs("wb-catalogue", "6", "WN", 81, cls=600), _obs("wb-metric", "6", "WN", 16.66, cls=600)]
        res = generate.build(obs)
        self.assertEqual(len(res.rows), 3)
        # 42 lb x 0.45359237 = 19.05087954 -> 19.051 kg
        self.assertEqual(_by(res.rows, "4", "WN")["massKg"], 19.051)
        self.assertIn("metric page converts twice", _by(res.rows, "4", "WN")["srcValue"])
        self.assertEqual(res.blocks[("B16.5", 600)], "double")

    def test_mixed_block_keeps_only_the_majority_factor(self):
        # Two cells fit single conversion, one fits only double: the odd one is left out.
        obs = [_obs("wb-catalogue", "6", "WN", 26), _obs("wb-metric", "6", "WN", 11.79),
               _obs("wb-catalogue", "8", "WN", 42), _obs("wb-metric", "8", "WN", 19.05),
               _obs("wb-catalogue", "10", "WN", 54), _obs("wb-metric", "10", "WN", 11.11)]
        res = generate.build(obs)
        self.assertEqual([r["nps"] for r in res.rows], ["6", "8"])
        self.assertEqual(res.left_out[0]["reason"], "readings disagree")

    def test_series_b_label(self):
        obs = [_obs("wb-catalogue", "36", "BL-B", 890, standard="B16.47B"),
               _obs("wb-metric", "36", "BL-B", 403.70, standard="B16.47B")]
        res = generate.build(obs)
        self.assertEqual(res.rows[0]["standard"], "B16.47 Series B")
        # 890 lb x 0.45359237 = 403.6972093 -> 403.697 kg (metric 890 x 0.45359 = 403.695 -> 403.70)
        self.assertEqual(res.rows[0]["massKg"], 403.697)


def _by(rows, nps, typ):
    return next(r for r in rows if r["nps"] == nps and r["type"] == typ)


class CrossCheck(unittest.TestCase):
    def test_tolerance(self):
        # Equal pounds agree.
        self.assertEqual(crosscheck.classify(26, 26), "equal")
        # 1 lb vs 2 lb: whole-pound rounding of a ~1.5 lb part; 1 lb apart is within tolerance.
        self.assertEqual(crosscheck.classify(1, 2), "within")
        # 100 vs 104.5: 4.5 / 104.5 = 4.3 % <= 5 %.
        self.assertEqual(crosscheck.classify(100, 104.5), "within")
        # 253 vs 280: 27 / 280 = 9.6 % > 5 % and 27 lb > 1 lb.
        self.assertEqual(crosscheck.classify(253, 280), "outside")

    def test_report_counts(self):
        tf = {"columns": ["nps", "cls", "type", "massKg", "srcValue"],
              "rows": [["6", 150, "WN", 11.793, "26 lb [catalogue p.10]"],
                       ["18", 300, "SO", 114.759, "253 lb [catalogue p.10]"],
                       ["8", 150, "SW", 13.608, "30 lb [catalogue p.10]"]]}
        wb = {"columns": ["nps", "cls", "type", "massKg", "srcValue"],
              "rows": [["6", 150, "WN", 11.793, "26 lb [catalogue p.99, weld neck]"],
                       ["18", 300, "SO", 127.006, "280 lb [catalogue p.100, threaded & slip-on]"],
                       ["8", 150, "LJ", 13.608, "30 lb [catalogue p.99, lap joint]"]]}
        rep = crosscheck.compare(tf, wb)
        self.assertEqual(rep["counts"], {"common": 2, "equal": 1, "within": 0, "outside": 1,
                                         "only texasflange": 1, "only weldbend": 1})
        self.assertEqual(rep["outside"][0][:3], ("18", 300, "SO"))


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(DATASET.read_text())
        cls.v = json.loads(VERIFICATION.read_text())

    def test_shape(self):
        d = self.d
        self.assertEqual(d["name"], "flange.weldbend")
        self.assertEqual(d["kind"], "transcribed")
        self.assertEqual(d["units"], {"mass": "kg", "length": "mm"})
        self.assertEqual(d["columns"][:3], ["nps", "cls", "type"])
        for c in ("massKg", "srcValue", "verifiedBy", "verifiedOn"):
            self.assertIn(c, d["columns"])
        keys = [(r[0], r[1], r[2]) for r in d["rows"]]
        self.assertEqual(len(keys), len(set(keys)))
        vb = d["columns"].index("verifiedBy")
        self.assertTrue(all(r[vb] for r in d["rows"]))
        self.assertEqual(len(self.v["rows"]), len(d["rows"]))
        types = {r[2] for r in d["rows"]}
        self.assertEqual(types, {"WN", "SO", "TH", "LJ", "BL", "WN-B", "BL-B"})

    def test_golden_rows(self):
        d = self.d
        # p.99, Class 150 NPS 6 weld neck '26.00' lb -> 26 x 0.45359237 = 11.793 kg (metric 11.79)
        self.assertEqual(_row(d, "6", 150, "WN")["massKg"], 11.793)
        # p.99, Class 150 NPS 1/2 lap joint '1.00' lb -> 0.454 kg (metric 0.45)
        self.assertEqual(_row(d, "1/2", 150, "LJ")["massKg"], 0.454)
        # p.99, B16.47 Series A Class 150 NPS 30 blind '982.00' lb -> 982 x 0.45359237 = 445.4277 -> 445.428
        self.assertEqual(_row(d, "30", 150, "BL")["massKg"], 445.428)
        # p.100, Series B Class 300 NPS 48 blind '4183.00' lb -> 4183 x 0.45359237 = 1897.3769 -> 1897.377
        self.assertEqual(_row(d, "48", 300, "BL-B")["massKg"], 1897.377)
        # p.101, Class 600 NPS 1/2 threaded & slip-on '2.00' lb -> 0.907 kg; both SO and TH rows
        self.assertEqual(_row(d, "1/2", 600, "SO")["massKg"], 0.907)
        self.assertEqual(_row(d, "1/2", 600, "TH")["massKg"], 0.907)
        # p.104, Class 2500 NPS 12 weld neck '1608.00' lb -> 1608 x 0.45359237 = 729.3765 -> 729.377
        self.assertEqual(_row(d, "12", 2500, "WN")["massKg"], 729.377)
        # p.104, Class 2500 NPS 12 blind '1464.00' lb -> 1464 x 0.45359237 = 664.0592 -> 664.059
        self.assertEqual(_row(d, "12", 2500, "BL")["massKg"], 664.059)

    def test_not_in_catalogue(self):
        d = self.d
        # Weldbend prints no socket-weld, long weld neck or Class 400 weights, no B16.5 NPS 3-1/2
        # above Class 600, and no B16.47 Series B above NPS 36 in Class 600 and 900.
        self.assertFalse([r for r in d["rows"] if r[2] in ("SW", "LWN") or r[1] == 400])
        # B16.5 has no Class 2500 slip-on; p.104's 'threaded & slip-on' cell is a threaded weight.
        self.assertFalse([r for r in d["rows"] if r[1] == 2500 and r[2] == "SO"])
        self.assertIsNotNone(_row(d, "12", 2500, "TH"))
        self.assertIsNone(_row(d, "3-1/2", 900, "WN"))
        self.assertIsNone(_row(d, "42", 600, "WN-B"))
        self.assertIsNone(_row(d, "26", 150, "WN"))

    def test_regenerates_identically(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(OBS), str(t / "d.json"),
                            str(t / "v.json"), str(t / "r.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "v.json").read_text(), VERIFICATION.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())

    def test_crosscheck_regenerates_identically(self):
        with tempfile.TemporaryDirectory() as t:
            out = pathlib.Path(t) / "c.md"
            subprocess.run([sys.executable, "-I", str(HERE / "crosscheck.py"), str(TEXASFLANGE), str(DATASET),
                            str(out)], check=True, capture_output=True)
            self.assertEqual(out.read_text(), (HERE / "CROSSCHECK.md").read_text())


if __name__ == "__main__":
    unittest.main()
