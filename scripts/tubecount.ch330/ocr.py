#!/usr/bin/env python3
"""Read the two scanned table pages of the Clarkson CH330 tube-count notes with an OCR engine (readings).

Usage:
  python ocr.py <engine> <mode> <sources-dir>/ch330-tube-counts.pdf scripts/tubecount.ch330/input/<reading>.csv
    engine: ppocr-v3 | ppocr-v6
    mode:   cell  - every table cell is cropped and read on its own
            strip - every table column is read as one tall strip; each text box goes to the nearest row

Why: the notes are a scan with no text layer and there is no second public copy of the table, so the
cross-check is four independent machine readings of the same scan (2 engines x 2 ways of cropping).
generate.py keeps a count only where at least two readings agree and agreeing readings outnumber any other
value. Like scripts/section.is/ocr.py this is the one script here outside the standard library +
pdfplumber/pypdf/jsonschema rule (.claude/rules/scripts.md): it is run once, like a download, and its
outputs are committed with their sha256 in sources.json, so generate.py and the tests need only the
standard library.

Engines (CPU; onnxruntime, pypdfium2, numpy):
- ppocr-v3: rapidocr_onnxruntime 1.2.3, PaddleOCR PP-OCRv3 detection + recognition models bundled in its wheel.
- ppocr-v6: rapidocr 3.10.0, PP-OCRv6 small models (fetched by rapidocr on first use).
Text-line orientation classification is off (the pages are upright).

Grid. Pages are rendered at 4x (288 dpi). The column bands below are fixed per page, read off the long
vertical rules of the scan (x in pixels at 4x). Text rows are found from the ink profile of the '1 Pass'
column (every table row has a 1-pass count); a gap of more than 1.5 row pitches starts a new block (one
shell size). The output lists every row of every block, the shell ID and OTL cells of its first row and the
tube-size label cell of every row, so generate.py can check the committed layout against the scan.
"""
from __future__ import annotations

import csv
import hashlib
import pathlib
import statistics
import sys

SCALE = 4
# page -> (y range of the table body, column bands (name, x0, x1)) at SCALE; rules at x = 655/873/1235/1381/
# 1526/1674/1823 (page 0) and 622/809/1113/1237/1362/1487/1612 (page 1). A band stops about 10 px short of
# each rule: the scan is slightly skewed, and a rule inside a crop is read as a trailing '1'.
GRID = {
    0: ((630, 2660), [("shell", 420, 645), ("otl", 667, 863), ("label", 885, 1225), ("p1", 1245, 1369),
                      ("p2", 1391, 1514), ("p4", 1536, 1662), ("p6", 1684, 1811), ("p8", 1833, 1990)]),
    1: ((380, 2920), [("shell", 420, 612), ("otl", 632, 799), ("label", 819, 1103), ("p1", 1123, 1227),
                      ("p2", 1247, 1352), ("p4", 1372, 1477), ("p6", 1497, 1602), ("p8", 1622, 1750)]),
}
DARK = 110          # grey level below which a pixel is ink
ROW_INK = 8         # ink pixels across the 1-pass band for a scan line to belong to a text row
MIN_ROW_H = 10      # px; shorter ink runs are specks
CELL_INK = 60       # ink pixels for a cell to hold anything (a lone 1 has ~150 at 4x)
PAD = 40


def rows_of(gray, page):
    """[(block, row, y_centre)] for one page, from the ink profile of the 1-pass column."""
    import numpy as np  # noqa: PLC0415
    (y0, y1), cols = GRID[page]
    x0, x1 = next((a, b) for n, a, b in cols if n == "p1")
    ink = (gray[y0:y1, x0:x1] < DARK).sum(axis=1) >= ROW_INK
    runs: list[list[int]] = []
    for i, on in enumerate(ink):
        if on and runs and i - runs[-1][1] <= 3:
            runs[-1][1] = i
        elif on:
            runs.append([i, i])
    centres = [y0 + (a + b) // 2 for a, b in runs if b - a >= MIN_ROW_H]
    pitch = statistics.median(b - a for a, b in zip(centres, centres[1:]))
    out, block, row = [], 0, 0
    for i, y in enumerate(centres):
        if i and y - centres[i - 1] > 1.5 * pitch:
            block, row = block + 1, 0
        out.append((block, row, y))
        row += 1
    return out, pitch, np


def engine(name: str):
    if name == "ppocr-v3":
        import rapidocr_onnxruntime as pkg  # noqa: PLC0415
        e = pkg.RapidOCR()
        return (lambda img: [(q, t) for q, t, _ in (e(img, use_cls=False)[0] or [])],
                f"rapidocr_onnxruntime 1.2.3 PP-OCRv3 ({_models(pkg)})")
    if name == "ppocr-v6":
        import numpy  # noqa: PLC0415
        import rapidocr as pkg  # noqa: PLC0415
        e = pkg.RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error"})

        def read(img):
            r = e(img)
            return [(q.tolist(), t) for q, t in zip(r.boxes if r.boxes is not None else [], r.txts or ())]
        e(numpy.full((64, 64, 3), 255, dtype="uint8"))  # first call fetches the models
        return read, f"rapidocr 3.10.0 PP-OCRv6 small ({_models(pkg)})"
    raise SystemExit(f"unknown engine {name}")


def _models(package) -> str:
    root = pathlib.Path(package.__file__).parent
    return ", ".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}"
                     for p in sorted(root.rglob("*.onnx")))


def padded(np, img):
    h = img.shape[0]
    side = np.full((h, PAD, 3), 255, dtype=np.uint8)
    out = np.hstack([side, img, side])
    top = np.full((PAD, out.shape[1], 3), 255, dtype=np.uint8)
    return np.ascontiguousarray(np.vstack([top, out, top]))


def main(argv: list[str]) -> int:
    if len(argv) != 5 or argv[2] not in ("cell", "strip"):
        print(__doc__)
        return 2
    import pypdfium2 as pdfium  # noqa: PLC0415
    read, desc = engine(argv[1])
    mode, pdf_path, out_path = argv[2], pathlib.Path(argv[3]), pathlib.Path(argv[4])
    pdf = pdfium.PdfDocument(str(pdf_path))
    out_rows = []
    for page in range(len(pdf)):
        pil = pdf[page].render(scale=SCALE).to_pil()
        rgb = __import__("numpy").array(pil.convert("RGB"))
        gray = __import__("numpy").array(pil.convert("L"))
        grid, pitch, np = rows_of(gray, page)
        half = int(pitch / 2)
        (_, _), cols = GRID[page]
        for name, x0, x1 in cols:
            wanted = [(b, r, y) for b, r, y in grid if name not in ("shell", "otl") or r == 0]
            if mode == "cell":
                for b, r, y in wanted:
                    crop = rgb[y - half:y + half, x0:x1]
                    if int((gray[y - half:y + half, x0:x1] < DARK).sum()) < CELL_INK:
                        text = ""
                    else:
                        boxes = sorted(read(padded(np, crop)), key=lambda q: q[0][0][0])
                        text = " ".join(t for _, t in boxes)
                    out_rows.append((page, b, r, name, text))
            else:
                y_top = grid[0][2] - half
                y_bot = grid[-1][2] + half
                boxes = read(padded(np, rgb[y_top:y_bot, x0:x1]))
                got: dict[tuple[int, int], list] = {}
                for q, t in boxes:
                    yc = (q[0][1] + q[2][1]) / 2 - PAD + y_top
                    b, r, y = min(wanted, key=lambda g: abs(g[2] - yc))
                    if abs(y - yc) <= half:
                        got.setdefault((b, r), []).append((q[0][0], t))
                for b, r, _ in wanted:
                    out_rows.append((page, b, r, name, " ".join(t for _, t in sorted(got.get((b, r), [])))))
    src_sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {desc}; mode {mode}; scale {SCALE}; source sha256 {src_sha}\n")
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["page", "block", "row", "col", "text"])
        w.writerows(out_rows)
    print(f"{out_path}: {len(out_rows)} cells ({mode}, {desc.split(' (')[0]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
