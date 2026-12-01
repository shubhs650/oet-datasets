#!/usr/bin/env python3
"""Build datasets/section.us.json from the committed observations table.

Usage:
  python -I scripts/section.us/generate.py scripts/section.us/input/observations.csv \
      datasets/section.us.json verification/section.us.json scripts/section.us/REVIEW.md

Rule (scripts/lib/sections.py consensus): a designation is kept only when at least two independent
sources print agreeing weights (printed intervals overlap) and agreeing sources outnumber dissenting
ones. The highest-precedence agreeing source's printed weight is kept (lb/ft converted exactly). Everything else is listed in
REVIEW.md. Nothing is typed by hand.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import sectiongen  # noqa: E402

CONFIG = {
    "name": "section.us",
    "version": "1.0.0",
    "verifier": "script:section-us-crosscheck",
    "source": "American hot-rolled shapes (ASTM A6/A6M; AISC Shapes Database labels): nominal weight extracted by "
              "scripts/section.us from the AISC Shapes Database v15.0, a manufacturer catalogue and a public "
              "table; a row is kept only where at least two sources agree",
    "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/section.us/SOURCE.md",
    "license": "Factual data; per-source attribution in scripts/section.us/SOURCE.md",
    "unitsIn": "lb/ft",
    "note": "Nominal weight per foot of the kept source converted exactly to kg/m (x 0.45359237 / 0.3048) and "
            "rounded to 0.001 kg/m; srcValue keeps the printed text. AISC labels without spaces: 'W8X31', "
            "'S24X121', 'HP14X73', 'C15X50', 'MC18X58', 'L4X4X1/2', 'L3-1/2X3X1/4' (legs x thickness, inches). "
            "Series 'L equal' / 'L unequal'.",
    "seriesOrder": ["W", "S", "HP", "C", "MC", "L equal", "L unequal"],
}


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    sectiongen.run(argv[1], HERE / "sources.json", CONFIG, argv[2], argv[3], argv[4])


if __name__ == "__main__":
    main(sys.argv)
