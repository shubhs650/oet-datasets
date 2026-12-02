#!/usr/bin/env python3
"""Re-read the IS 803:1976 pages used by tank.is803 with an OCR engine and commit the lines (readings 2 and 3).

Usage:
  python ocr.py ppocr-v3 <sources-dir>/is.803.1976.pdf scripts/tank.is803/input/is803-ocr.txt
  python ocr.py ppocr-v6 <sources-dir>/is.803.1976.pdf scripts/tank.is803/input/is803-ocr6.txt

Why: the Public.Resource.Org scan of IS 803:1976 carries its own OCR text layer (reading 1, read by
extract.py with pdfplumber), which misreads characters ('IO.0' for 10.0, '2960' for 296.0), and there is
no second public copy of the standard to check it against. Two independent OCR models reading the same
scan give the cross-check: generate.py keeps a number only where at least two readings agree and no
reading that parses disagrees. Same terms as scripts/section.is/ocr.py (.claude/rules/scripts.md
exception): run once like a download; output committed and pinned by sha256 in sources.json; extract.py,
generate.py and the tests use only the standard library + pdfplumber.

The scan is a book spread: each PDF page holds a full left page and the cut-off left column of the
next page (which the next PDF page holds in full). extract.gutter() finds the gutter from the text layer
(the widest gap of at least 20 pt in word coverage between 50 % and 90 % of the width); the script writes
it as a header line ('# gutter <page> <x/width>') and reads only the left of it, as extract.py does.

Engines (CPU, onnxruntime, pypdfium2, numpy):
- ppocr-v3: rapidocr_onnxruntime 1.2.3, PaddleOCR PP-OCRv3 models bundled in its wheel.
- ppocr-v6: rapidocr 3.10.0, PP-OCRv6 small models (fetched on first use; sha256 in the header line).
Orientation classification is off (the pages are upright). Each page's media box (the text layer's frame; the crop box hides part of the
scan) is rendered at 4x (288 dpi); boxes
are grouped into lines by vertical centre and sorted left to right.
"""
from __future__ import annotations

import hashlib
import pathlib
import statistics
import sys

PAGES = (29, 33, 34, 35, 36, 37, 38, 40, 43, 46)  # 0-based: 6.3.6.2 curb angles; 6.3.8 wind girders; Table 7; 6.4.4 roofs; Fig. 9; 7.7 stairs
SCALE = 4


def page_lines(boxes) -> list[str]:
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
    return [" ".join(" ".join(t for _, t in sorted(rs, key=lambda r: r[0][0][0])).split()) for _, rs in lines]


def _models(package) -> str:
    root = pathlib.Path(package.__file__).parent
    return ", ".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}"
                     for p in sorted(root.rglob("*.onnx")))


def engine(name: str):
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
        e(__import__("numpy").full((64, 64, 3), 255, dtype="uint8"))
        return read, f"rapidocr 3.10.0 PP-OCRv6 small ({_models(pkg)})"
    raise SystemExit(f"unknown engine {name!r}")


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    import numpy as np  # noqa: PLC0415
    import pypdfium2 as pdfium  # noqa: PLC0415

    import pdfplumber  # noqa: PLC0415
    from extract import gutter  # noqa: PLC0415

    read, desc = engine(argv[1])
    pdf, n = pdfium.PdfDocument(argv[2]), 0
    with pdfplumber.open(argv[2]) as plumb:
        gutters = {p: gutter(plumb.pages[p]) for p in PAGES}
    with open(argv[3], "w", encoding="utf-8") as out:
        out.write(f"# IS 803:1976 pages re-read by scripts/tank.is803/ocr.py {argv[1]}: {desc}; 4x render, "
                  "no orientation classifier, left page only; page (0-based)<TAB>line\n")
        for p in PAGES:
            page = pdf[p]
            page.set_cropbox(*page.get_mediabox())  # the text layer (and extract.py) use the media box
            img = np.array(page.render(scale=SCALE).to_pil().convert("RGB"))
            g = gutters[p]
            out.write(f"# gutter {p} {g:.4f}\n")
            left = np.ascontiguousarray(img[:, : int(img.shape[1] * g)])
            for line in page_lines(read(left)):
                out.write(f"{p}\t{line}\n")
                n += 1
    print(f"wrote {n} lines from {len(PAGES)} pages -> {argv[3]}")


if __name__ == "__main__":
    main(sys.argv)
