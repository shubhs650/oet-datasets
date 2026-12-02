#!/usr/bin/env python3
"""Read the IS 803:1976 tank rules and Table 7 (section modulus of wind girders) from three readings of the
scan, into input/observations.csv.

Usage:  python -I scripts/tank.is803/extract.py <sources-dir> scripts/tank.is803/input/observations.csv

Readings (sources.json): 1 = the scan's own text layer (pdfplumber, cropped at the spread's gutter, needs
<sources-dir>/is.803.1976.pdf); 2 and 3 = committed OCR lines made by ocr.py (input/is803-ocr*.txt). Every
reading is parsed by the same code; generate.py decides what is kept (consensus). Observation columns:
reading, page (0-based), what (rule | table | caption), key, field, value, srcText. A rule that matches in
no reading fails loudly.

Normalisation before matching: middle dot -> '.', multiplication sign -> 'x', 'rn' -> 'm', and inside
tokens that hold a digit: O/o -> 0, I/l -> 1 (OCR letter-for-digit swaps such as 'IO.0', '1OO').
Table 7 numbers are printed with one decimal place, so a value is its digits / 10: this reads '2960'
(296.0 with the point lost), '67-5', '224. 1' and '1 053.8' alike.
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = ["reading", "page", "what", "key", "field", "value", "srcText"]
PAGES = (29, 33, 34, 35, 36, 37, 38, 40, 43, 46)
TABLE_PAGES = {35: "A", 36: "B", 37: "D", 38: "F"}  # first detail on each Table 7 page (B -> C and D -> E split)


def gutter(page) -> float:
    """x / width of the gap between a spread's left page and the next page's cut-off first column, from the
    text layer: the widest run of x with no word (words in the top 90 % of the page) between 50 % and 90 %
    of the width, if at least 20 pt wide; 1.0 (whole page) otherwise."""
    w = float(page.width)
    cov = [0] * (int(w) + 2)
    for word in page.extract_words():
        if word["bottom"] > page.height * 0.9:
            continue
        for x in range(int(word["x0"]), int(word["x1"]) + 1):
            cov[min(x, int(w))] += 1
    best, best_mid, start = 0, None, None
    for x in range(int(w * 0.5), int(w * 0.9) + 1):
        if cov[x] == 0 and start is None:
            start = x
        if cov[x] > 0 and start is not None:
            if x - start > best:
                best, best_mid = x - start, (start + x) / 2
            start = None
    return round(best_mid / w, 4) if best_mid is not None and best >= 20 else 1.0


# ── normalisation ───────────────────────────────────────────────────────────────────────────────────

_SWAP = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"})


def norm(line: str) -> str:
    s = line.replace("·", ".").replace("×", "x").replace("—", "-").replace("–", "-")
    s = re.sub(r"(?<=\d)\s*rn\b", " m", s)
    s = re.sub(r"\brn\b", "m", s)
    out = []
    for tok in s.split():
        if re.search(r"\d", tok) and re.fullmatch(r"[\dOoIl.,~xX\-=:]+", tok):
            tok = tok.translate(_SWAP)
        out.append(tok)
    return " ".join(out)


ANGLE = re.compile(r"(\d{2,3})\s*[xX~]\s*(\d{2,3})\s*[xX~]\s*(\d{1,2})(?!\d)")


def angle(text: str) -> tuple[int, int, int] | None:
    m = ANGLE.search(text)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def section(a: tuple[int, int, int]) -> str:
    """IS 808 label as used by section.is: 'ISA 65X65X6'."""
    return f"ISA {a[0]}X{a[1]}X{a[2]}"


# ── rules ───────────────────────────────────────────────────────────────────────────────────────────
# (key, page, pattern on the page text (lines joined by spaces, normalised), field -> value(match))

RULES = [
    ("WIND GIRDER Z COEFFICIENT", 33, r"[Z<5]\s*=\s*0\s*\.\s*(\d{3})\s*D\s*2\s*H",
     {"value": lambda m: float("0." + m.group(1))}),
    ("WIND GIRDER DESIGN PRESSURE", 34, r"up to\s+(\d)\s?(\d{3})\s*N/m",
     {"value": lambda m: int(m.group(1) + m.group(2))}),
    ("WIND GIRDER SHELL WIDTH", 34, r"distance of\s+(\d+)\s+plate thicknesses",
     {"value": lambda m: int(m.group(1))}),
    ("WIND GIRDER MIN ANGLE", 34, r"built-up stiffening ring,?\s*shall be[.,]?\s*(\d+\s*x\s*\d+\s*x\s*\d+)\s*mm",
     {"section": lambda m: section(angle(m.group(1)))}),
    ("WIND GIRDER MIN PLATE THICKNESS", 34, r"formed or built-up stiffening rings shall be\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("OPEN TOP CURB ANGLE GIRDER DEPTH", 34, r"more than\s+(\d)\s*\.\s*(\d)\s*m below the\s+top of the shell",
     {"value": lambda m: int(m.group(1)) * 1000 + int(m.group(2)) * 100}),
    ("OPEN TOP CURB ANGLE 1", 34,
     r"provided with a\s+(\d+\s*[x~]\s*\d+\s*x\s*\d+)\s*mm top curb\s+angle for\s+(\d+)\s*mm shells",
     {"section": lambda m: section(angle(m.group(1))), "tMaxMm": lambda m: int(m.group(2))}),
    ("OPEN TOP CURB ANGLE 2", 34, r"and with a\s+(\d+\s*x\s*\d+\s*x\s*\d+)\s*mm angle for shell greater\s+than\s+(\d+)\s*mm",
     {"section": lambda m: section(angle(m.group(1))), "tMinMm": lambda m: int(m.group(2))}),
    ("WIND GIRDER WALKWAY WIDTH", 34, r"width not less than\s+(\d)\s*\.\s*(\d)\s*m clear",
     {"value": lambda m: int(m.group(1)) * 1000 + int(m.group(2)) * 100}),
    ("ROOF RAFTER OUTER SPACING", 40, r"in the outer ring,\s*their centres shall\s+not be more than\s+(\d+)\s*m\b",
     {"value": lambda m: int(m.group(1)) * 1000}),
    ("ROOF RAFTER INNER SPACING", 40, r"inner rings shall not be greater than\s+(\d)\s*\.\s*(\d{1,3})\s*m\b",
     {"value": lambda m: round(float(f"{m.group(1)}.{m.group(2)}") * 1000)}),
    # Fig. 9 notes (a drawing page: note text interleaves with layout labels, hence the gaps allowed).
    ("ROOF CENTRE COLUMN ONLY", 43,
     r"(?i)T\w?NKS\s+UP\s*[TI]?[O0]\s*(\d+)\s*m\s+DIA\s+HAVE\s+ONE\b.{0,200}?CENTRE\s+COLUMN\s+ONLY",
     {"dMaxMm": lambda m: int(m.group(1)) * 1000, "value": lambda m: 1}),
    ("ROOF GIRDER LENGTH", 43, r"(?i)GIRDER\s+LENGTHS\s+PREFERABLY\s+(?:\S+\s+){0,3}?BELOW\s+(\d)\s*[.\-]\s*(\d)\s*m",
     {"value": lambda m: int(m.group(1)) * 1000 + int(m.group(2)) * 100}),
    # 'S' for 5 in the decimal ('7.Sm', PP-OCRv3): the only letter read as a digit outside norm().
    ("ROOF RAFTER SPAN", 43,
     r"(?i)RAF[TI]ER\s+LENGTH\s+BETWEEN\s+SUPPOR\w+\s+(?:\S+\s+){0,3}?PREFERABLY\s+BELOW\s+(\d)\s*[.\-]\s*([\dS])\s*[m~]",
     {"value": lambda m: int(m.group(1)) * 1000 + int(m.group(2).replace("S", "5")) * 100}),
    ("GANGWAY WIDTH", 46, r"standard width of such\s+gangways on a tank is\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("HANDRAIL HEIGHT", 46, r"Handrailing of\s+(\d)\s*m height",
     {"value": lambda m: int(m.group(1)) * 1000}),
    ("TOE BOARD HEIGHT", 46, r"toe board not less than\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR INNER HANDRAIL CLEARANCE", 46, r"stringer exceeds\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR WIDTH", 46, r"Standard width of stairs is\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR TREAD WIDTH", 46, r"Standard width of stair treads is\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR MAX ANGLE", 46, r"Maximum angle of stairway with a horizontal line shall be\s+(\d+)",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR RISE", 46, r"uniform throughout the height of the\s+stairway and preferably be\s+(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR HANDRAIL HEIGHT MIN", 46, r"nose of tread shall be\s+(\d+)\s*to\s*(\d+)\s*mm",
     {"value": lambda m: int(m.group(1))}),
    ("STAIR HANDRAIL HEIGHT MAX", 46, r"nose of tread shall be\s+(\d+)\s*to\s*(\d+)\s*mm",
     {"value": lambda m: int(m.group(2))}),
    ("STAIR RAIL POST SPACING", 46, r"along the slope\s+of the railing shall be\s+(\d)\s*\.\s*(\d)\s*m",
     {"value": lambda m: int(m.group(1)) * 1000 + int(m.group(2)) * 100}),
]

CURB_BLOCK = re.compile(r"M\s?inimum\s+siz\w*\s+\w+\s+top\s+curb\s+angle(.*?)(?:[NI]\w{1,3}E\s*-|\s26\s*$)", re.S)


def curb_angles(text: str) -> list[dict] | None:
    """6.3.6.2: four sizes by diameter band. Bounds read as the 'N m diameter' / 'N m and' sequence
    10, 10, 18, 18, 36, 36 (a: <= 10; b: 10-18; c: 18-36; d: > 36)."""
    m = CURB_BLOCK.search(text)
    if not m:
        return None
    block = m.group(1)
    sizes = [angle(s.group(0).replace("~", ".")) for s in re.finditer(
        r"\d{2,3}\s*[xX]\s*\d{2,3}\s*[xX]\s*\d{1,2}(?:[.~]\d)?\s*mm", block)]
    bounds = [int(b) for b in re.findall(r"(\d+)\s*m\s+(?:diameter|and)\b", block)]
    if len(sizes) != 4 or len(bounds) != 6 or bounds[0::2] != bounds[1::2]:
        return None
    limits = [b * 1000 for b in bounds[0::2]] + [None]
    return [{"key": f"TOP CURB ANGLE {i + 1}", "dMaxMm": limits[i], "section": section(sizes[i]),
             "src": block} for i in range(4)]


# ── Table 7 ─────────────────────────────────────────────────────────────────────────────────────────

B_MARK = re.compile(r"\b(?:b\s*[=\-:]*|o\s*[=\-:]+)\s*(?=[\dlIOo])")
B_NUM = re.compile(r"[\dlI][\dlIOo]{2,3}(?![\dlIOo])|[1lI]\s[\dOo]{3}(?![\dOo])")
_B_SWAP = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"})


def b_row(raw: str) -> tuple[int, str] | None:
    """Formed-plate rows 'b= 600 - 1 053.8': (b in mm, the rest). b is 250-1200 in steps of 50 (Table 7);
    'b' read as 'o', and l/I/O for 1/0 in b ('b=lOOO', 'b-l 000') are accepted; anything else is skipped."""
    s = raw.replace("·", ".").replace("—", "-").replace("–", "-")
    m = B_MARK.search(s)
    if not m:
        return None
    n = B_NUM.match(s, m.end())
    if not n:
        return None
    b = int(n.group(0).translate(_B_SWAP).replace(" ", ""))
    if not (250 <= b <= 1200 and b % 50 == 0):
        return None
    return b, s[n.end():]


def z_values(rest: str) -> list[float]:
    """Numbers printed with one decimal: tokens of digits and separators; a lone digit after a token ending
    in a separator is its decimal ('224. 1')."""
    toks = re.findall(r"[\d.,:\-]+", rest)
    merged: list[str] = []
    for t in toks:
        if merged and re.fullmatch(r"\d", t) and re.search(r"[.,:\-]$", merged[-1]):
            merged[-1] += t
        else:
            merged.append(t)
    return [int(re.sub(r"\D", "", t)) / 10 for t in merged if len(re.sub(r"\D", "", t)) >= 2]


def table_rows(page: int, lines: list[str]) -> list[dict]:
    detail = TABLE_PAGES[page]
    out, prev = [], None
    for raw in lines:
        s = norm(raw)
        b = b_row(raw) if page in (37, 38) else None
        if b:
            digits = re.sub(r"\D", "", b[1])
            if len(digits) >= 3:
                out.append({"detail": "E" if page == 37 else "F", "member": f"B {b[0]}",
                            "z5": None, "z6": int(digits) / 10, "src": raw})
            continue
        m = re.search(r"(?:[I1l]?S?[A4.]*\s*)" + ANGLE.pattern, s)
        if not m or not re.search(r"[I1l]\s*S|S\s*[A4]|^\s*\d", s[:m.start() + 4]):
            continue
        a = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if prev is not None and a < prev:
            detail = chr(ord(detail) + 1)
        prev = a
        vals = z_values(s[m.end():])
        if len(vals) == 2:
            out.append({"detail": detail, "member": section(a), "z5": vals[0], "z6": vals[1], "src": raw})
    return out


# The text layer reads the caption "Detail B" as "Detail U".
CAPTION = re.compile(r"Detail\s*([A-FU])\s*[-.]*\s*(Top Angle|Curb Angle|Single Angle|Two Angles|Formed Pla\w*)")


# ── readings ────────────────────────────────────────────────────────────────────────────────────────


def textlayer_pages(pdf_path: pathlib.Path) -> dict[int, list[str]]:
    import pdfplumber  # noqa: PLC0415
    out = {}
    with pdfplumber.open(pdf_path) as pdf:
        for p in PAGES:
            pg = pdf.pages[p]
            crop = pg.crop((0, 0, float(pg.width) * gutter(pg), float(pg.height)))
            out[p] = (crop.extract_text() or "").splitlines()
    return out


def ocr_pages(path: pathlib.Path) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {p: [] for p in PAGES}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        p, text = line.split("\t", 1)
        out[int(p)].append(text)
    return out


def observe(reading: str, pages: dict[int, list[str]]) -> list[dict]:
    obs = []

    def add(page, what, key, field, value, src):
        obs.append({"reading": reading, "page": page, "what": what, "key": key, "field": field,
                    "value": "" if value is None else str(value), "srcText": " ".join(src.split())[:300]})

    joined = {p: norm(" ".join(ls)) for p, ls in pages.items()}
    for key, page, pat, fields in RULES:
        m = re.search(pat, joined[page])
        if m:
            for f, fn in fields.items():
                add(page, "rule", key, f, fn(m), m.group(0))
    for r in curb_angles(joined[29]) or []:
        add(29, "rule", r["key"], "dMaxMm", r["dMaxMm"], r["src"])
        add(29, "rule", r["key"], "section", r["section"], r["src"])
    for page in TABLE_PAGES:
        for r in table_rows(page, pages[page]):
            key = f"{r['detail']} {r['member']}"
            for f in ("z5", "z6"):
                if r[f] is not None:
                    add(page, "table", key, f, r[f], r["src"])
        for c in CAPTION.finditer(" ".join(pages[page])):
            add(page, "caption", "B" if c.group(1) == "U" else c.group(1), "name", re.sub(r"PLA\w*", "PLATE", c.group(2).upper()), c.group(0))
    return obs


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(src_dir: pathlib.Path, cfg: dict) -> list[dict]:
    obs = []
    for s in cfg["sources"]:
        if s["files"]:
            f = s["files"][0]
            p = src_dir / f["file"]
            if sha(p) != f["sha256"]:
                raise SystemExit(f"{p.name}: sha256 differs from sources.json")
            pages = textlayer_pages(p)
        else:
            p = HERE / s["input"]
            if sha(p) != s["inputSha256"]:
                raise SystemExit(f"{s['input']}: sha256 differs from sources.json")
            pages = ocr_pages(p)
        obs += observe(s["reading"], pages)
    for key, *_ in RULES:
        if not any(o["key"] == key for o in obs):
            raise SystemExit(f"rule {key!r} matched in no reading")
    return obs


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    obs = extract(pathlib.Path(argv[1]), cfg)
    with open(argv[2], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(obs)
    print(f"wrote {len(obs)} observations -> {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
