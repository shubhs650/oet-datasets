#!/usr/bin/env python3
"""Extract Indian Standard section masses (kg/m) from the text layers of two scanned documents.

Usage:  python -I scripts/section.is/extract.py <sources-dir> scripts/section.is/input/observations.csv

Sources (scripts/section.is/sources.json): IS 808:1989 (the standard) and SP 6(1):1964 (ISI handbook,
tables of the previous edition). Both are scans published by Public.Resource.Org with an OCR text
layer; that layer is read with pdfplumber, and common OCR confusions in numbers are repaired by rule
(I/l -> 1, O -> 0, S -> 5, apostrophes and other marks -> decimal point). A mass is accepted from a
line only when it agrees with the section area printed beside it (mass = 0.785 x area, the standard's
7850 kg/m3 basis), and, for angles, with the leg and thickness (area ~ t (A + B - t)). Misread lines
fail those checks and are dropped; generate.py then keeps only masses both documents agree on.
Nothing is typed by hand. Needs pdfplumber.
"""
from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from sections import is_designation, observation  # noqa: E402
from sectionsrc import checked_files, pdf_lines, write_obs  # noqa: E402

# 0-based page ranges of the section tables.
IS808_BEAMS = range(7, 12)      # Tables 2.1-4.x: MB, JB, LB, WB, SC, HB, MC, JC, LC, MCP
IS808_ANGLES = range(12, 19)    # Tables 5.x equal, 6.x unequal
SP6_BEAMS = range(14, 20)       # Tables I (beams) and II (channels)
SP6_ANGLES = range(20, 28)      # Tables III (equal) and IV (unequal)

_MARKS = "’‘'`´·:*,~\"°"
_DIGITLIKE = str.maketrans({"I": "1", "l": "1", "|": "1", "!": "1", "i": "1", "O": "0", "o": "0",
                            "S": "5", "s": "5"})


def ocr_num(tok: str) -> str | None:
    """'31’1' -> '31.1', 'II’8' -> '11.8', 'IO*21' -> '10.21', '3-o' -> '3.0'; None if not a number."""
    t = tok.strip().rstrip(".,;)")
    if not t or not re.search(r"\d", t):
        return None
    t = t.translate(_DIGITLIKE)
    t = re.sub(r"(?<=\d)[" + re.escape(_MARKS) + r"\-](?=\d)", ".", t)
    return t if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


def _join_split_numbers(line: str) -> str:
    # 'I .45' -> 'I.45', '4. I' -> '4.I', '1 077' stays (thousands are not masses here)
    line = re.sub(r"(?<=[\dIl])\s+(?=[.’‘'·]\d)", "", line)
    return re.sub(r"(?<=\d[.’‘'·])\s+(?=[\dIlO]\b)", "", line)


def _nums(tokens):
    return [ocr_num(t) for t in tokens]


def mass_area(tokens: list[str], start: int = 0, span: int = 5, tol: float = 0.015):
    """First adjacent pair (mass, area) or (area, mass) among tokens[start:start+span] with
    mass = 0.785 x area within tol (plus rounding of a 2-3 significant figure mass). Returns
    (mass text, area text, index of the later of the two) or None."""
    nums = _nums(tokens)
    for i in range(start, min(len(tokens) - 1, start + span)):
        a, b = nums[i], nums[i + 1]
        if a is None or b is None:
            continue
        for m, ar in ((a, b), (b, a)):
            mv, av = float(m), float(ar)
            if mv > 0 and av > 0 and abs(mv - 0.785 * av) <= tol * mv + 0.05:
                return m, ar, i + 1
    return None


_BEAM = re.compile(r"^(?:[I1lL]S|I5|1S)?\s*(MCP|MB|MC|JB|LB|WB|SC|HB|JC|LC)\s*([0-9IlOS]{2,3})(\*?)\s+(.*)$", re.I)


def beams(source: str, path, pages) -> list[dict]:
    out = []
    for page, line in pdf_lines(path, pages):
        line = _join_split_numbers(line)
        m = _BEAM.match(line)
        if not m or m.group(3):  # '*' marks RSJ / special variants
            continue
        size = ocr_num(m.group(2))
        d = size and is_designation(f"{m.group(1).upper()} {size}")
        hit = d and mass_area(m.group(4).split(), 0, 2)
        if not hit:
            continue
        o = observation(source, d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


_LEGS = re.compile(r"(\d{2,3}|[0-9IlOSo]{2,3})\s*[xX~×]\s*(\d{2,3}|[0-9IlOSo]{2,3})")


def _legs(text: str):
    m = _LEGS.search(text)
    if not m:
        return None
    a, b = ocr_num(m.group(1)), ocr_num(m.group(2))
    return (a, b) if a and b else None


def _angle_ok(a: str, b: str, t: str, area: str) -> bool:
    """Gross area of an L section is t (A + B - t) mm2 plus small root/toe fillet terms (a few %)."""
    try:
        A, B, T, ar = float(a), float(b), float(t), float(area) * 100.0
    except ValueError:
        return False
    if not (2 <= T <= 40 and T < min(A, B) / 2):
        return False
    return abs(ar - T * (A + B - T)) <= 0.06 * ar


def _thickness_label(t: str) -> str:
    v = float(t)
    return str(int(v)) if v == int(v) else str(v)


def angles_is808(path) -> list[dict]:
    """IS 808 rows: 'L 2020x 3 0.9 1.12 20x20 3.0 ...' then 'x4 I.1 1.45 4.0 ...' (mass, area, [AxB], t)."""
    out, legs = [], None
    for page, line in pdf_lines(path, IS808_ANGLES):
        line = _join_split_numbers(line)
        toks = line.split()
        if not toks:
            continue
        if re.match(r"^\W*L\b", line):
            hit = mass_area(toks, 1, 4)
            if not hit:
                continue
            rest = " ".join(toks[hit[2] + 1:])
            m = _LEGS.match(rest)
            legs = _legs(rest[:m.end()]) if m else None
            if not legs:
                continue
            after = rest[m.end():].split()
            t_tok = after[0] if after else None
        elif re.match(r"^[xX]\s*\S", line) and legs:
            hit = mass_area(toks, 1, 3)
            if not hit or hit[2] + 1 >= len(toks):
                continue
            t_tok = toks[hit[2] + 1]
        else:
            continue
        t = ocr_num(t_tok or "")
        if not t or not _angle_ok(legs[0], legs[1], t, hit[1]):
            continue
        d = is_designation(f"ISA {legs[0]}X{legs[1]}X{_thickness_label(t)}")
        o = d and observation("is808", d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


def angles_sp6(path) -> list[dict]:
    """SP 6(1) rows: 'ISA 5050 50x 50 3.0 2.95 2.3 ...' then '4.0 3.88 3.0 ...' (t, area, mass)."""
    out, legs = [], None
    for page, line in pdf_lines(path, SP6_ANGLES):
        line = _join_split_numbers(line)
        if re.match(r"^\W*[I1l!]?\s*SA\b", line):
            after = re.sub(r"^\W*[I1l!]?\s*SA\s*\S+\s*", "", line)
            lg = _legs(after)
            if not lg:
                legs = None
                continue
            legs = lg
            body = _LEGS.sub("", after, count=1).split()
        elif legs and re.match(r"^[0-9IlO][0-9IlO]?[.\-,][0-9oO]\s", line):
            body = line.split()
        else:
            continue
        if len(body) < 3:
            continue
        t, hit = ocr_num(body[0]), mass_area(body, 1, 1)
        if not t or not hit or not _angle_ok(legs[0], legs[1], t, hit[1]):
            continue
        d = is_designation(f"ISA {legs[0]}X{legs[1]}X{_thickness_label(t)}")
        o = d and observation("sp6", d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    files = checked_files(HERE / "sources.json", argv[1])
    is808, sp6 = files["is808"][0], files["sp6"][0]
    obs = beams("is808", is808, IS808_BEAMS) + angles_is808(is808)
    print(f"is808: {len(obs)} observations")
    more = beams("sp6", sp6, SP6_BEAMS) + angles_sp6(sp6)
    print(f"sp6: {len(more)} observations")
    write_obs(argv[2], obs + more)
    print(f"wrote {len(obs) + len(more)} observations -> {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
