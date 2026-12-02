# tank.is803 — provenance

Two datasets for Tonnage's tank builder (M6) (`rules.tank` 1.1.0 adds the roof rules; `preset.wind-girder` 1.0.0), `kind: "transcribed"`:

| dataset | rows | what | consumer |
| --- | --- | --- | --- |
| `rules.tank` (1.1.0) | 29 | minimum top curb angle by tank diameter; wind girder section modulus rule Z = 0.059·D²·H (cm³, D and H in m), its design pressure, shell width (16 t), minimum angle and plate; open-top curb angle; supported cone roof rafter spacing, single-centre-column limit, girder and rafter length guides (6.4.4 e, Fig. 9 notes); gangway, handrail, toe board and stair geometry (width, tread, rise, angle, rail height, post spacing) | curb angle and wind girder defaults (M6.6), access geometry (M6.7) |
| `preset.wind-girder` | 57 | Table 7: section modulus of typical wind girders, details A top angle, B curb angle, C single angle, D two angles, E and F formed plate (by plate width b), for 5 and 6 mm shells | wind girder default: lightest row with Z ≥ required |

Columns: `rules.tank` = key, dMaxMm (upper diameter of a band, empty above the last), tMaxMm / tMinMm (shell
thickness bounds), value, section (IS 808 angle label as in `section.is`, e.g. `ISA 65X65X6`), unit, basis
(clause and meaning), srcValue, verifiedBy, verifiedOn. `preset.wind-girder` = key (`<detail> <member>` or
`<detail> B <b>`), detail, detailName, member, bMm, zCm3Shell5, zCm3Shell6, basis, srcValue, verifiedBy,
verifiedOn.

## Source

| id | reading | document | url | sha256 |
| --- | --- | --- | --- | --- |
| `is803` | 1 | IS 803:1976 "Code of practice for design, fabrication and erection of vertical mild steel cylindrical welded oil storage tanks" (first revision), Bureau of Indian Standards; scan with its own OCR text layer, pages 26–43 (PDF pages 30, 34–39, 41, 44, 47) | https://law.resource.org/pub/in/bis/S03/is.803.1976.pdf | `5eceddf48998904237f32d5a84514987ab773db6eab89120eef431340f0feb93` |
| `is803ocr` | 2 | the same scan re-read by PaddleOCR PP-OCRv3 (rapidocr_onnxruntime 1.2.3), `input/is803-ocr.txt` | — | `fc6ec4c6834db8156daf30fc8fc733d45f6179589d1097d8040d69bf30fb73ed` |
| `is803ocr6` | 3 | the same scan re-read by PaddleOCR PP-OCRv6 small (rapidocr 3.10.0), `input/is803-ocr6.txt` | — | `f6f8c8caf342ffcef8b5cc492aa8dc39d5054b327a1688818caa341a568917ca` |

Retrieved 2026-12-01 from Public.Resource.Org ("Disclosure to Promote the Right To Information"), the same
publisher as IS 808:1989 for `section.is`. The PDF is not redistributed here: download it to
`<sources-dir>/is.803.1976.pdf`.

**Why IS 803.** API 650 (Table 5.20 wind girder moduli, top angle sizes, stairway rules) is not freely
available, and no public copy was found that is not pirated. IS 803:1976 is an Indian Standard published
openly by Public.Resource.Org and carries the same kinds of rules in metric units with IS 808 angles. Its
values are the 1976 Indian rules, not API 650's; Tonnage labels them as IS 803 defaults, editable per project.

## Pipeline

```
# once, outside the allowed-tools rule (see .claude/rules/scripts.md); outputs committed, sha256 in sources.json
python scripts/tank.is803/ocr.py ppocr-v3 <sources-dir>/is.803.1976.pdf scripts/tank.is803/input/is803-ocr.txt
python scripts/tank.is803/ocr.py ppocr-v6 <sources-dir>/is.803.1976.pdf scripts/tank.is803/input/is803-ocr6.txt
# pdfplumber + standard library
python -I scripts/tank.is803/extract.py <sources-dir> scripts/tank.is803/input/observations.csv
python -I scripts/tank.is803/generate.py scripts/tank.is803/input/observations.csv datasets scripts/tank.is803/REVIEW.md
TANK_IS803_SOURCES=<sources-dir> python -I scripts/run_tests.py   # without the variable the re-extract test is skipped
```

The scan is a book spread: each PDF page shows the left page and the cut-off first column of the next one.
`extract.gutter()` finds the gap in the text layer and both the text layer and the OCR readings are cropped
there. The media box is read, not the crop box (the crop box hides part of the scan).

## Second source

There is no second public copy of IS 803:1976, so the cross-check is three readings of the scan, as for
`section.is`. Every number is parsed from each reading by the same code; `generate.py` keeps it when at
least two readings agree and agreeing readings outnumber dissenting ones (`verifiedBy:
script:is803-ocr-consensus`). Formed-plate rows (smooth series in b) read by one reading only are kept when
their second difference fits their neighbours' (`script:is803-single-reading-smooth`; one row, F B 350,
where the text layer reads the b as '35G'). The same check flags a printed value off its series (E B 1000)
in REVIEW.md. No row is human-verified.
