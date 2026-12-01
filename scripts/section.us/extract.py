#!/usr/bin/env python3
"""Extract American section weights (lb/ft, or kg/m where a source prints metric) from the pinned sources.

Usage:  python -I scripts/section.us/extract.py <sources-dir> scripts/section.us/input/observations.csv

<sources-dir> holds the files listed in scripts/section.us/sources.json (download them once; see
SOURCE.md). Every file's sha256 is checked before parsing. Output: one row per (source, designation)
cell with the weight exactly as printed. No consensus here; generate.py does that. Nothing is typed by
hand. Needs pdfplumber (ArcelorMittal PDF); the AISC table is read from the wheel with sqlite3.
"""
from __future__ import annotations

import pathlib
import re
import sqlite3
import sys
import zipfile
from decimal import Decimal

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from sections import observation, us_designation  # noqa: E402
from sectionsrc import checked_files, find_col, html_tables, pdf_lines, pick_mass, write_obs  # noqa: E402

SERIES = ("W", "S", "HP", "C", "MC", "L")


def _float_text(v: float) -> str:
    """AISC weights are stored as floats; print them as published (335.0 -> '335', 10.5 -> '10.5')."""
    t = repr(float(v))
    return t[:-2] if t.endswith(".0") else t


def aisc_tables(wheel) -> list[tuple[str, str, str, str, float]]:
    """(Type, imperial label, metric label, area, weight lb/ft) rows; the two tables share row order."""
    with zipfile.ZipFile(wheel) as z:
        blob = z.read("xsect/data/xsect.sqlite")
    con = sqlite3.connect(":memory:")
    con.deserialize(blob)
    imp = con.execute("select Type, name, area, unit_weight from aisc_imperial_15_0 order by rowid").fetchall()
    met = con.execute("select Type, name from aisc_metric_15_0 order by rowid").fetchall()
    if len(imp) != len(met) or any(a[0] != b[0] for a, b in zip(imp, met)):
        raise SystemExit("AISC imperial and metric tables do not line up")
    return [(t, n, m[1], a, w) for (t, n, a, w), m in zip(imp, met)]


def aisc(paths, table) -> list[dict]:
    out = []
    for i, (typ, name, _metric, _area, w) in enumerate(table):
        if typ not in SERIES or w is None:
            continue
        d = us_designation(name)
        o = d and observation("aisc", d[0], d[1], _float_text(w), "lb/ft", f"aisc_imperial_15_0 row {i + 1}")
        if o:
            out.append(o)
    return out


def _angle_key(a: str, b: str, t: str):
    return tuple(Decimal(x.replace(",", ".")).normalize() for x in (a, b, t))


# ArcelorMittal: imperial summary tables (pages 123-125, 0-based 122-124) and angle detail pages (154-157).
AM_SUMMARY = range(122, 125)
AM_ANGLES = range(153, 157)
AM_ANGLE_ROW = re.compile(r"^L (\d+) x (\d+) x (\d+(?:[.,]\d+)?)\s*(.*)$")


def _am_summary_segments(line: str):
    """Split a summary line into (series, tokens) segments: 'C 380 x 74 60 50.4 C 12 x 30 25 20.7'."""
    toks = line.split()
    segs, cur = [], None
    for i, t in enumerate(toks):
        if t in SERIES[:-1] and i + 1 < len(toks) and re.fullmatch(r"\d+(?:\.\d+)?", toks[i + 1]):
            cur = (t, [])
            segs.append(cur)
        elif cur is not None:
            cur[1].append(t)
    return segs


def am(paths, table) -> list[dict]:
    out = []
    pdf = paths[0]
    for page, line in pdf_lines(pdf, AM_SUMMARY):
        for ser, toks in _am_summary_segments(line):
            depth = toks[0]
            if float(depth) > 44:  # metric list (depth in mm); the imperial list sits beside it
                continue
            rest = toks[1:]
            if "x" in rest:
                rest = rest[len(rest) - rest[::-1].index("x"):]
            for w in rest:
                if not re.fullmatch(r"\d+(?:\.\d+)?", w):
                    break
                d = us_designation(f"{ser} {depth} x {w}")
                o = d and observation("am", d[0], d[1], w, "lb/ft", f"page {page + 1} (imperial summary)")
                if o:
                    out.append(o)
    metric_to_imperial = {}
    for typ, name, metric, _a, _w in table:
        m = typ == "L" and re.fullmatch(r"L(\d+)X(\d+)X(\d+(?:\.\d+)?)", metric)
        if m:
            metric_to_imperial[_angle_key(*m.groups())] = name
    for page, line in pdf_lines(pdf, AM_ANGLES):
        m = AM_ANGLE_ROW.match(line)
        if not m:
            continue
        imperial = metric_to_imperial.get(_angle_key(m.group(1), m.group(2), m.group(3)))
        toks = [t for t in m.group(4).split() if t not in (")", "#")]
        hit = pick_mass(toks)
        if imperial is None or hit is None:
            continue
        d = us_designation(imperial)
        o = d and observation("am", d[0], d[1], hit[0], "kg/m",
                              f"page {page + 1} (L {m.group(1)} x {m.group(2)} x {m.group(3)})", hit[1])
        if o:
            out.append(o)
    return out


def _header(grid):
    n = 0
    while n < len(grid) and not any(re.fullmatch(r"\d+(?:\.\d+)?", c.strip()) for c in grid[n][1:]):
        n += 1
    return grid[:n]


def etb(paths, _table) -> list[dict]:
    out = []
    for p in paths:
        for ti, g in enumerate(html_tables(p)):
            hdr = _header(g)
            if len(g) < 4 or not hdr:
                continue
            first = hdr[-1][0]
            wcol = find_col(hdr, "weight")
            tcol = find_col(hdr, "thickness")
            if wcol is None:
                continue
            for r_i, row in enumerate(g[len(hdr):], start=len(hdr)):
                if row and row[0] == first:  # a header cell spanning into the data rows shifts them by one
                    row = row[1:]
                if wcol >= len(row):
                    continue
                if p.name.startswith("etb-l"):
                    if tcol is None or tcol >= len(row):
                        continue
                    text = f"L {row[0]} x {row[tcol]}"
                else:
                    text = row[0].replace("×", " x ")
                d = us_designation(text)
                o = d and observation("etb", d[0], d[1], row[wcol], "lb/ft", f"{p.name} table {ti} row {r_i}")
                if o:
                    out.append(o)
    return out


READERS = {"aisc": aisc, "am": am, "etb": etb}


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    files = checked_files(HERE / "sources.json", argv[1])
    table = aisc_tables(files["aisc"][0])
    obs = []
    for sid, paths in files.items():
        got = READERS[sid](paths, table)
        print(f"{sid}: {len(got)} observations")
        obs += got
    write_obs(argv[2], obs)
    print(f"wrote {len(obs)} observations -> {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
