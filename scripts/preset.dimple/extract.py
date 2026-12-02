#!/usr/bin/env python3
"""Capture every dimple-jacket gauge, gauge thickness and embossed-panel weight the pinned sources print,
into input/observations.csv.

Usage:  python -I scripts/preset.dimple/extract.py <sources-dir> scripts/preset.dimple/input/observations.csv

Reads the snapshots listed in sources.json (refuses a file whose sha256 differs):
- mueller: Temp-Plate brochure p. 13 'Materials, metal thicknesses, and design pressures' rows
  '<material> <ga> on <ga|in"> (<mm> on <mm>) ...' under DOUBLE EMBOSSED, SINGLE EMBOSSED and DIMPLED TYPE
  (the first gauge is the jacket sheet: single embossed = inflated jacket, dimpled type = dimple jacket);
  p. 5 weight chart (double-embossed panels, 14 gauge, lb by width x length in inches); and the stamped
  dimple jacket web page 'Material Thickness: <ga> gauge or <ga> gauge'.
- dci: technical data sheet X-7258-0, 'Available in ... thicknesses' under plug welded dimple jackets and
  laser welded (inflated) dimple jackets, with '(standard)' marks.
- holloway: dimple heat transfer shells page, 'all in <ga>-gauge and <ga>-gauge thicknesses'.
- deltat: PLATECOIL guide 'Standard Gauge, in. (mm)' rows '<ga> <in> (<mm>)'.
- wikipedia: 'Sheet metal' standard gauge table, columns Mfr Std Gauge for Sheet Steel and Stainless steel.
Each observation: source, file, item, process, gauge, quantity, value, unit, srcText. A pattern that stops
matching fails loudly. Nothing is computed here except inch fractions; generate.py does the arithmetic.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables  # noqa: E402

FIELDS = ["source", "file", "item", "process", "gauge", "quantity", "value", "unit", "srcText"]
GAUGES = ("10", "12", "14", "16", "18", "20")


def pdf_pages(path: pathlib.Path) -> list[str]:
    import pdfplumber  # noqa: PLC0415
    with pdfplumber.open(path) as pdf:
        return [pg.extract_text() or "" for pg in pdf.pages]


def html_text(path: pathlib.Path) -> str:
    t = path.read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def _o(source, file, item, process, gauge, quantity, value, unit, text):
    return {"source": source, "file": file, "item": item, "process": process, "gauge": gauge,
            "quantity": quantity, "value": f"{value:g}" if isinstance(value, float) else str(value),
            "unit": unit, "srcText": " ".join(str(text).split())}


# ── mueller ─────────────────────────────────────────────────────────────────────────────────────────

SECTIONS = {"DOUBLE EMBOSSED": "panel", "SINGLE EMBOSSED": "inflated", "DIMPLED TYPE": "dimple"}
M_ROW = re.compile(r"^(304, 316|A-620 Carbon Steel|Titanium, Grade 1) (\d+) on (\d+|\d+/\d+\") "
                   r"\( ?([\d.]+) on ([\d.]+)\)")
CHART_HEAD = re.compile(r"^Inches 23 29 35 47 59 71 83 95 107 119 131 143\b", re.M)
CHART_ROW = re.compile(r"^(12|24|36|48)((?: \d+){12})\b", re.M)
CHART_GAUGE = "Approximate weights (in pounds) based on No. 14 gauge"


def mueller_brochure(pages: list[str], file: str) -> list[dict]:
    out = []
    page = next((p for p in pages if "MATERIALS, METAL THICKNESSES, AND DESIGN PRESSURES" in p), None)
    if page is None:
        raise SystemExit("mueller: materials/thickness table not found")
    section = None
    rows = 0
    for line in page.splitlines():
        line = line.strip()
        for head, sec in SECTIONS.items():
            if line.startswith(head):
                section = sec
        m = M_ROW.match(line)
        if not m:
            continue
        if section is None:
            raise SystemExit(f"mueller: row before a section heading: {line}")
        material, ga, _base, mm, _base_mm = m.groups()
        family = "carbon steel" if material.startswith("A-620") else (
            "titanium" if material.startswith("Titanium") else "stainless")
        if family == "titanium":
            continue  # gauge thickness for titanium sheet is not steel gauge; jacket rows are steel only
        rows += 1
        if section in ("inflated", "dimple"):
            out.append(_o("mueller", file, "offer", section, ga, "family", family, "", line))
        out.append(_o("mueller", file, "thickness", section, ga, "tMm", float(mm), "mm", line))
    if rows < 15:
        raise SystemExit(f"mueller: expected about 20 steel rows in the thickness table, matched {rows}")
    chart = next((p for p in pages if "WEIGHT CHART" in p), None)
    if chart is None or not CHART_HEAD.search(chart) or CHART_GAUGE not in chart:
        raise SystemExit("mueller: weight chart heading or its 14 gauge note not found")
    lengths = [int(x) for x in CHART_HEAD.search(chart).group(0).split()[1:]]
    found = CHART_ROW.findall(chart)
    if [w for w, _ in found] != ["12", "24", "36", "48"]:
        raise SystemExit(f"mueller: weight chart rows {[w for w, _ in found]}")
    for width, vals in found:
        lbs = [int(v) for v in vals.split()]
        for length, lb in zip(lengths, lbs):
            out.append(_o("mueller", file, "panel", "panel", "14", f"W{width}xL{length}", lb, "lb",
                          f"width {width} in, length {length} in: {lb} lb; {CHART_GAUGE}"))
    return out


MUELLER_PAGE = re.compile(r"Material Thickness: (\d+) gauge or (\d+) gauge")


def mueller_page(text: str, file: str) -> list[dict]:
    m = MUELLER_PAGE.findall(text)
    if len(m) != 1:
        raise SystemExit(f"mueller stamped dimple page: thickness pattern matched {len(m)} times")
    src = MUELLER_PAGE.search(text).group(0)
    return [_o("mueller", file, "offer", "dimple", ga, "family", "stainless", "", src) for ga in m[0]]


# ── dci ─────────────────────────────────────────────────────────────────────────────────────────────

DCI = re.compile(r"(Plug Welded Dimple Jackets|Laser Welded Dimple Jackets \(Inflated\))|Available in (.+?) thicknesses")


def dci(pages: list[str], file: str) -> list[dict]:
    text = " ".join(pages[0].split())
    out, process = [], None
    for head, avail in DCI.findall(text):
        if head:
            process = "dimple" if head.startswith("Plug") else "inflated"
            continue
        if process is None:
            continue
        for ga, std in re.findall(r"(\d+) gauge( \(standard\))?", avail):
            out.append(_o("dci", file, "offer", process, ga, "standard", "yes" if std else "no", "",
                          f"{'Plug Welded Dimple Jackets' if process == 'dimple' else 'Laser Welded Dimple Jackets (Inflated)'}: "
                          f"Available in {avail} thicknesses"))
        process = None  # only the first 'Available in' after each heading
    got = sorted((o["process"], o["gauge"]) for o in out)
    if got != [("dimple", "14"), ("dimple", "16"), ("inflated", "18"), ("inflated", "20")]:
        raise SystemExit(f"dci: unexpected gauges {got}")
    return out


# ── holloway ────────────────────────────────────────────────────────────────────────────────────────

HOLLOWAY = re.compile(r"all in (\d+)-gauge and (\d+)-gauge thicknesses")


def holloway(text: str, file: str) -> list[dict]:
    m = HOLLOWAY.findall(text)
    if len(m) != 1 or "stainless steel dimple heat transfer surface" not in text:
        raise SystemExit(f"holloway: gauge pattern matched {len(m)} times")
    src = HOLLOWAY.search(text).group(0)
    return [_o("holloway", file, "offer", "dimple", ga, "family", "stainless", "", src) for ga in m[0]]


# ── deltat ──────────────────────────────────────────────────────────────────────────────────────────

DELTAT = re.compile(r"^(1[0-9]|20) (0\.\d+) \(([\d.]+)\)$", re.M)


def deltat(pages: list[str], file: str) -> list[dict]:
    page = next((p for p in pages if "Standard Gauge, in. (mm)a" in p), None)
    if page is None:
        raise SystemExit("deltat: 'Standard Gauge, in. (mm)' not found")
    rows = DELTAT.findall(page)
    if [r[0] for r in rows] != ["16", "14", "12"]:
        raise SystemExit(f"deltat: standard gauge rows {rows}")
    return [_o("deltat", file, "thickness", "panel", ga, "tIn", float(inch), "in", f"{ga} {inch} ({mm})")
            for ga, inch, mm in rows]


# ── wikipedia ───────────────────────────────────────────────────────────────────────────────────────

WP_COLS = {"Mfr Std Gauge for Sheet Steel inch (mm)": "carbon steel", "Stainless steel inch (mm)": "stainless"}


def wikipedia(page: str, file: str) -> list[dict]:
    tables = [t for t in read_tables(page) if t and t[0] and t[0][0] == "Gauge"
              and all(c in t[0] for c in WP_COLS)]
    if len(tables) != 1:
        raise SystemExit(f"wikipedia: expected one gauge table, found {len(tables)}")
    t = tables[0]
    out = []
    for r in t[2:]:
        if r[0] not in GAUGES:
            continue
        for col, family in WP_COLS.items():
            cell = r[t[0].index(col)]
            m = re.fullmatch(r"(0\.\d+) \(([\d.]+)\)", cell)
            if not m:
                raise SystemExit(f"wikipedia: gauge {r[0]} {col}: '{cell}'")
            out.append(_o("wikipedia", file, "thickness", family, r[0], "tIn", float(m.group(1)), "in",
                          f"gauge {r[0]}, {col}: {cell}"))
    if len(out) != 2 * len(GAUGES):
        raise SystemExit(f"wikipedia: expected gauges {GAUGES}, got {len(out) // 2}")
    return out


# ── driver ──────────────────────────────────────────────────────────────────────────────────────────


def check(path: pathlib.Path, sha: str) -> None:
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha:
        raise SystemExit(f"{path.name}: sha256 {got} differs from sources.json {sha}")


def extract(src_dir: pathlib.Path, cfg: dict) -> list[dict]:
    obs = []
    for s in cfg["sources"]:
        for f in s["files"]:
            p = src_dir / f["file"]
            check(p, f["sha256"])
            name = f["file"]
            if s["id"] == "mueller" and name.endswith(".pdf"):
                obs += mueller_brochure(pdf_pages(p), name)
            elif s["id"] == "mueller":
                obs += mueller_page(html_text(p), name)
            elif s["id"] == "dci":
                obs += dci(pdf_pages(p), name)
            elif s["id"] == "holloway":
                obs += holloway(html_text(p), name)
            elif s["id"] == "deltat":
                obs += deltat(pdf_pages(p), name)
            elif s["id"] == "wikipedia":
                obs += wikipedia(p.read_text(encoding="utf-8"), name)
            else:
                raise SystemExit(f"no reader for {s['id']}")
    return obs


def write(obs: list[dict], out: pathlib.Path) -> None:
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(obs)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    obs = extract(pathlib.Path(argv[1]), cfg)
    write(obs, pathlib.Path(argv[2]))
    print(f"wrote {len(obs)} observations -> {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
