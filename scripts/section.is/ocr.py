#!/usr/bin/env python3
"""Re-read the IS 808:1989 table pages with an OCR engine and commit the lines (readings 2 and 3).

Usage:
  python ocr.py ppocr-v3 <sources-dir>/is.808.1989.pdf scripts/section.is/input/is808-ocr.txt
  python ocr.py ppocr-v6 <sources-dir>/is.808.1989.pdf scripts/section.is/input/is808-ocr6.txt

Why: the scan's own OCR text layer (reading 1, read by extract.py with pdfplumber) misreads digits, and
IS 808:1989 has no second public table to check it against. Independent OCR models reading the same scan
give the cross-check: generate.py keeps a mass only where at least two readings agree and agreeing
readings outnumber dissenting ones. This is the one script in the repository outside the standard library
+ pdfplumber/pypdf/jsonschema rule (.claude/rules/scripts.md): like a download, it is run once and its
output is committed (sha256 in sources.json), so extract.py, generate.py and the tests need only the
allowed tools.

Engines (CPU, onnxruntime 1.32.0, pypdfium2 5.15.2, numpy):
- ppocr-v3: rapidocr_onnxruntime 1.2.3, PaddleOCR PP-OCRv3 detection + recognition models bundled in its wheel.
- ppocr-v6: rapidocr 3.10.0, PP-OCRv6 small detection + recognition models (fetched by rapidocr on first
            use; their sha256 are written to the output's header line).
Text-line orientation classification is off: the pages are upright, and the classifier turns some numbers
upside down ('98.0' read as '0.86').

Each table page is rendered at 4x (288 dpi); text boxes are grouped into lines by their vertical centre
(within half the page's median box height) and sorted left to right. Only the first 12 tokens of a line
are kept: designation, mass, area and the leading dimensions (A x B, t), which is all extract.py reads;
the sectional properties further right are not copied.
"""
from __future__ import annotations

import hashlib
import pathlib
import statistics
import sys

PAGES = range(7, 19)   # 0-based: Tables 2.1-4.2 (beams, columns, channels) and 5.1-6.2 (angles)
SCALE = 4
KEEP_TOKENS = 12


def page_lines(boxes) -> list[str]:
    """boxes: [(quad, text)] -> line texts, top to bottom, tokens left to right."""
    if not boxes:
        return []
    h = statistics.median(q[2][1] - q[0][1] for q, _ in boxes)
    items = sorted(boxes, key=lambda b: (b[0][0][1] + b[0][2][1]) / 2)
    lines: list[list] = []
    for q, t in items:
        y = (q[0][1] + q[2][1]) / 2
        if lines and abs(lines[-1][0] - y) < h * 0.5:
            lines[-1][1].append((q, t))
        else:
            lines.append([y, [(q, t)]])
    out = []
    for _, rs in lines:
        text = " ".join(t for _, t in sorted(rs, key=lambda r: r[0][0][0]))
        out.append(" ".join(text.split()[:KEEP_TOKENS]))
    return out


def _models(package) -> str:
    root = pathlib.Path(package.__file__).parent
    return ", ".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}"
                     for p in sorted(root.rglob("*.onnx")))


def engine(name: str):
    """(read(image) -> [(quad, text)], description)."""
    if name == "ppocr-v3":
        import rapidocr_onnxruntime as pkg  # noqa: PLC0415
        e = pkg.RapidOCR()
        return (lambda img: [(q, t) for q, t, _ in (e(img, use_cls=False)[0] or [])],
                f"rapidocr_onnxruntime 1.2.3 PP-OCRv3 ({_models(pkg)})")
    if name == "ppocr-v6":
        import rapidocr as pkg  # noqa: PLC0415
        e = pkg.RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error"})

        def read(img):
            r = e(img)
            return [(q.tolist(), t) for q, t in zip(r.boxes if r.boxes is not None else [], r.txts or ())]
        e(__import__("numpy").full((64, 64, 3), 255, dtype="uint8"))  # first call fetches the models
        return read, f"rapidocr 3.10.0 PP-OCRv6 small ({_models(pkg)})"
    raise SystemExit(f"unknown engine {name!r}")


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    import numpy as np  # noqa: PLC0415
    import pypdfium2 as pdfium  # noqa: PLC0415

    read, desc = engine(argv[1])
    pdf, n = pdfium.PdfDocument(argv[2]), 0
    with open(argv[3], "w", encoding="utf-8") as out:
        out.write(f"# IS 808:1989 table lines re-read by scripts/section.is/ocr.py {argv[1]}: {desc}; 4x render, "
                  "no orientation classifier; page (0-based)<TAB>first 12 tokens\n")
        for p in PAGES:
            for line in page_lines(read(np.array(pdf[p].render(scale=SCALE).to_pil()))):
                out.write(f"{p}\t{line}\n")
                n += 1
    print(f"wrote {n} lines from pages {PAGES.start + 1}-{PAGES.stop} -> {argv[3]}")


if __name__ == "__main__":
    main(sys.argv)
