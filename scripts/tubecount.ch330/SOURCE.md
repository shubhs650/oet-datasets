# tubecount.ch330 — provenance

`datasets/tubecount.ch330.json` 1.0.0 carries published shell-and-tube **tube counts**: shell ID 8.07 to
42 in, tubes 5/8 in on 13/16 in triangular, 3/4 in on 15/16 in triangular, 3/4 in on 1 in square and
triangular, 1 in on 1-1/4 in square and triangular pitch, 1, 2, 4, 6 and 8 tube passes, with the outer tube
limit (OTL) printed per shell. It is the fixture for Tonnage's M5 acceptance check ("tube count within ±2 %
of published table rows").

## Source

| id | document | url | sha256 |
| --- | --- | --- | --- |
| `ch330` | R. Shankar Subramanian, "Tube Counts for Shell-and-Tube Heat Exchangers", Clarkson University CH330 course notes (2 pages, PDF created 2014-07-03). The notes reproduce "a two-part table" of tube counts for the course design project. | https://web2.clarkson.edu/projects/subramanian/ch330/notes/Shell%20and%20Tube%20Heat%20Exchanger%20Tube%20Counts.pdf | `6c666c75f8cbf6f534e8159c58f48c4c27468746537201a2b7494192cbb58b47` |

Retrieved 2026-12-01. The PDF is not redistributed here: download it to `<sources-dir>/ch330-tube-counts.pdf`.

**Licence.** No openly licensed tube-count table was found. Every public table is a copy of one in a
copyrighted handbook or textbook (the notes do not name theirs). As for the vendor catalogues in this
repository, only the counts are taken, as factual data with attribution. The notes and their page images
are not copied. Searched and not used: NPTEL "Process Design of Heat Exchanger" (it refers to a table but
does not print one), the P&I Design/Chemstations "Design and Rating of Shell and Tube Heat Exchangers"
Appendix XII (a single re-typed table, "Perry Table 11-3, Table B 3/4 od on 15/16 triangular". Its small-shell
counts exceed the lattice maximum for that tube size, e.g. 64 tubes in an 8 in shell where at most 54 fit, so
its labels can't be trusted), PDHonline M371 (no table), several scribd/epdf copies of handbooks (pirated,
not used), and the MIT-licensed `ht` Python package (it has tube-count correlations and lattice
counts, not a published table).

## Pipeline

```
# once, outside the allowed-tools rule (see .claude/rules/scripts.md); outputs committed, sha256 in sources.json
for e in ppocr-v3 ppocr-v6; do for m in cell strip; do
  python scripts/tubecount.ch330/ocr.py $e $m <sources-dir>/ch330-tube-counts.pdf scripts/tubecount.ch330/input/$e-$m.csv
done; done
# standard library only
python -I scripts/tubecount.ch330/generate.py scripts/tubecount.ch330 datasets/tubecount.ch330.json
python -I scripts/run_tests.py
```

The scan has no text layer, and there is no second public copy of the table, so the second source is
another reading of the same scan, as for `section.is`. There are four readings: two OCR engines (PaddleOCR
PP-OCRv3 via rapidocr_onnxruntime 1.2.3, and PP-OCRv6 small via rapidocr 3.10.0), each run two ways:
every cell cropped on its own, and every column read as one strip. A count is kept where at least two
readings agree and outnumber every other value (`generate.py` docstring has the repair rules). The
readings fail in different ways: v3 reads some 199s upside down as 661, and the strips merge neighbouring
rows on the noisier page 1, so agreement between them is real evidence.

## Checks beyond agreement

- **Geometry.** Every count lies between 40 % and 105 % of the most tubes a lattice of that pitch can fit
  with every tube inside the OTL (the shell ID where the OTL is illegible). On page 1, 12 of the 42
  one-pass counts equal that maximum exactly, 28 are 90-99 % of it and two (17-1/4 in: 339 and 188) exceed
  it by 1-3 %. That confirms the OTL definition (circle enclosing the tube outer edges) and the tube-size
  labels.
- **Order.** Within a column (same tube, pitch, layout and passes) counts rise with shell size.
- **Labels.** Tube sizes, pitches and the shell-ID fractions are printed as stacked fractions that OCR
  can't read. They were read by eye into `input/layout.csv` (the only hand-read input). `generate.py` stops
  if their square/triangle symbols, shell-ID integer parts or decimal OTLs disagree with the readings.

Rows carry `verifiedBy: script:tubecount-ch330-ocr-consensus`. No human has checked them yet. The PR lists a
5 % sample for that. Left-out cells and open questions are in `REVIEW.md`.
