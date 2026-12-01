#!/usr/bin/env python3
"""Extract flange weight observations from the pinned Texas Flange sources.

Usage:  python -I scripts/flange.texasflange/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/flange.texasflange/sources.json (download them
once; see SOURCE.md). Every file's sha256 is checked before parsing.

Output: one row per (source, standard, class, NPS, flange type) weight cell, with the text as
printed. Unreadable cells are written with an empty value so REVIEW.md can show them. No
consensus is applied here; generate.py does that. Nothing is typed by hand.

Catalogue sections read (Product Catalog ver 5.1):
  pp. 10-12  ANSI B16.5 1/2-24 approximate weight list (lb): SO, TH, SW, LJ, BL, WN by class
  pp. 17-27  B16.47 Series A / Series B weld neck & blind (scanned pages; the PDF's own text layer)
  pp. 56-62  Standard connection (long weld neck) specifications: LWN base weight, base length, lb/in
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

import pdfplumber

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
from flangenorm import assign_series_nps, catalogue_nps, weight_value  # noqa: E402
from htmltables import read_tables, sha256_file  # noqa: E402
from pipenorm import nps_label  # noqa: E402

FIELDS = ["source", "standard", "cls", "nps", "type", "value", "unit", "text", "lengthIn", "perInLb", "where"]

B165_TYPES = ["SO", "TH", "SW", "LJ", "BL", "WN"]  # column order on pp. 10-12 and on wermac
B165_HEAD = ["Slip On", "Threaded", "Socket Weld", "Lap Joint", "Blind", "Weld Neck"]


def _obs(source, standard, cls, nps, typ, text, where, unit="lb", length_in="", per_in=""):
    v = weight_value(text)
    return {"source": source, "standard": standard, "cls": str(cls), "nps": nps_label(nps), "type": typ,
            "value": "" if v is None else f"{v:g}", "unit": unit, "text": text,
            "lengthIn": length_in, "perInLb": per_in, "where": where}


# ---------------------------------------------------------------- catalogue pp. 10-12 (B16.5)
def catalogue_b165(pdf) -> list[dict]:
    """Rows read '<NPS> v v v v v v' with a class label ('150 lb') on one row of each block;
    Class 2500 prints '….' for slip-on and socket weld. A block starts at NPS 1/2."""
    out = []
    for pno, nblocks in ((10, 2), (11, 2), (12, 3)):
        text = pdf.pages[pno - 1].extract_text()
        head = " ".join(text.splitlines()[:6])
        assert all(h in head for h in B165_HEAD), f"p.{pno}: weight-list header not found"
        blocks: list[list[tuple[str, list[str]]]] = []
        labels: list[list[str]] = []
        for ln in text.splitlines():
            m = re.fullmatch(r"(?:(\d+) lb )?(\S+)((?: (?:\d+(?:\.\d+)?|….)){6})", ln.strip())
            lab = re.fullmatch(r"(\d+) lb", ln.strip())
            if lab:  # Class 2500 prints its label on a line of its own
                labels[-1].append(lab.group(1))
                continue
            if not m or catalogue_nps(m.group(2)) is None:
                continue
            nps = catalogue_nps(m.group(2))
            if nps == catalogue_nps("½"):
                blocks.append([])
                labels.append([])
            blocks[-1].append((m.group(2), m.group(3).split()))
            if m.group(1):
                labels[-1].append(m.group(1))
        assert len(blocks) == nblocks, f"p.{pno}: expected {nblocks} class blocks, found {len(blocks)}"
        for rows, lab in zip(blocks, labels):
            assert len(lab) == 1, f"p.{pno}: class label {lab}"
            cls = int(lab[0])
            for nps_text, vals in rows:
                for typ, t in zip(B165_TYPES, vals):
                    if t == "….":
                        continue
                    out.append(_obs("tf-catalogue", "B16.5", cls, catalogue_nps(nps_text), typ, t,
                                    f"catalogue p.{pno}"))
    return out


# ---------------------------------------------------------------- catalogue pp. 17-27 (B16.47)
def _lines(page):
    words = sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"]))
    out: list[list] = []
    for w in words:
        c = (w["top"] + w["bottom"]) / 2
        if out and abs(out[-1][0] - c) < 4:
            out[-1][1].append(w)
        else:
            out.append([c, [w]])
    return [sorted(ws, key=lambda w: w["x0"]) for _, ws in out]


_NUMLIKE = re.compile(r"[\d.,:;%?=«Â\-]+|\S*\d\S*")


def catalogue_b1647(pdf) -> list[dict]:
    """The B16.47 pages are scans with an embedded OCR text layer. A data row is a line whose
    first word sits in the NPS column and that has at least six number-like words. Columns are
    found by clustering word centres; the two right-most columns are the weld neck and blind
    weights (page header 'Weight: Weld Neck, Blind'). A cell is read only when exactly one word
    sits in it; its text must then be a clean number, else the observation is left empty."""
    out = []
    for pno in range(17, 28):
        page = pdf.pages[pno - 1]
        title = page.extract_text().splitlines()[0]
        m = re.fullmatch(r"B16\.47 Series ([AB]) Class (\d+) Weld Neck & Blind", title.strip())
        assert m, f"p.{pno}: unexpected title {title!r}"
        series, cls = m.group(1), int(m.group(2))
        data = [ws for ws in _lines(page)
                if ws[0]["x0"] < 70 and sum(1 for w in ws if any(ch.isdigit() for ch in w["text"])) >= 6]
        xs = sorted((w["x0"] + w["x1"]) / 2 for ws in data for w in ws)
        clusters = [[xs[0]]]
        for x in xs[1:]:
            (clusters.append([x]) if x - clusters[-1][-1] > 8 else clusters[-1].append(x))
        clusters = [c for c in clusters if len(c) >= len(data) // 2]
        centres = [sum(c) / len(c) for c in clusters]
        nps_c, wn_c, bl_c = centres[0], centres[-2], centres[-1]

        def cell(ws, cx):
            hit = [w for w in ws if abs((w["x0"] + w["x1"]) / 2 - cx) < 9]
            return hit[0]["text"] if len(hit) == 1 else "|".join(w["text"] for w in hit)

        anchors = []
        for ws in data:
            v = catalogue_nps(cell(ws, nps_c))
            anchors.append(int(v) if v is not None and v.denominator == 1 and 26 <= v <= 60 else None)
        sizes = assign_series_nps(anchors)
        suffix = "" if series == "A" else "-B"
        std = f"B16.47{series}"
        for nps, ws in zip(sizes, data):
            for typ, cx in (("WN", wn_c), ("BL", bl_c)):
                out.append(_obs("tf-catalogue", std, cls, nps, typ + suffix, cell(ws, cx),
                                f"catalogue p.{pno} (scan text layer)"))
    return out


# ---------------------------------------------------------------- catalogue pp. 56-62 (LWN)
_NPS_RE = r"(\d+ \d+/\d+|\d+/\d+|\d+)"


def catalogue_lwn(pdf) -> list[dict]:
    """Rows read '<NPS> <bore> ... <LWN base> <per 1"> <HB base> <per 1"> <E base> <per 1"> <L>'.
    Only the long weld neck (LWN) weights are taken; HB and E barrels are not used by Tonnage."""
    out = []
    for pno in range(56, 63):
        text = pdf.pages[pno - 1].extract_text()
        cls = int(re.match(r"Class (\d+) Standard Connection Specifications", text).group(1))
        assert "LWN HB E Base" in text and "Base Per 1\" Base Per 1\" Base Per 1\" L" in text, f"p.{pno}: header"
        for ln in text.splitlines():
            m = re.match(_NPS_RE + r" \d*\.\d+ ", ln)
            if not m:
                continue
            base, per, _hb, _hbp, _e, _ep, length = ln.split()[-7:]
            out.append(_obs("tf-catalogue", "B16.5", cls, catalogue_nps(m.group(1)), "LWN", base,
                            f"catalogue p.{pno}", length_in=length, per_in=per))
    return out


# ---------------------------------------------------------------- website tables
def _numeric(c: str) -> bool:
    return weight_value(c) is not None


def website_b1647(path: pathlib.Path, series: str, cls: int) -> list[dict]:
    """Header row 'Nom Size, OD, ..., # of Holes, Weld Neck, Blind'. Some rows carry a stray empty
    cell, so the weights are the last two non-empty cells of a row with all 13 numeric cells."""
    g = read_tables(path.read_text(encoding="utf-8"))[0]
    hdr = next(r for r in g if r and r[0].strip() == "Nom Size")
    assert hdr[-2:] == ["Weld Neck", "Blind"] or hdr[-3:-1] == ["Weld Neck", "Blind"], hdr
    out = []
    suffix = "" if series == "A" else "-B"
    for r in g:
        nps = catalogue_nps(r[0]) if r else None
        if nps is None:
            continue
        vals = [c.strip() for c in r[1:] if c.strip() and _numeric(c)]
        wn, bl = (vals[-2], vals[-1]) if len(vals) >= 12 else ("", "")
        for typ, t in (("WN", wn), ("BL", bl)):
            out.append(_obs("tf-website", f"B16.47{series}", cls, nps, typ + suffix, t, path.name))
    return out


def website_lwn(path: pathlib.Path, cls: int) -> list[dict]:
    g = read_tables(path.read_text(encoding="utf-8"))[0]
    sub = next(r for r in g if r and "Base" in r and "Per 1″" in r)
    i = sub.index("Base")  # first 'Base' = LWN base weight, next column = per inch; last column = L
    assert sub[-1] == "L", sub
    out = []
    for r in g:
        nps = catalogue_nps(r[0]) if r and r[0].strip() else None
        if nps is None:
            continue
        out.append(_obs("tf-website", "B16.5", cls, nps, "LWN", r[i].strip(), path.name,
                        length_in=r[-1].strip(), per_in=r[i + 1].strip()))
    return out


def wermac_b165(path: pathlib.Path) -> list[dict]:
    """One table: a 'Class N' row, a header 'NPS, Slip On, Thd, Socket Weld, Lap Joint, Blind,
    Weld Neck', then NPS rows in kg. '...' marks sizes not made."""
    out, cls = [], None
    for g in read_tables(path.read_text(encoding="utf-8")):
        for r in g:
            if r and re.fullmatch(r"Class \d+", r[0].strip()):
                cls = int(r[0].split()[1])
                continue
            if r and r[0] == "NPS":
                assert r[1:] == ["Slip On", "Thd", "Socket Weld", "Lap Joint", "Blind", "Weld Neck"], r
                continue
            nps = catalogue_nps(r[0]) if r else None
            if nps is None or cls is None or len(r) != 7:
                continue
            for typ, t in zip(B165_TYPES, r[1:]):
                if t.strip() in ("...", "…", ""):
                    continue
                out.append(_obs("wermac", "B16.5", cls, nps, typ, t.strip(), path.name, unit="kg"))
    return out


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    src, dest = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    meta = json.loads((HERE / "sources.json").read_text())
    for s in meta["sources"]:
        got = sha256_file(src / s["file"])
        if got != s["sha256"]:
            sys.exit(f"{s['file']}: sha256 {got} does not match sources.json")
    obs = []
    with pdfplumber.open(src / "tf-catalog-v5.1.pdf") as pdf:
        obs += catalogue_b165(pdf) + catalogue_b1647(pdf) + catalogue_lwn(pdf)
    for s in meta["sources"]:
        f = src / s["file"]
        m = re.fullmatch(r"tf-web-class-(\d+)-ser-([ab])\.html", s["file"])
        if m:
            obs += website_b1647(f, m.group(2).upper(), int(m.group(1)))
        m = re.fullmatch(r"tf-web-class-(\d+)-lwn\.html", s["file"])
        if m:
            obs += website_lwn(f, int(m.group(1)))
    obs += wermac_b165(src / "wermac-weightchart-b16.5.html")
    with dest.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(obs)
    by = {}
    for o in obs:
        by[o["source"]] = by.get(o["source"], 0) + 1
    print(f"{len(obs)} observations -> {dest} ({', '.join(f'{k}: {v}' for k, v in by.items())}); "
          f"{sum(1 for o in obs if not o['value'])} unreadable cells")


if __name__ == "__main__":
    main(sys.argv)
