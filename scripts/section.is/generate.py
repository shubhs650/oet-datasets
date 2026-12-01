#!/usr/bin/env python3
"""Build the section.is dataset from the committed observations table.

Usage:
  python -I scripts/section.is/generate.py scripts/section.is/input/observations.csv \
      datasets/section.is.json verification/section.is.json scripts/section.is/REVIEW.md

Rule (scripts/lib/sections.py consensus): a designation is kept only when both readings of IS 808:1989 (the
scan's text layer and the RapidOCR re-read) print agreeing masses. SP 6(1):1964 is compared, not counted.
Everything else is listed in REVIEW.md. Nothing is typed by hand.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import sectiongen  # noqa: E402

CONFIG = {
    "name": "section.is",
    "version": "1.0.0",
    "verifier": "script:section-is-crosscheck",
    "source": "Indian Standard hot-rolled sections: mass per metre extracted by scripts/section.is from IS 808:1989 "
              "(third revision); a row is kept only where at least two of three readings of the scan (its own "
              "OCR text layer and two PaddleOCR re-reads) print the same mass and it matches the printed area",
    "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/section.is/SOURCE.md",
    "license": "Factual data from Indian Standards made public by Public.Resource.Org; attribution in "
               "scripts/section.is/SOURCE.md",
    "unitsIn": "kg/m",
    "note": "Nominal mass per metre (steel 7850 kg/m3) as printed in IS 808:1989. Labels: 'ISMB 200', 'ISJB 150', "
            "'ISLB 100', 'ISWB 150', 'ISHB 150', 'ISSC 200', 'ISMC 100', 'ISJC 100', 'ISLC 75', 'ISMCP 200', "
            "'ISA 50X50X6' (legs x thickness, mm); series 'ISA equal' / 'ISA unequal'. A heavier rolling of a size "
            "(IS 808 marks it * and asks for the mass when ordering) is labelled by its mass: 'ISHB 150 @ 30.6'. "
            "Sizes missing here were not read identically by both readings; see REVIEW.md.",
    "seriesOrder": ["ISJB", "ISLB", "ISMB", "ISWB", "ISHB", "ISSC", "ISJC", "ISLC", "ISMC", "ISMCP",
                    "ISA equal", "ISA unequal"],
}


EDITION_NOTE = """**Edition: IS 808:1989** (maintainer's choice, 2026-12-01). The scan has no second public 1989 table,
so the other sources are further readings of the same scan: `is808` is the PDF's own OCR text layer,
`is808ocr` and `is808ocr6` are re-reads with PaddleOCR PP-OCRv3 and PP-OCRv6 models (`ocr.py`, committed as
`input/is808-ocr*.txt`). A row is kept only where at least two readings print the same mass, agreeing
readings outnumber dissenting ones, and the mass matches the printed area (for angles also the legs and
thickness). SP 6(1):1964 (`sp6`) is the previous edition: it is compared below and never decides a value.
Sizes listed as "single source" were read cleanly by one reading only; a human with the scan can add them."""


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    sectiongen.run(argv[1], HERE / "sources.json", CONFIG, argv[2], argv[3], argv[4], EDITION_NOTE)


if __name__ == "__main__":
    main(sys.argv)
