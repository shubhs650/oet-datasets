# section.is — provenance

`datasets/section.is.json` 1.0.0 carries Indian Standard section masses (ISJB, ISLB, ISMB, ISWB, ISHB, ISSC,
ISJC, ISLC, ISMC, ISMCP, ISA equal / unequal) as printed in **IS 808:1989** (third revision), the edition
the maintainer chose on 2026-12-01. The only public copy is a scan published by Public.Resource.Org, and no
second public 1989 table exists, so the second (and third) source is another *reading* of the same scan:

| reading | how | committed input |
| --- | --- | --- |
| `is808` | the scan's own OCR text layer, read by `extract.py` with pdfplumber | (PDF, sha256 below) |
| `is808ocr` | PaddleOCR PP-OCRv3 models (rapidocr_onnxruntime 1.2.3), `ocr.py ppocr-v3` | `input/is808-ocr.txt` |
| `is808ocr6` | PaddleOCR PP-OCRv6 small models (rapidocr 3.10.0), `ocr.py ppocr-v6` | `input/is808-ocr6.txt` |

SP 6(1):1964 (`sp6`, the ISI handbook with the previous edition's tables) is read too, but only for
comparison: it never counts towards a kept value. REVIEW.md lists where it differs (IS 808:1989 changed
many ISMB and ISMC masses).

## Pipeline

```
# once, outside the allowed-tools rule (see below); outputs are committed and pinned in sources.json
python scripts/section.is/ocr.py ppocr-v3 <sources-dir>/is.808.1989.pdf scripts/section.is/input/is808-ocr.txt
python scripts/section.is/ocr.py ppocr-v6 <sources-dir>/is.808.1989.pdf scripts/section.is/input/is808-ocr6.txt
# standard library + pdfplumber
python -I scripts/section.is/extract.py <sources-dir> scripts/section.is/input/observations.csv
python -I scripts/section.is/generate.py scripts/section.is/input/observations.csv \
    datasets/section.is.json verification/section.is.json scripts/section.is/REVIEW.md
python -I scripts/run_tests.py
```

`ocr.py` is the one script outside `.claude/rules/scripts.md` (standard library + pdfplumber/pypdf/jsonschema):
it needs an OCR engine (onnxruntime, pypdfium2, numpy and the two rapidocr packages). It is treated like a
download: run once, its output committed with its sha256 in `sources.json`, and `extract.py` refuses an
input whose sha256 differs. It keeps only the first 12 tokens of each table line (designation, mass, area,
leading dimensions), not the sectional properties.

## Extraction notes (extract.py)

- One parser serves every reading. Number repairs by rule: I/l/| -> 1, O -> 0, S -> 5, apostrophes and
  similar marks between digits -> decimal point. A decimal point the OCR dropped ('242') is restored only
  when exactly one placement passes the checks below.
- A mass is taken only next to a printed area that confirms it (mass = 0.785 x area within 1.5 % plus
  rounding), it must be a plausible mass for the size (0.025 to 0.5 kg/m per mm of depth or longest leg),
  and a bare 1-2 digit integer is never a mass (IS 808 prints 2-3 significant figures). A misread mass or
  area drops the line instead of producing a wrong value.
- Beams and channels: the designation size must be a multiple of 5 mm, and a printed depth that
  contradicts it (more than 3 %) drops the line. A row marked `*` is a heavier rolling of the size (IS 808:
  "mass should be mentioned while ordering"), and so is a size printed again: both are labelled by their
  mass, `ISHB 150 @ 30.6`, `ISWB 600 @ 145`. Provisional `(P)` sections are skipped.
- Angles: legs from the A x B column (else the designation), multiples of 5 mm; thickness from the
  designation and the t column, and every reading of it that fits the area geometry, t (A + B - t) within
  6 %, must agree. Legs carry to the following rows of the same designation only.

## Consensus rules (scripts/lib/sections.py)

- Every printed mass is an interval: the value plus or minus half its last printed digit (79,5 kg/m is
  79.45 to 79.55; 31 lb/ft is 30.5 to 31.5 lb/ft). lb/ft converts exactly (x 0.45359237 / 0.3048).
  Two sources agree when their intervals overlap, so 5,6 (one decimal) agrees with 5.59 but 5.59 and
  5.60 do not.
- A designation is kept when at least two sources (here: readings of IS 808:1989) agree and agreeing
  sources outnumber dissenting ones. A source that prints two different masses for one designation is
  ignored for it. Sources marked `compareOnly` (here `sp6`) are not counted.
- The kept text is that of the highest-precedence agreeing source; `srcValue` keeps it with its unit and
  names every agreeing source. `verification/<name>.json` holds another agreeing source's text per row.
- Kept rows carry `verifiedBy: "script:<name>-crosscheck"` and `verifiedOn` = retrieval date; the PR
  lists a 5 % random sample for the maintainer to tick against the sources.
- REVIEW.md lists every designation left out (single source, disagreement), kept rows with a dissent,
  and printed masses that differ from 0.785 x printed area by more than rounding + 1 % (information).

## Sources (retrieved 2026-12-01)

| id | precedence | source | file / input | sha256 |
| --- | --- | --- | --- | --- |
| is808 | 1 | IS 808:1989 'Dimensions for hot rolled steel beam, column, channel and angle sections' (third revision), Bureau of Indian Standards; scan, its own OCR text layer | `is.808.1989.pdf` from https://law.resource.org/pub/in/bis/S03/is.808.1989.pdf | `8fb21c5ad57d119e3854edda9f659c9237f9b9538cd6cbb93054794709bf7405` |
| is808ocr | 2 | the same scan re-read with PP-OCRv3 (`ocr.py ppocr-v3`) | `input/is808-ocr.txt` | see `sources.json` |
| is808ocr6 | 3 | the same scan re-read with PP-OCRv6 small (`ocr.py ppocr-v6`) | `input/is808-ocr6.txt` | see `sources.json` |
| sp6 | 4, comparison only | SP 6(1):1964 'ISI Handbook for Structural Engineers: Structural Steel Sections', Indian Standards Institution, Tables I-IV; scan with OCR text layer | `is.sp.6.1.1964.pdf` from https://law.resource.org/pub/in/bis/S03/is.sp.6.1.1964.pdf | `a11e3814fb2bdfab4114401fa82765b822db44288dd604765fcf36003962dd83` |

Both PDFs are Indian Standards made public by Public.Resource.Org ("Disclosure to Promote the Right To
Information"); they are not redistributed here. Only factual masses are extracted, with this attribution.
