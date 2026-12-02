"""Tests for the stress.sec2d-small extractor and generator.

Run all dataset tests:  python -I scripts/run_tests.py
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
import extract  # noqa: E402
import generate  # noqa: E402

DATASET = ROOT / "datasets" / "stress.sec2d-small.json"
OBS = HERE / "input" / "observations.csv"

MP_PAGE = ("<p>Maximum Allowable Stress at Elevated Temperatures</p><table><tr><td>*Temp.</td><td>-20~100</td>"
           "<td>150</td></tr><tr><td>*MAS</td><td>20.0</td><td>19.4</td></tr><tr><td>*Temp.</td><td>650</td></tr>"
           "<tr><td>*MAS</td><td>18.8</td></tr></table><p>*Temp.: metal temperature, °F, not exceeding</p>"
           "<p>*UNS number of ASTM A516 Gr.70: K02700; P-No.: 1</p>"
           "<table><tr><td>*Temp.</td><td>-20~100</td></tr><tr><td>*MAS</td><td>99.9</td></tr></table>")
OKU_PAGE = ("Mechanical properties, elevated temperatures Table 9\nMax. design stress for pressure equipment\n"
            "EN ASME VIII-1 (II D)\n4307 1.4307 200 147 118 89 167 137 120 – S30403 115 115 110 91\n"
            "2205 1.4462 460 360 315 267 240 210 – S31803 177 177 165 –\n")
OKU_GRADES = "4307 1.4307 304L S30403 – 0.02 18.1 8.1 P H C B R S T\n"


class Parsers(unittest.TestCase):
    def test_metalspiping_reads_only_the_first_table(self):
        rows = extract.parse_metalspiping(MP_PAGE, "SA-516 Gr.70", "plate")
        self.assertEqual([(r["temp"], r["stress"]) for r in rows], [("-20~100", "20.0"), ("150", "19.4"),
                                                                     ("650", "18.8")])
        self.assertEqual(rows[0]["uns"], "K02700")

    def test_outokumpu_last_four_cells_and_dash(self):
        rows = extract.parse_outokumpu_text([OKU_GRADES, OKU_PAGE], ["S30403", "S31803"], "SA-240", "plate")
        got = [(r["spec"], r["temp"], r["stress"]) for r in rows]
        self.assertIn(("SA-240 304L", "400", "91"), got)
        self.assertEqual([g for g in got if g[0] == "SA-240 S31803"],          # duplex: no type, '–' skipped
                         [("SA-240 S31803", "RT", "177"), ("SA-240 S31803", "100", "177"),
                          ("SA-240 S31803", "200", "165")])

    def test_missing_grade_fails(self):
        with self.assertRaises(SystemExit):
            extract.parse_outokumpu_text([OKU_PAGE], ["S32750"], "SA-240", "plate")


class Conversion(unittest.TestCase):
    def test_ksi_and_fahrenheit(self):
        # 20.0 ksi x 6.894757 = 137.895 -> 137.9 MPa; '-20~100' °F upper bound 100 -> (100-32)x5/9 = 37.78 -> 37.8 °C
        r = generate.row({"source": "metalspiping", "spec": "SA-516 Gr.70", "form": "plate", "uns": "K02700",
                          "temp": "-20~100", "tempUnit": "F", "stress": "20.0", "stressUnit": "ksi", "where": "t"})
        self.assertEqual(r[:7], ["SA-516 Gr.70", "K02700", "plate", "-20~100 F", 37.8, 100, 137.9])
        self.assertEqual(r[8:], ["", ""])                       # single source: never pre-verified

    def test_mpa_celsius_and_rt(self):
        r = generate.row({"source": "outokumpu", "spec": "SA-240 304L", "form": "plate", "uns": "S30403",
                          "temp": "RT", "tempUnit": "C", "stress": "115", "stressUnit": "MPa", "where": "p"})
        self.assertEqual(r[3:7], ["RT", None, None, 115])


class GoldenRows(unittest.TestCase):
    """metalspiping SA-516 Gr.70: 20.0 ksi to 500 °F, 18.8 ksi at 650 °F (x 6.894757 = 129.6 MPa);
    Outokumpu Table 9 S30403: 115 115 110 91 MPa at RT/100/200/400 °C."""

    @classmethod
    def setUpClass(cls):
        d = json.loads(DATASET.read_text())
        cls.d = d
        cls.rows = {(r[0], r[3]): dict(zip(d["columns"], r)) for r in d["rows"]}

    def test_values(self):
        self.assertEqual(self.rows[("SA-516 Gr.70", "650 F")]["stressMPa"], 129.6)
        self.assertEqual(self.rows[("SA-516 Gr.70", "500 F")]["stressMPa"], 137.9)
        self.assertEqual([self.rows[("SA-240 304L", t)]["stressMPa"] for t in ("RT", "100 C", "200 C", "400 C")],
                         [115, 115, 110, 91])

    def test_shape(self):
        self.assertEqual(self.d["version"], "1.1.0")
        self.assertEqual(len(self.d["rows"]), 132)              # 105 (1.0.0) + 27 cross-checked (1.1.0)
        self.assertEqual(len(self.rows), 132)                   # spec + temp is unique
        for r in self.rows.values():
            self.assertTrue(r["srcValue"])
            self.assertGreater(r["stressMPa"], 0)

    def test_stress_does_not_rise_with_temperature(self):
        by = {}
        for (spec, _), r in self.rows.items():
            t = -1e9 if r["temp"] == "RT" else r["tempC"]
            by.setdefault(spec, []).append((t, r["stressMPa"]))
        for spec, lst in by.items():
            s = [v for _, v in sorted(lst)]
            self.assertEqual(s, sorted(s, reverse=True), spec)


class MaintainerCheck(unittest.TestCase):
    """input/verified.csv lists the source tables the maintainer checked; each such row carries verifiedBy."""

    def test_checked_tables_mark_every_row(self):
        obs = [{"source": "outokumpu", "spec": "SA-240 304", "form": "plate", "uns": "S30400", "temp": "RT",
                "tempUnit": "C", "stress": "138", "stressUnit": "MPa", "where": "page 9"},
               {"source": "metalspiping", "spec": "SA-516 Gr.70", "form": "plate", "uns": "K02700", "temp": "650",
                "tempUnit": "F", "stress": "18.8", "stressUnit": "ksi", "where": "table 1 cell 6"}]
        checks = [{"source": "outokumpu", "spec": "SA-240 304", "verifiedBy": "human:x", "verifiedOn": "2026-12-01"}]
        rows, *_ = generate.build(obs, checks)
        self.assertEqual(rows[0][-2:], ["human:x", "2026-12-01"])
        # an unchecked table with no cross-check source is left out (1.1.0 rule)
        self.assertEqual(len(rows), 1)

    def test_check_for_unknown_table_is_refused(self):
        obs = [{"source": "outokumpu", "spec": "SA-240 304", "form": "plate", "uns": "S30400", "temp": "RT",
                "tempUnit": "C", "stress": "138", "stressUnit": "MPa", "where": "page 9"}]
        with self.assertRaises(ValueError):
            generate.build(obs, [{"source": "outokumpu", "spec": "SA-240 316", "verifiedBy": "human:x",
                                  "verifiedOn": "2026-12-01"}])

    def test_committed_dataset_fully_checked(self):
        d = json.loads(DATASET.read_text())
        i = d["columns"].index("verifiedBy")
        self.assertTrue(all(r[i] for r in d["rows"]))


RA_PAGE = ("Design Stresses for ASME\nTemp, °F AL-6XN 20 304/304L 316/316L 317/317L LDX 2101 2205 ZERON 100 400 825\n"
           "Boiler and Pressure\n" + "Vessel Code 2007\nSection VIII, Division 1, Tables 1A and 1B, for Plate\n"
           + "\n".join(f"{t} 27.1 22.9 20.0 20.0 20.0 26.9 25.7 31.1 18.7 23.3" for t in range(100, 1100, 50))
           + "\n1100 – – 9.8 12.4 – – – – – –\nNotes G5\n"
           "Temp, 410S 410 625 304H 321 309H 310H RA 253 MA RA330 600 800AT\n°F\n"
           + "\n".join(f"{t} 17.1 18.6 26.7 20.0 20.0 20.0 20.0 24.9 20.0 22.9 16.7" for t in range(100, 1100, 50))
           + "\nNotes T4\n")
OKU_HT = ("Mechanical properties, elevated temperatures Table 8\nAUSTENITIC HIGH TEMPERATURE GRADES\n"
          "Steel name EN R /10 000h, MPa EN R /100 000h, MPa ASME max. design stress , MPa\n"
          "4948 1.49481 89 28 S304091 64 27 11\n153 MA™ 1.4818 126 42 15 5 88 35 14 5 S30415\n"
          "253 MA® 1.4835 126 45 19 10 88 35 15 8 S308151 59 22 10 5\n1Creep resisting grades for pressure purposes\n")


class CrossCheck(unittest.TestCase):
    def test_rolledalloys_reads_both_tables_and_skips_dashes(self):
        obs = extract.parse_rolledalloys([RA_PAGE])
        by = {(o["spec"], o["temp"]): o["stress"] for o in obs}
        self.assertEqual(by[("LDX 2101", "100")], "26.9")
        self.assertEqual(by[("304/304L", "1100")], "9.8")
        self.assertNotIn(("LDX 2101", "1100"), by)
        self.assertEqual(by[("RA 253 MA", "1050")], "24.9")

    def test_outokumpu_high_temperature_rows_by_uns(self):
        rows = extract.parse_outokumpu_high_temp([OKU_HT], ["S30409", "S30815"], "SA-240", "plate")
        self.assertEqual([(r["spec"], r["temp"], r["stress"]) for r in rows],
                         [("SA-240 S30409", "600", "64"), ("SA-240 S30409", "700", "27"),
                          ("SA-240 S30409", "800", "11"), ("SA-240 S30815", "600", "59"),
                          ("SA-240 S30815", "700", "22"), ("SA-240 S30815", "800", "10"),
                          ("SA-240 S30815", "900", "5")])

    def test_type_footnote_digit_is_dropped(self):
        grades = "4438 1.4438 317L6 S31703 SUS 317L 0.02\n"
        page = ("Table 9\nMax. design stress for pressure equipment\nASME VIII-1 (II D)\n"
                "4438 1.4438 220 172 147 115 173 143 130 – S31703 138 138 131 109\n")
        rows = extract.parse_outokumpu_text([grades, page], ["S31703"], "SA-240", "plate")
        self.assertEqual({r["spec"] for r in rows}, {"SA-240 317L"})

    def test_interp(self):
        # (200, 20.0) .. (300, 19.6): at 212 °F = 20.0 - 0.4 x 12/100 = 19.952
        self.assertAlmostEqual(generate.interp([(100, 20.0), (200, 20.0), (300, 19.6)], 212), 19.952)
        self.assertEqual(generate.interp([(100, 20.0), (200, 20.0)], 100), 20.0)
        self.assertIsNone(generate.interp([(100, 20.0), (200, 20.0)], 250))

    def test_check_row_tolerance(self):
        # 317/317L at 392 °F: 19.6 + (18.9 - 19.6) x 92/100 = 18.956 ksi x 6.894757 = 130.70 MPa vs 131: +0.2 % -> ok
        series = {"S31703": ("ra", "317/317L", [(300, 19.6 * generate.MPA_PER_KSI), (400, 18.9 * generate.MPA_PER_KSI)])}
        o = {"uns": "S31703", "temp": "200", "tempUnit": "C"}
        self.assertTrue(generate.check_row(o, [None] * 6 + [131], series)["ok"])
        # 140 MPa is 7 % off -> not ok; 2 % x 140 + 0.5 = 3.3 MPa allowed, 9.3 MPa apart
        self.assertFalse(generate.check_row(o, [None] * 6 + [140], series)["ok"])
        # RT compares at 100 °F, which this series does not reach
        self.assertIsNone(generate.check_row({**o, "temp": "RT"}, [None] * 6 + [131], series)["other"])

    def test_new_rows_are_script_cross_checked(self):
        d = json.loads(DATASET.read_text())
        c = d["columns"]
        new = [r for r in d["rows"] if r[c.index("verifiedBy")] == "script:stress-crosscheck"]
        self.assertEqual(len(new), 27)
        self.assertTrue(all("cross-check rolledalloys" in r[c.index("srcValue")] for r in new))
        self.assertNotIn(("SA-240 S30815", "900 C"), {(r[0], r[3]) for r in d["rows"]})


class Reproducible(unittest.TestCase):
    def test_generate_reproduces_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(OBS), str(t / "d.json"),
                            str(t / "r.md"), str(t / "s.md")], check=True, capture_output=True)
            self.assertEqual((t / "d.json").read_text(), DATASET.read_text())
            self.assertEqual((t / "r.md").read_text(), (HERE / "REVIEW.md").read_text())
            self.assertEqual((t / "s.md").read_text(), (HERE / "SAMPLE.md").read_text())


if __name__ == "__main__":
    unittest.main()
