---
paths: ["scripts/**"]
---
Scripts are Python 3.12, standard library + pdfplumber/pypdf/jsonschema only; deterministic; take input path and output path as arguments; print a summary of rows written; never fetch from the network at run time (download once, commit or record sha256).

Exception (maintainer chose IS 808:1989 for section.is, 2026-12-01): `scripts/section.is/ocr.py` uses an OCR engine (rapidocr + onnxruntime) to make second readings of a scanned standard. It is run once like a download; its output is committed and pinned by sha256 in `sources.json`, and every other script and test still uses only the tools above.

Exception (tubecount.ch330, 2026-12-01): `scripts/tubecount.ch330/ocr.py` uses the same OCR engines to read a scanned tube-count table that has no text layer and no second public copy. Same terms: run once, outputs committed and pinned by sha256 in `sources.json`; `generate.py` and the tests use only the standard library.

Exception (tank.is803, 2026-12-02): `scripts/tank.is803/ocr.py` uses the same OCR engines to make second and third readings of the IS 803:1976 scan, which has no second public copy. Same terms: run once, outputs committed and pinned by sha256 in `sources.json`; `extract.py`, `generate.py` and the tests use only the tools above.
