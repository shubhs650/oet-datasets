#!/usr/bin/env python3
"""Build datasets/section.eu.json from the committed observations table.

Usage:
  python -I scripts/section.eu/generate.py scripts/section.eu/input/observations.csv \
      datasets/section.eu.json verification/section.eu.json scripts/section.eu/REVIEW.md

Rule (scripts/lib/sections.py consensus): a designation is kept only when at least two independent
sources print agreeing masses (printed intervals overlap) and agreeing sources outnumber dissenting
ones. The highest-precedence agreeing source's printed kg/m is kept. Everything else is listed in
REVIEW.md. Nothing is typed by hand.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import sectiongen  # noqa: E402

CONFIG = {
    "name": "section.eu",
    "version": "1.0.0",
    "verifier": "script:section-eu-crosscheck",
    "source": "European hot-rolled sections (EN 10365:2017 I/H/U, EN 10056-1:2017 angles): mass per metre "
              "extracted by scripts/section.eu from manufacturer catalogues and public tables; a row is kept "
              "only where at least two sources agree",
    "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/section.eu/SOURCE.md",
    "license": "Factual data; per-source attribution in scripts/section.eu/SOURCE.md",
    "unitsIn": "kg/m",
    "note": "Nominal mass per metre (steel 7850 kg/m3) as printed by the kept source. Labels: 'IPE 200', "
            "'IPE A 200', 'HEA 200', 'HEB 200', 'HEM 200', 'HEAA 200', 'HE 1000X584', 'UPN 200', "
            "'L 100X100X10' (legs x thickness, mm). Series 'L equal' / 'L unequal'.",
    "seriesOrder": ["IPE", "IPE AA", "IPE A", "IPE O", "IPE V", "HEAA", "HEA", "HEB", "HEM", "HE", "UPN",
                    "L equal", "L unequal"],
}


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    sectiongen.run(argv[1], HERE / "sources.json", CONFIG, argv[2], argv[3], argv[4])


if __name__ == "__main__":
    main(sys.argv)
