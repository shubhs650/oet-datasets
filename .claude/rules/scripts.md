---
paths: ["scripts/**"]
---
Scripts are Python 3.12, standard library + pdfplumber/pypdf/jsonschema only; deterministic; take input path and output path as arguments; print a summary of rows written; never fetch from the network at run time (download once, commit or record sha256).

Exception (maintainer chose IS 808:1989 for section.is, 2026-12-01): `scripts/section.is/ocr.py` uses an OCR engine (rapidocr + onnxruntime) to make second readings of a scanned standard. It is run once like a download; its output is committed and pinned by sha256 in `sources.json`, and every other script and test still uses only the tools above.
