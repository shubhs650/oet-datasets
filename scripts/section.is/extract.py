#!/usr/bin/env python3
"""Extract Indian Standard section masses (kg/m) from two readings of the IS 808:1989 scan.

Usage:  python -I scripts/section.is/extract.py <sources-dir> scripts/section.is/input/observations.csv

Readings (scripts/section.is/sources.json):
- is808     the scan's own OCR text layer, read with pdfplumber;
- is808ocr  the same scan re-read by RapidOCR (scripts/section.is/ocr.py, run once; its lines are committed
            as input/is808-ocr.txt, so this script needs only pdfplumber);
- sp6       SP 6(1):1964 (ISI handbook, the previous edition's tables), text layer. Comparison only:
            generate.py does not count it towards a kept value.

Common OCR confusions in numbers are repaired by rule (I/l -> 1, O -> 0, S -> 5, apostrophes and other
marks -> decimal point; a decimal point the OCR dropped from an integer is restored only when exactly one
placement fits the checks below). A mass is accepted from a line only when the section area printed
beside it confirms it (mass = 0.785 x area, the standard's 7850 kg/m3 basis) and it is a plausible mass
for the nominal size; for angles the area must also match the legs and thickness, area ~ t (A + B - t).
Misread lines fail those checks and are dropped; generate.py then keeps only masses both IS 808:1989
readings agree on. Nothing is typed by hand.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from sections import is_designation, observation  # noqa: E402
from htmltables import sha256_file  # noqa: E402
from sectionsrc import checked_files, pdf_lines, write_obs  # noqa: E402

# 0-based page ranges of the section tables.
IS808_BEAMS = range(7, 12)      # Tables 2.1-4.2: MB, JB, LB, WB, SC, HB, MC, JC, LC, MCP
IS808_ANGLES = range(12, 19)    # Tables 5.x equal, 6.x unequal
SP6_BEAMS = range(14, 20)       # Tables I (beams) and II (channels)
SP6_ANGLES = range(20, 28)      # Tables III (equal) and IV (unequal)

_MARKS = "’‘'`´·:*,~\"°"
_DIGITLIKE = str.maketrans({"I": "1", "l": "1", "|": "1", "!": "1", "i": "1", "O": "0", "o": "0",
                            "S": "5", "s": "5"})
# A plausible mass for a nominal size (beam depth or longest angle leg, mm) lies within these multiples
# of it (IS 808 spans about 0.03 to 0.37 kg/m per mm); a dropped or misplaced decimal point is a 10x error.
MASS_PER_SIZE = (0.025, 0.5)


def ocr_num(tok: str) -> str | None:
    """'31’1' -> '31.1', 'II’8' -> '11.8', 'IO*21' -> '10.21', '3-o' -> '3.0', 'IOO' -> '100'; None if not a number."""
    t = tok.strip().rstrip(".,;)").translate(_DIGITLIKE)
    if not re.search(r"\d", t):
        return None
    t = re.sub(r"(?<=\d)[" + re.escape(_MARKS) + r"\-](?=\d)", ".", t)
    return t if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


def num_variants(tok: str) -> list[str]:
    """The number as read and, for a 2-4 digit integer, the readings with a dropped decimal point
    restored ('242' -> '242', '24.2', '2.42'). Callers accept a variant only when checks confirm it."""
    v = ocr_num(tok)
    if v is None:
        return []
    out = [v]
    if "." not in v and 2 <= len(v) <= 4 and not v.startswith("0"):
        out.append(v[:-1] + "." + v[-1])
        if len(v) >= 3:
            out.append(v[:-2] + "." + v[-2:])
    return out


def _join_split_numbers(line: str) -> str:
    # 'I .45' -> 'I.45', '4. I' -> '4.I', '1 077' stays (thousands are not masses here)
    line = re.sub(r"(?<=[\dIl])\s+(?=[.’‘'·]\d)", "", line)
    return re.sub(r"(?<=\d[.’‘'·])\s+(?=[\dIlO]\b)", "", line)


def _printed_mass(m: str) -> bool:
    """IS tables print masses to 2-3 significant figures ('0.9', '24.2', '104'): a bare 1-2 digit integer
    is another column (a thickness) read in the mass's place."""
    return "." in m or len(m) >= 3


def _ratio_ok(m: str, a: str, tol: float) -> bool:
    mv, av = float(m), float(a)
    return mv > 0 and av > 0 and abs(mv - 0.785 * av) <= tol * mv + 0.05


def mass_area(tokens: list[str], start: int = 0, span: int = 5, tol: float = 0.015,
              size: float | None = None, orders: str = "ma"):
    """First adjacent pair among tokens[start:start+span] that reads as (mass, area) ('ma') or
    (area, mass) ('am') with mass = 0.785 x area within tol (plus rounding of a 2-3 significant figure
    mass) and, given the nominal size, a plausible mass. Returns (mass text, area text, index of the later
    token), or None. A pair that fits in more than one way (dropped decimal point) is refused."""
    lo, hi = (MASS_PER_SIZE[0] * size, MASS_PER_SIZE[1] * size) if size else (0.0, float("inf"))
    want = orders.split(",")
    for i in range(start, min(len(tokens) - 1, start + span)):
        hits = set()
        for a in num_variants(tokens[i]):
            for b in num_variants(tokens[i + 1]):
                for order, (m, ar) in (("ma", (a, b)), ("am", (b, a))):
                    if order in want and _printed_mass(m) and _ratio_ok(m, ar, tol) and lo <= float(m) <= hi:
                        hits.add((m, ar))
        if len(hits) == 1:
            m, ar = hits.pop()
            return m, ar, i + 1
        if hits:
            return None
    return None


_BEAM = re.compile(r"^\W*(?:\S{1,2}\s+)?(?:[I1lL]S|I5|1S)?\s*(MCP|MB|MC|JB|LB|WB|SC|HB|HE|JC|LC)\s*([0-9IlOS]{2,3})"
                   r"(\*|’|;)?\s+(.*)$", re.I)


def beams(source: str, lines) -> list[dict]:
    """Rows 'MB 200 24.2 30.8 200 100 ...' (designation, mass, area, depth, ...). A row marked * is a
    heavier rolling of the size above it (IS 808: 'mass should be mentioned while ordering'); so is a
    size printed again. Those are labelled by mass: ISHB 150 @ 30.6. Provisional '(P)' rows are skipped."""
    out, seen = [], set()
    for page, line in lines:
        m = _BEAM.match(_join_split_numbers(line))
        if not m:
            continue
        series = m.group(1).upper().replace("HE", "HB")  # 'HE 200': E for B in the text layer
        size = ocr_num(m.group(2))
        if not size or int(float(size)) % 5:
            continue
        toks = m.group(4).split()
        hit = mass_area(toks, 0, 2, size=float(size), orders="ma")
        if not hit:
            continue
        depth = ocr_num(toks[hit[2] + 1]) if hit[2] + 1 < len(toks) else None
        if depth and float(depth) > 0.6 * float(size) and abs(float(depth) - float(size)) > 0.03 * float(size):
            continue  # the printed depth contradicts the designation: a misread size
        heavier = bool(m.group(3)) or (series, size) in seen
        seen.add((series, size))
        d = is_designation(f"{series} {size}" + (f" @ {hit[0]}" if heavier else ""))
        o = d and observation(source, d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


def _legs_ok(a: str, b: str) -> bool:
    try:
        A, B = float(a), float(b)
    except ValueError:
        return False
    return 20 <= B <= A <= 250 and A % 5 == 0 and B % 5 == 0  # IS legs are whole multiples of 5 mm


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


def angle_tokens(line: str) -> list[str]:
    """Tokens with the 'x' of A x B and of x t split out: 'L 2020x 3' -> L 2020 × 3, 'Xl0' -> × l0."""
    line = _join_split_numbers(line)
    line = re.sub(r"(?:(?<=^)|(?<=[\s0-9IlOo]))\s*[xX×]\s*(?=[0-9IlO])", " × ", line)
    line = re.sub(r"(?<=[0-9])[xX×](?=\s|$)", " × ", line)
    return line.split()


def _prefix(toks: list[str]):
    """Designation column before the mass: (legs or None, thickness token or None, new designation?)."""
    nums = [t for t in toks if t == "×" or ocr_num(t)]
    new = bool(toks) and toks[0] not in nums  # a leading 'L' (OCR: Z, ∟) starts a new designation
    if "×" in nums:
        k = nums.index("×")
        before, after = nums[:k], nums[k + 1:]
        legs = None
        if len(before) == 2:
            legs, new = (ocr_num(before[0]), ocr_num(before[1])), True
        elif len(before) > 2 or (len(before) == 1 and len(ocr_num(before[0])) >= 4):
            new = True  # '2020 ×': legs run together; the A x B column must give them
        t = after[0] if after else (before[0] if len(before) == 1 and len(ocr_num(before[0])) <= 2 else None)
        return legs, t, new
    if len(nums) == 1:
        return None, nums[0], new
    return None, None, new or len(nums) > 1


def angles(source: str, lines) -> list[dict]:
    """IS 808 rows: 'L 20 20 x 3  0.9 1.12  20 x 20  3.0 ...' then 'x 4  1.1 1.45  4.0 ...'
    (designation, mass, area, A x B, t). Legs from the A x B column (else the designation), thickness from
    the designation and the t column: every reading that fits the area geometry must agree."""
    out, legs = [], None
    for page, line in lines:
        toks = angle_tokens(line)
        if len(toks) < 3:
            continue
        hit = None
        for i in range(0, min(7, len(toks) - 1)):
            pre = toks[:i]
            if any(not (t == "×" or ocr_num(t)) for t in pre[1:]):
                break  # words: not a table row
            lg, _, new = _prefix(pre)
            known = lg or (None if new else legs)
            size = max(float(x) for x in known) if known else None
            hit = mass_area(toks, i, 1, size=size, orders="ma")
            if hit:
                break
        if not hit:
            continue
        lg_pre, t_des, new = _prefix(toks[:hit[2] - 1])
        rest = toks[hit[2] + 1:]
        lg_col = None
        if len(rest) >= 3 and rest[1] == "×" and ocr_num(rest[0]) and ocr_num(rest[2]):
            lg_col, rest = (ocr_num(rest[0]), ocr_num(rest[2])), rest[3:]
        t_col = rest[0] if rest else None
        if lg_pre and lg_col and lg_pre != lg_col:
            legs = None
            continue
        if lg_col or lg_pre:
            legs = lg_col or lg_pre
        elif new:
            legs = None
        if not legs or not _legs_ok(*legs):
            continue
        ts = {float(v) for v in (ocr_num(t_des or ""), ocr_num(t_col or "")) if v and _angle_ok(*legs, v, hit[1])}
        if len(ts) != 1:
            continue
        t = _thickness_label(str(ts.pop()))
        d = is_designation(f"ISA {legs[0]}X{legs[1]}X{t}")
        o = d and observation(source, d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


def angles_sp6(lines) -> list[dict]:
    """SP 6(1) rows: 'ISA 5050 50x 50 3.0 2.95 2.3 ...' then '4.0 3.88 3.0 ...' (t, area, mass)."""
    out, legs = [], None
    for page, line in lines:
        line = _join_split_numbers(line)
        if re.match(r"^\W*[I1l!]?\s*SA\b", line):
            after = re.sub(r"^\W*[I1l!]?\s*SA\s*\S+\s*", "", line)
            m = re.search(r"([0-9IlOSo]{2,3})\s*[xX~×]\s*([0-9IlOSo]{2,3})", after)
            lg = m and (ocr_num(m.group(1)), ocr_num(m.group(2)))
            if not lg or not all(lg):
                legs = None
                continue
            legs = lg
            body = (after[:m.start()] + after[m.end():]).split()
        elif legs and re.match(r"^[0-9IlO][0-9IlO]?[.\-,][0-9oO]\s", line):
            body = line.split()
        else:
            continue
        if len(body) < 3 or not _legs_ok(*legs):
            continue
        t = ocr_num(body[0])
        hit = mass_area(body, 1, 1, size=float(legs[0]), orders="am")
        if not t or not hit or not _angle_ok(legs[0], legs[1], t, hit[1]):
            continue
        d = is_designation(f"ISA {legs[0]}X{legs[1]}X{_thickness_label(t)}")
        o = d and observation("sp6", d[0], d[1], hit[0], "kg/m", f"page {page + 1}", hit[1])
        if o:
            out.append(o)
    return out


def committed_lines(path, pages):
    """(page, text) from input/is808-ocr.txt ('page<TAB>text', '#' comment lines)."""
    for raw in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        if raw.startswith("#") or "\t" not in raw:
            continue
        p, text = raw.split("\t", 1)
        if int(p) in pages:
            yield int(p), text


def read_is808(source: str, lines_of) -> list[dict]:
    """lines_of(pages) -> (page, text) iterable for one reading of IS 808:1989."""
    return beams(source, lines_of(IS808_BEAMS)) + angles(source, lines_of(IS808_ANGLES))


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    files = checked_files(HERE / "sources.json", argv[1])
    is808, sp6 = files["is808"][0], files["sp6"][0]
    readings = [("is808", lambda pages: pdf_lines(is808, pages))]
    for src in json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]:
        if src.get("input"):  # an OCR re-read of the is808 scan, committed by ocr.py
            path = HERE / src["input"]
            if sha256_file(path) != src["inputSha256"]:
                raise SystemExit(f"{path}: sha256 differs from sources.json (re-run ocr.py and update it)")
            readings.append((src["id"], lambda pages, path=path: committed_lines(path, pages)))
    obs = []
    for name, lines_of in readings:
        got = read_is808(name, lines_of)
        print(f"{name}: {len(got)} observations")
        obs += got
    got = beams("sp6", pdf_lines(sp6, SP6_BEAMS)) + angles_sp6(pdf_lines(sp6, SP6_ANGLES))
    print(f"sp6 (comparison): {len(got)} observations")
    write_obs(argv[2], obs + got)
    print(f"wrote {len(obs) + len(got)} observations -> {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
