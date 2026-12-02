#!/usr/bin/env python3
"""Capture every ladder and cage number the pinned sources print, into input/observations.csv.

Usage:  python -I scripts/preset.ladder/extract.py <sources-dir> scripts/preset.ladder/input/observations.csv

Reads the snapshots listed in sources.json (refuses a file whose sha256 differs):
- cotterman: flier FL-223 table rows '<L>' <rungs> F<n>S <lb> F<n>SC M<n>SC <lb> ...' (Series F ladder
  without and with cage, length top-to-bottom rung in ft) and '<ft>'<in>" C<nnn> <lb>' (Series C cages).
- triarc: spec sheet member sizes (side rail flat bar, rung diameter, rung spacing, ladder width) and, per
  product page, 'Shipping Weight <lb> lb.' and 'Top Step Height <ft> Feet' for WLFS (no cage) and WLFC
  (with cage) models.
- ufgs-05-51-33: stringer flat and rung rod sizes and maximum rung spacing for vertical ladders.
Each observation: source, file, model, item, quantity, value, unit, srcText. A pattern that stops matching
fails loudly. Nothing is computed here; generate.py does the arithmetic.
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
FIELDS = ["source", "file", "model", "item", "quantity", "value", "unit", "srcText"]


def frac(text: str) -> float:
    """'2 - 1/2' -> 2.5, '3/8' -> 0.375, '2 1/2' -> 2.5, '18' -> 18."""
    text = text.replace("-", " ").strip()
    total = 0.0
    for part in text.split():
        if "/" in part:
            a, b = part.split("/")
            total += int(a) / int(b)
        else:
            total += float(part)
    return total


def pdf_text(path: pathlib.Path) -> list[str]:
    import pdfplumber  # noqa: PLC0415
    with pdfplumber.open(path) as pdf:
        return [pg.extract_text() or "" for pg in pdf.pages]


def html_text(path: pathlib.Path) -> str:
    t = path.read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def _o(source, file, model, item, quantity, value, unit, text):
    return {"source": source, "file": file, "model": model, "item": item, "quantity": quantity,
            "value": f"{value:g}" if isinstance(value, float) else str(value), "unit": unit,
            "srcText": " ".join(text.split())}


# ── cotterman ───────────────────────────────────────────────────────────────────────────────────────

F_ROW = re.compile(r"^(\d+)['’] (\d+) F(\d+)S (\d+) (?:F\d+SC M\d+SC (\d+)|- - -) ", re.M)
C_ROW = re.compile(r"(\d+)['’](\d+)[\"”] (C\d{3}) (\d+)")


def cotterman(pages: list[str], file: str) -> list[dict]:
    out, text = [], "\n".join(pages)
    rows = F_ROW.findall(text)
    if len(rows) < 40:
        raise SystemExit(f"cotterman: expected the Series F table (47 rows), matched {len(rows)}")
    for length, rungs, n, lb, lb_cage in rows:
        if int(rungs) != int(length) + 1 or n != rungs:
            raise SystemExit(f"cotterman: row {length}' has {rungs} rungs / model F{n}S")
        src = f"{length}' {rungs} F{n}S {lb}" + (f" F{n}SC M{n}SC {lb_cage}" if lb_cage else "")
        out.append(_o("cotterman", file, f"F{n}S", "ladder", "lengthFt", int(length), "ft", src))
        out.append(_o("cotterman", file, f"F{n}S", "ladder", "shippingLb", int(lb), "lb", src))
        if lb_cage:
            out.append(_o("cotterman", file, f"F{n}SC", "ladder+cage", "lengthFt", int(length), "ft", src))
            out.append(_o("cotterman", file, f"F{n}SC", "ladder+cage", "shippingLb", int(lb_cage), "lb", src))
    seen: dict[str, tuple] = {}
    for ft, inch, model, lb in C_ROW.findall(text):
        if model in seen:
            if seen[model] != (ft, inch, lb):
                raise SystemExit(f"cotterman: {model} printed twice with different values")
            continue
        seen[model] = (ft, inch, lb)
        src = f"{ft}'{inch}\" {model} {lb}"
        out.append(_o("cotterman", file, model, "cage", "lengthFt", int(ft) + int(inch) / 12, "ft", src))
        out.append(_o("cotterman", file, model, "cage", "shippingLb", int(lb), "lb", src))
    if len(seen) < 15:
        raise SystemExit(f"cotterman: expected the Series C table (21 rows), matched {len(seen)}")
    return out


# ── triarc ──────────────────────────────────────────────────────────────────────────────────────────

TRIARC_SPEC = [
    ("railWidthIn", r"Side rail (\d+ - \d+/\d+)” x (\d+/\d+)” flat bar", 1),
    ("railThicknessIn", r"Side rail (\d+ - \d+/\d+)” x (\d+/\d+)” flat bar", 2),
    ("rungDiaIn", r"Solid round (\d+/\d+)” rungs", 1),
    ("rungSpacingIn", r"(\d+)” spacing between rungs", 1),
    ("ladderWidthIn", r"(\d+)” ladder width", 1),
]
PAGE_MODEL = re.compile(r"MFR #: (WLF[SC]\d{4})-Y")
PAGE_WEIGHT = re.compile(r"Shipping Weight ([\d,]+) lb\.")
PAGE_HEIGHT = re.compile(r"Top Step Height (\d+) Feet")


def triarc_spec(pages: list[str], file: str) -> list[dict]:
    text = " ".join(" ".join(pages).split())
    out = []
    for q, pat, g in TRIARC_SPEC:
        m = re.findall(pat, text)
        if len(m) != 1:
            raise SystemExit(f"triarc spec sheet: {q} pattern matched {len(m)} times")
        mm = re.search(pat, text)
        out.append(_o("triarc", file, "spec", "members", q, frac(mm.group(g)), "in", mm.group(0)))
    return out


def triarc_page(text: str, file: str) -> list[dict]:
    model, w, h = PAGE_MODEL.search(text), PAGE_WEIGHT.search(text), PAGE_HEIGHT.search(text)
    if not (model and w and h):
        raise SystemExit(f"{file}: model, shipping weight or top step height not found")
    item = "ladder+cage" if model.group(1).startswith("WLFC") else "ladder"
    src = f"MFR #: {model.group(1)}-Y; {w.group(0)}; {h.group(0)}"
    return [_o("triarc", file, model.group(1), item, "lengthFt", int(h.group(1)), "ft", src),
            _o("triarc", file, model.group(1), item, "shippingLb", int(w.group(1).replace(",", "")), "lb", src)]


# ── ufgs ────────────────────────────────────────────────────────────────────────────────────────────

UFGS = [
    ("railWidthIn", r"Use 65 by 10 mm (\d+ \d+/\d+) by (\d+/\d+) inch steel flats for stringers", 1),
    ("railThicknessIn", r"Use 65 by 10 mm (\d+ \d+/\d+) by (\d+/\d+) inch steel flats for stringers", 2),
    ("rungDiaIn", r"20 mm (\d+/\d+) inch diameter steel rods for rungs", 1),
    ("rungSpacingMaxIn", r"spaced no more than 36 cm (\d+) inches apart", 1),
]


def ufgs(pages: list[str], file: str) -> list[dict]:
    text = " ".join(" ".join(pages).split())
    out = []
    for q, pat, g in UFGS:
        m = re.search(pat, text)
        if not m:
            raise SystemExit(f"ufgs: {q} pattern not found")
        out.append(_o("ufgs-05-51-33", file, "spec", "members", q, frac(m.group(g)), "in", m.group(0)))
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
            if s["id"] == "cotterman":
                obs += cotterman(pdf_text(p), f["file"])
            elif s["id"] == "triarc" and f["file"].endswith(".pdf"):
                obs += triarc_spec(pdf_text(p), f["file"])
            elif s["id"] == "triarc":
                obs += triarc_page(html_text(p), f["file"])
            elif s["id"] == "ufgs-05-51-33":
                obs += ufgs(pdf_text(p), f["file"])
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
