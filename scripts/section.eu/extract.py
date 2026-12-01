#!/usr/bin/env python3
"""Extract European section masses (kg/m) from the pinned source files.

Usage:  python -I scripts/section.eu/extract.py <sources-dir> scripts/section.eu/input/observations.csv

<sources-dir> holds the files listed in scripts/section.eu/sources.json (download them once; see
SOURCE.md). Every file's sha256 is checked before parsing. Output: one row per (source, designation)
cell, with the mass exactly as printed. No consensus is applied here; generate.py does that.
Nothing is typed by hand. Needs pdfplumber.
"""
from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from sections import eu_designation, observation  # noqa: E402
from sectionsrc import (  # noqa: E402
    NUM_TOKEN, checked_files, find_col, html_tables, pdf_lines, pick_mass, write_obs,
)

# ArcelorMittal catalogue: European section tables (IPE, HE, UPE, angles) are on pages 55-117 (0-based 54-116).
AM_PAGES = range(54, 117)
AM_DESIG = re.compile(
    r"^(IPE\s+(?:AA|A|O|V)\s+\d+|IPE\s+\d+\s+x\s+\d+|IPE\s+\d+|HE\s+\d+\s+x\s+\d+|HE\s+\d+\s+(?:AA|A|B|M)"
    r"|L\s+\d+\s+x\s+\d+\s+x\s+\d+(?:,\d+)?)\s*(?:[)#▵]\s*)*(?=\s|$)(.*)$")
FOOTNOTE = re.compile(r"^[)#▵]+$")


def am(paths) -> list[dict]:
    out = []
    for page, line in pdf_lines(paths[0], AM_PAGES):
        line = line.replace("#", " # ")
        m = AM_DESIG.match(line)
        if not m:
            continue
        d = eu_designation(m.group(1))
        if not d:
            continue
        toks = [t for t in m.group(2).split() if not FOOTNOTE.match(t)]
        hit = pick_mass(toks)
        if hit is None:
            continue
        o = observation("am", d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


BS_ROW = re.compile(r"^(IPE \d+(?: x \d+)?|HE \d+ (?:AA|A|B|M)|HE \d+ x \d+) (\d+ x \d+ x [\d.]+) ([\d.]+) ")
BS_ANGLE = re.compile(r"^(\d+ x \d+ x [\d.]+) ([\d.]+) (\d+) (\d+) ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) ")


def bs(paths) -> list[dict]:
    out = []
    for p in paths:
        for page, line in pdf_lines(p):
            m = BS_ROW.match(line)
            if m:
                d = eu_designation(m.group(1))
                o = d and observation("bs", d[0], d[1], m.group(3), "kg/m", f"{p.name} page {page + 1}")
                if o:
                    out.append(o)
                continue
            m = BS_ANGLE.match(line)
            if m:  # serial size, mass, h, b, t, r1, r2, area
                d = eu_designation(m.group(1))
                o = d and observation("bs", d[0], d[1], m.group(2), "kg/m", f"{p.name} page {page + 1}", m.group(8))
                if o:
                    out.append(o)
    return out


KOCAER_ROW = re.compile(r"^(UPN \d+) (.*)$")


def kocaer(paths) -> list[dict]:
    out = []
    for page, line in pdf_lines(paths[0]):
        m = KOCAER_ROW.match(line)
        if not m:
            continue
        toks = m.group(2).split()  # G h b tw tf r1 r2 A ...
        if len(toks) < 8 or not NUM_TOKEN.match(toks[0]):
            continue
        d = eu_designation(m.group(1))
        o = d and observation("kocaer", d[0], d[1], toks[0], "kg/m", f"page {page + 1}", toks[7])
        if o:
            out.append(o)
    return out


def _table_obs(source, path, table_i, grid, desig_col, mass_col, area_col=None, hint=None, thick_col=None):
    out = []
    for r_i, row in enumerate(grid):
        if max(desig_col, mass_col) >= len(row):
            continue
        text = row[desig_col]
        if thick_col is not None:
            text = f"{text} x {row[thick_col]}"
        d = eu_designation(text, series_hint=hint)
        if not d:
            continue
        area = row[area_col] if area_col is not None and area_col < len(row) else ""
        o = observation(source, d[0], d[1], row[mass_col], "kg/m", f"{path.name} table {table_i} row {r_i}", area)
        if o:
            out.append(o)
    return out


def _header(grid):
    """Leading rows that hold no number in their second column."""
    n = 0
    while n < len(grid) and (len(grid[n]) < 2 or not NUM_TOKEN.match(grid[n][1].strip())):
        n += 1
    return grid[:n]


def etb(paths) -> list[dict]:
    out = []
    for p in paths:
        for ti, g in enumerate(html_tables(p)):
            hdr = _header(g)
            mass_col = find_col(hdr, "weight") or find_col(hdr, "mass")
            if mass_col is None or len(g) < 4:
                continue
            area_col = find_col(hdr, "sectional area")
            if p.name.startswith("etb-he"):
                out += _table_obs("etb", p, ti, g, 0, mass_col, area_col, hint="HE")
            else:  # angles: size column + thickness column
                thick = find_col(hdr, "thickness")
                out += _table_obs("etb", p, ti, g, 0, mass_col, area_col, thick_col=thick)
    return out


def pm(paths) -> list[dict]:
    out = []
    for p in paths:
        for ti, g in enumerate(html_tables(p)):
            hdr = _header(g)
            mass_col = find_col(hdr, "weight")
            if mass_col is None or len(g) < 4:
                continue
            out += _table_obs("pm", p, ti, g, 0, mass_col, find_col(hdr, "area"))
    return out


def stad(paths) -> list[dict]:
    out = []
    for p in paths:
        for ti, g in enumerate(html_tables(p)):
            hdr = _header(g)
            mass_col = find_col(hdr, "g kg/m")
            if mass_col is None or len(g) < 4:
                continue
            out += _table_obs("stad", p, ti, g, 0, mass_col)
    return out


READERS = {"am": am, "bs": bs, "kocaer": kocaer, "stad": stad, "etb": etb, "pm": pm}


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    files = checked_files(HERE / "sources.json", argv[1])
    obs = []
    for sid, paths in files.items():
        got = READERS[sid](paths)
        print(f"{sid}: {len(got)} observations")
        obs += got
    write_obs(argv[2], obs)
    print(f"wrote {len(obs)} observations -> {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
