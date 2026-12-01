# section.is — provenance (not published yet)

`scripts/section.is` extracts Indian Standard section masses (ISJB, ISLB, ISMB, ISWB, ISHB, ISSC, ISJC,
ISLC, ISMC, ISMCP, ISA equal / unequal) from two scans published by Public.Resource.Org: IS 808:1989 (the
standard) and SP 6(1):1964 (ISI handbook, tables of the earlier edition). `datasets/section.is.json` is
**not committed yet**: see the note at the top of REVIEW.md (edition choice and OCR text-layer quality,
both for the maintainer).

## Pipeline

```
python -I scripts/section.is/extract.py <sources-dir> scripts/section.is/input/observations.csv
python -I scripts/section.is/generate.py scripts/section.is/input/observations.csv \
    <dataset.json> <verification.json> scripts/section.is/REVIEW.md
python -I scripts/run_tests.py
```

## Extraction notes (extract.py)

- The PDFs' own OCR text layer is read with pdfplumber. Number repairs by rule: I/l/| -> 1, O -> 0,
  S -> 5, apostrophes and similar marks between digits -> decimal point.
- A mass is taken only next to a printed area that confirms it (mass = 0.785 x area within 1.5 % plus
  rounding), so a misread mass or area drops the line instead of producing a wrong value.
- Angles: legs from the A x B column, thickness from the t column; the area must also match the
  geometry, t (A + B - t), within 6 %.
- Rows marked `*` (special/RSJ variants) are skipped. ISHB sizes rolled in several weights share one
  designation and show as "source contradicts itself"; a label scheme for them is part of the review.

## Consensus rules (scripts/lib/sections.py)

- Every printed mass is an interval: the value plus or minus half its last printed digit (79,5 kg/m is
  79.45 to 79.55; 31 lb/ft is 30.5 to 31.5 lb/ft). lb/ft converts exactly (x 0.45359237 / 0.3048).
  Two sources agree when their intervals overlap, so 5,6 (one decimal) agrees with 5.59 but 5.59 and
  5.60 do not.
- A designation is kept when at least two sources agree and agreeing sources outnumber dissenting ones.
  A source that prints two different masses for one designation is ignored for it.
- The kept text is that of the highest-precedence agreeing source; `srcValue` keeps it with its unit and
  names every agreeing source. `verification/<name>.json` holds another agreeing source's text per row.
- Kept rows carry `verifiedBy: "script:<name>-crosscheck"` and `verifiedOn` = retrieval date; the PR
  lists a 5 % random sample for the maintainer to tick against the sources.
- REVIEW.md lists every designation left out (single source, disagreement), kept rows with a dissent,
  and printed masses that differ from 0.785 x printed area by more than rounding + 1 % (information).

## Sources (retrieved 2026-12-01)

| id | precedence | source | file | URL | sha256 |
| --- | --- | --- | --- | --- | --- |
| is808 | 1 | IS 808:1989 'Dimensions for hot rolled steel beam, column, channel and angle sections' (third revision), Bureau of Indian Standards; scan with OCR text layer | `is.808.1989.pdf` | https://law.resource.org/pub/in/bis/S03/is.808.1989.pdf | `8fb21c5ad57d119e3854edda9f659c9237f9b9538cd6cbb93054794709bf7405` |
| sp6 | 2 | SP 6(1):1964 'ISI Handbook for Structural Engineers: Structural Steel Sections', Indian Standards Institution, Tables I-IV; scan with OCR text layer | `is.sp.6.1.1964.pdf` | https://law.resource.org/pub/in/bis/S03/is.sp.6.1.1964.pdf | `a11e3814fb2bdfab4114401fa82765b822db44288dd604765fcf36003962dd83` |
