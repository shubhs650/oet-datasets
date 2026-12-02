"""Tests for preset.dimple (dimple / inflated jacket sheet thickness by gauge).

Run all dataset tests:  python -I scripts/run_tests.py
Set DIMPLE_SOURCES=<dir with the pinned snapshots> to also re-run extract.py against them.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402

OBS = HERE / "input" / "observations.csv"


class Parsing(unittest.TestCase):
    def test_mueller_row(self):
        m = extract.M_ROW.match('304, 316 14 on 3/16" (1.91 on 4.76) 400 250')
        self.assertEqual(m.groups(), ("304, 316", "14", '3/16"', "1.91", "4.76"))
        m = extract.M_ROW.match("304, 316 14 on 10 ( 1.91 on 3.43) 400 142")
        self.assertEqual(m.groups(), ("304, 316", "14", "10", "1.91", "3.43"))

    def test_mueller_sections(self):
        page = ("MATERIALS, METAL THICKNESSES, AND DESIGN PRESSURES\n" + "\n".join(
            ["DOUBLE EMBOSSED (See Note 2)"] + ["304, 316 16 on 16 (1.51 on 1.51) 450 190"] * 8
            + ["SINGLE EMBOSSED (See Note 2)", "304, 316 20 on 14 (.902 on 1.91) 170 (See Note 1)"] * 4
            + ["DIMPLED TYPE", "A-620 Carbon Steel 12 on 3/16\" (2.67 on 4.76) 300 180"] * 4))
        chart = ("WEIGHT CHART\nInches 23 29 35 47 59 71 83 95 107 119 131 143 Pipe\n"
                 + "\n".join(f"{w} " + " ".join(str(w + i) for i in range(12)) for w in (12, 24, 36, 48))
                 + "\nNote: Approximate weights (in pounds) based on No. 14 gauge; for No. 16")
        obs = extract.mueller_brochure([page, chart], "f.pdf")
        offers = {(o["process"], o["gauge"]) for o in obs if o["item"] == "offer"}
        self.assertEqual(offers, {("inflated", "20"), ("dimple", "12")})
        self.assertEqual(sum(o["item"] == "panel" for o in obs), 48)

    def test_dci(self):
        text = ("Plug Welded Dimple Jackets o Available in 16 gauge (standard) or 14 gauge thicknesses o x "
                "Laser Welded Dimple Jackets (Inflated) o Available in 18 gauge or 20 gauge (standard) thicknesses "
                "o Available in 10 gauge to 7 gauge thicknesses")
        obs = extract.dci([text], "f.pdf")
        self.assertEqual({(o["process"], o["gauge"], o["value"]) for o in obs},
                         {("dimple", "16", "yes"), ("dimple", "14", "no"), ("inflated", "18", "no"),
                          ("inflated", "20", "yes")})


class Arithmetic(unittest.TestCase):
    def test_slope(self):
        # y = 3 + 2x through (1, 5), (2, 7), (4, 11) -> 2
        self.assertAlmostEqual(generate.slope([(1, 5), (2, 7), (4, 11)]), 2.0)

    def test_readings_inch_to_mm_and_median(self):
        # 0.0781 in x 25.4 = 1.98374 mm; 0.0747 in x 25.4 = 1.89738 mm; readings 1.89738, 1.91, 1.98374
        # -> median 1.91
        obs = [{"item": "thickness", "source": "deltat", "process": "panel", "gauge": "14", "value": "0.0781",
                "unit": "in", "srcText": "a"},
               {"item": "thickness", "source": "mueller", "process": "dimple", "gauge": "14", "value": "1.91",
                "unit": "mm", "srcText": "b"},
               {"item": "thickness", "source": "mueller", "process": "panel", "gauge": "14", "value": "1.91",
                "unit": "mm", "srcText": "c"},
               {"item": "thickness", "source": "wikipedia", "process": "carbon steel", "gauge": "14",
                "value": "0.0747", "unit": "in", "srcText": "d"}]
        r = generate.readings(obs)["14"]
        self.assertEqual(len(r), 3)
        self.assertAlmostEqual(sorted(x["mm"] for x in r)[0], 1.89738, places=5)
        self.assertAlmostEqual(sorted(x["mm"] for x in r)[2], 1.98374, places=5)

    def test_mueller_disagreement_fails(self):
        obs = [{"item": "thickness", "source": "mueller", "process": p, "gauge": "14", "value": v, "unit": "mm",
                "srcText": ""} for p, v in (("dimple", "1.91"), ("panel", "1.90"))]
        with self.assertRaises(ValueError):
            generate.readings(obs)

    def test_panel_check(self):
        # width 24 in, 1.2 lb per inch of length: 1.2 x 0.45359237 = 0.5443108 kg per 0.0254 m of length over
        # 24 x 0.0254 m of width -> 0.5443108 / (0.0254 x 0.6096) = 35.1535 kg/m²;
        # flat 2 x 1.91 mm x 8000 = 30.56 kg/m² -> ratio 35.1535 / 30.56 = 1.15031
        obs = [{"item": "panel", "quantity": f"W24xL{l}", "value": str(10 + 1.2 * l)} for l in (23, 47, 95)]
        p = generate.panel_check(obs, 1.91, 8000)[0]
        self.assertAlmostEqual(p["kgPerM2"], 35.1535, places=3)
        self.assertAlmostEqual(p["ratio"], 1.15031, places=4)


class Committed(unittest.TestCase):
    def test_outputs_up_to_date(self):
        d, review = generate.build(OBS)
        self.assertEqual((ROOT / "datasets" / "preset.dimple.json").read_text(encoding="utf-8"), generate.dump(d))
        self.assertEqual((HERE / "REVIEW.md").read_text(encoding="utf-8"), review)

    def test_rows(self):
        d = json.loads((ROOT / "datasets" / "preset.dimple.json").read_text(encoding="utf-8"))
        c = d["columns"]
        keys = [r[0] for r in d["rows"]]
        self.assertIn("DIMPLE JACKET 14 GA", keys)
        for r in d["rows"]:
            self.assertLessEqual(r[c.index("tMmLo")], r[c.index("tMm")])
            self.assertLessEqual(r[c.index("tMm")], r[c.index("tMmHi")])
            self.assertGreaterEqual(len(r[c.index("offeredBy")].split("+")), 2)
            self.assertTrue(r[c.index("srcValue")])
        row14 = d["rows"][keys.index("DIMPLE JACKET 14 GA")]
        self.assertEqual(row14[c.index("offeredBy")], "dci+holloway+mueller")


@unittest.skipUnless(os.environ.get("DIMPLE_SOURCES"), "set DIMPLE_SOURCES to re-extract from the snapshots")
class ReExtract(unittest.TestCase):
    def test_observations_match(self):
        cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
        obs = extract.extract(pathlib.Path(os.environ["DIMPLE_SOURCES"]), cfg)
        with tempfile.TemporaryDirectory() as t:
            out = pathlib.Path(t) / "o.csv"
            extract.write(obs, out)
            self.assertEqual(out.read_text(encoding="utf-8"), OBS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
