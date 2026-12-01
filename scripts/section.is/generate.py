#!/usr/bin/env python3
"""Build the section.is dataset from the committed observations table.

The dataset is not committed yet (see EDITION_NOTE / REVIEW.md); write it to a scratch path until the
maintainer settles the edition.

Usage:
  python -I scripts/section.is/generate.py scripts/section.is/input/observations.csv \
      datasets/section.is.json verification/section.is.json scripts/section.is/REVIEW.md

Rule (scripts/lib/sections.py consensus): a designation is kept only when IS 808:1989 and SP 6(1):1964
print agreeing masses (printed intervals overlap). The IS 808:1989 text is kept. Everything else is listed in
REVIEW.md. Nothing is typed by hand.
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
              "and the SP 6(1):1964 handbook; a row is kept only where both documents print the same mass "
              "(sections whose mass changed between the two editions are left out, see REVIEW.md)",
    "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/section.is/SOURCE.md",
    "license": "Factual data from Indian Standards made public by Public.Resource.Org; attribution in "
               "scripts/section.is/SOURCE.md",
    "unitsIn": "kg/m",
    "note": "Nominal mass per metre (steel 7850 kg/m3) as printed in IS 808:1989, kept only where SP 6(1):1964 "
            "prints the same value. Labels: 'ISMB 200', 'ISJB 150', 'ISLB 100', 'ISWB 150', 'ISHB 150', "
            "'ISSC 200', 'ISMC 100', 'ISJC 100', 'ISLC 75', 'ISMCP 200', 'ISA 50X50X6' (legs x thickness, mm). "
            "Series 'ISA equal' / 'ISA unequal'.",
    "seriesOrder": ["ISJB", "ISLB", "ISMB", "ISWB", "ISHB", "ISSC", "ISJC", "ISLC", "ISMC", "ISMCP",
                    "ISA equal", "ISA unequal"],
}


EDITION_NOTE = """**Not published yet (needs-human).** `datasets/section.is.json` is not committed: only the rows below
marked kept are confirmed, and they exclude every ISMB and ISMC size. Two reasons, both for the maintainer:

1. *Edition.* IS 808:1989 changed many masses against the 1964 tables that SP 6(1) and most Indian
   vendor lists still print (for example the ISMB, ISMC and ISHB rows under "sources disagree" or split
   across "single source" pairs below). Which edition Tonnage should carry is a product decision.
2. *Text layer quality.* Both documents are scans; their OCR text layers misread digits (5 as 3,
   I for 1), so many lines fail the mass = 0.785 x area check and drop out as "single source". A
   cleaner reading needs either a second public source for the chosen edition or an OCR step, which
   `.claude/rules/scripts.md` does not allow today (standard library + pdfplumber/pypdf/jsonschema)."""


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__)
    sectiongen.run(argv[1], HERE / "sources.json", CONFIG, argv[2], argv[3], argv[4], EDITION_NOTE)


if __name__ == "__main__":
    main(sys.argv)
