#!/usr/bin/env python3
"""Extract flange weight observations from the pinned Weldbend catalogues.

Usage:  python -I scripts/flange.weldbend/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the two PDFs listed in scripts/flange.weldbend/sources.json (download them once;
see SOURCE.md). Every file's sha256 is checked before parsing.

Read: the 'calculated flange weights' tables, pp. 99-104 (Class 150, 300, 600, 900, 1500, 2500), of
the Weldbend Catalog 63rd edition, from the imperial PDF (pounds) and from the separately published
English metric PDF (kilograms). Both are born-digital text. Each page has an 'asme b16.5' section
(NPS 1/2-24) and, for Class 150-900, 'asme b16.47 series a' and 'series b' sections (NPS 30-48),
with four weight columns: 'threaded & slip-on', 'weld neck', 'blind', 'lap joint'.

Columns are located from the header words' x positions on each page; every value must sit under
exactly one header, and every data row must fill all four columns (a '—' counts as filled and
means 'not made'), else the page is refused. Output: one row per (source, standard, class, NPS,
flange type) weight cell, with the text as printed. The 'threaded & slip-on' cell gives one SO and
one TH observation. No consensus is applied here; generate.py does that. Nothing is typed by hand.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import sha256_file  # noqa: E402
from pipenorm import nps_label, parse_nps, parse_number  # noqa: E402

FIELDS = ["source", "standard", "cls", "nps", "type", "value", "unit", "text", "column", "where"]
PAGES = range(99, 105)
CLASSES = {99: 150, 100: 300, 101: 600, 102: 900, 103: 1500, 104: 2500}

# Header word (first word of the column title) -> column name -> dataset types it gives.
HEADERS = {"threaded": "threaded & slip-on", "weld": "weld neck", "blind": "blind", "lap": "lap joint"}
COLUMN_TYPES = {"threaded & slip-on": ("SO", "TH"), "weld neck": ("WN",), "blind": ("BL",), "lap joint": ("LJ",)}
# B16.5 has no Class 2500 slip-on. The Class 2500 dimension page (p. 97) gives hub lengths for threaded,
# lap joint and weld neck only, so on p. 104 the 'threaded & slip-on' weights are threaded weights.
# read_pdf() checks p. 97's header for the absence of 'slip-on' before relying on this.
THREADED_ONLY = {2500: 97}
NOT_MADE = "—"
COL_TOL = 15.0  # points; header centre to value centre (catalogue offsets are < 1 pt)


def _centre(w) -> float:
    return (w["x0"] + w["x1"]) / 2


def _lines(words) -> list[list[dict]]:
    """Group words into text lines by vertical centre (rows are 16 pt apart)."""
    out: list[list] = []
    for w in sorted(words, key=lambda w: ((w["top"] + w["bottom"]) / 2, w["x0"])):
        c = (w["top"] + w["bottom"]) / 2
        if out and abs(out[-1][0] - c) < 4:
            out[-1][1].append(w)
        else:
            out.append([c, [w]])
    return [sorted(ws, key=lambda w: w["x0"]) for _, ws in out]


def _header(words) -> tuple[int, dict[str, float], float, float]:
    """Class number, column centres, the OD column centre and the y below which data starts."""
    lines = _lines(words)
    cls = None
    for ws in lines:
        texts = [w["text"] for w in ws]
        if "class" in texts:
            i = texts.index("class")
            if i + 1 < len(texts) and texts[i + 1].isdigit():
                cls = int(texts[i + 1])
                break
    if cls is None:
        raise ValueError("class label not found")
    centres: dict[str, float] = {}
    bottom = 0.0
    for i, w in enumerate(words):
        name = HEADERS.get(w["text"])
        if name is None:
            continue
        # 'weld neck' and 'lap joint' are two words; the column centre is the centre of the pair.
        span = [w]
        tail = {"weld": "neck", "lap": "joint"}.get(w["text"])
        if tail:
            nxt = [v for v in words if v["text"] == tail and abs(v["top"] - w["top"]) < 2 and 0 < v["x0"] - w["x1"] < 6]
            if len(nxt) != 1:
                raise ValueError(f"header '{w['text']} {tail}' not found")
            span.append(nxt[0])
        if name in centres:
            raise ValueError(f"header '{name}' twice")
        centres[name] = (span[0]["x0"] + span[-1]["x1"]) / 2
        bottom = max(bottom, w["bottom"])
    if set(centres) != set(COLUMN_TYPES):
        raise ValueError(f"weight headers found: {sorted(centres)}")
    od = [w for w in words if w["text"] == "diameter"]
    if len(od) != 1:
        raise ValueError("'diameter' header not found")
    return cls, centres, _centre(od[0]), bottom


def parse_weight_page(words) -> tuple[int, list[tuple[str, str, str, dict[str, str]]]]:
    """One 'calculated flange weights' page -> (class, [(standard, nps, od text, {column: text})]).
    Section markers switch the standard; '—' cells are dropped from the cell dict."""
    cls, centres, od_c, head_bottom = _header(words)
    first_col = min(centres.values())
    rows = []
    std = None
    for ws in _lines([w for w in words if w["top"] > head_bottom + 4]):
        texts = [w["text"].lower() for w in ws]
        if texts[:2] == ["asme", "b16.5"]:
            std = "B16.5"
            continue
        if texts[:2] == ["asme", "b16.47"] and len(texts) == 4 and texts[2] == "series" and texts[3] in ("a", "b"):
            std = "B16.47" + texts[3].upper()
            continue
        nps_words = [w for w in ws if w["x1"] < od_c - 25]
        nps = parse_nps(" ".join(w["text"] for w in nps_words)) if nps_words else None
        if nps is None or len(nps_words) == len(ws):
            continue  # not a data row (a lone number is the page number)
        if std is None:
            raise ValueError(f"NPS row {nps} before any section marker")
        od = [w for w in ws if abs(_centre(w) - od_c) < COL_TOL]
        rest = [w for w in ws if w not in nps_words and w not in od]
        if len(od) != 1 or any(_centre(w) < first_col - COL_TOL for w in rest):
            raise ValueError(f"row NPS {nps}: unexpected words {[w['text'] for w in ws]}")
        cells: dict[str, str] = {}
        for w in rest:
            hit = [n for n, c in centres.items() if abs(_centre(w) - c) < COL_TOL]
            if len(hit) != 1 or hit[0] in cells:
                raise ValueError(f"row NPS {nps}: '{w['text']}' is not under one weight column")
            cells[hit[0]] = w["text"]
        if set(cells) != set(centres):
            raise ValueError(f"row NPS {nps}: columns {sorted(cells)}")
        rows.append((std, nps_label(nps), od[0]["text"], {k: v for k, v in cells.items() if v != NOT_MADE}))
    return cls, rows


def observations(source: str, unit: str, page: int, cls: int, rows) -> list[dict]:
    label = "catalogue" if source == "wb-catalogue" else "metric catalogue"
    out = []
    for std, nps, _od, cells in rows:
        suffix = "-B" if std == "B16.47B" else ""
        for column, types in COLUMN_TYPES.items():
            if column not in cells:
                continue
            if cls in THREADED_ONLY and column == "threaded & slip-on":
                types = ("TH",)
            text = cells[column]
            v = parse_number(text)
            for typ in types:
                out.append({"source": source, "standard": std, "cls": str(cls), "nps": nps, "type": typ + suffix,
                            "value": "" if v is None else f"{v:g}", "unit": unit, "text": text,
                            "column": column, "where": f"{label} p.{page}"})
    return out


def read_pdf(path: pathlib.Path, source: str, unit: str) -> list[dict]:
    import pdfplumber

    out = []
    with pdfplumber.open(path) as pdf:
        for cls, pno in THREADED_ONLY.items():
            text = pdf.pages[pno - 1].extract_text() or ""
            head = text.split("asme b16.5")[0]
            if f"class {cls} steel pipe Flanges" not in text or "threaded" not in head or "slip-on" in head:
                raise ValueError(f"{path.name} p.{pno}: expected a Class {cls} header with threaded and no slip-on")
        for pno in PAGES:
            page = pdf.pages[pno - 1]
            text = page.extract_text() or ""
            if "calculated Flange weights" not in text:
                raise ValueError(f"{path.name} p.{pno}: not a 'calculated flange weights' page")
            cls, rows = parse_weight_page(page.extract_words())
            if cls != CLASSES[pno]:
                raise ValueError(f"{path.name} p.{pno}: class {cls}, expected {CLASSES[pno]}")
            out += observations(source, unit, pno, cls, rows)
    return out


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    src, dest = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    meta = json.loads((HERE / "sources.json").read_text())
    files = {}
    for s in meta["sources"]:
        got = sha256_file(src / s["file"])
        if got != s["sha256"]:
            sys.exit(f"{s['file']}: sha256 {got} does not match sources.json")
        files[s["id"]] = src / s["file"]
    obs = read_pdf(files["wb-catalogue"], "wb-catalogue", "lb") + read_pdf(files["wb-metric"], "wb-metric", "kg")
    with dest.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(obs)
    by: dict[str, int] = {}
    for o in obs:
        by[o["source"]] = by.get(o["source"], 0) + 1
    print(f"{len(obs)} observations -> {dest} ({', '.join(f'{k}: {v}' for k, v in by.items())}); "
          f"{sum(1 for o in obs if not o['value'])} unreadable cells")


if __name__ == "__main__":
    main(sys.argv)
