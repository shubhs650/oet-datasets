#!/usr/bin/env python3
"""Build datasets/tubecount.ch330.json from the committed OCR readings of the scanned tube-count table.

Usage:
  python -I scripts/tubecount.ch330/generate.py scripts/tubecount.ch330 datasets/tubecount.ch330.json

Reads (all committed, sha256-pinned in sources.json):
  input/layout.csv             row labels (shell ID, OTL, tube OD, pitch, layout) read by eye from the scan
  input/ppocr-*-{cell,strip}.csv  four machine readings of every table cell (scripts/tubecount.ch330/ocr.py)
Writes the dataset, input/observations.csv (every reading of every count cell and the verdict) and
REVIEW.md (counts left out, and why).

Rules:
- A count is kept where at least two readings print the same whole number and those readings outnumber
  every other value read for the cell. Repairs by rule before comparing: thousands commas, dots and stray
  marks dropped; $ and S -> 5; ! I l | J -> 1; O o -> 0. Anything else that is not all digits is no reading.
- It must also fit the geometry, a check against misread digits: between 40 % and 105 % of the most tubes a
  lattice of that pitch can place with every tube inside the OTL circle (inside the shell circle where the
  OTL is not legible). Every 1-pass count on page 1 is 90-103 % of that maximum.
- Along a column (same tube size, pitch, layout and passes) counts must rise with shell size; a count that
  breaks the order with both its neighbours is left out.
- The labels in layout.csv must agree with the scan: the integer part of each shell ID and OTL with at
  least two readings, every legible decimal OTL exactly, and the square/triangle symbol of each label cell
  where the label reading ends in one. A mismatch stops the script.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import math
import pathlib
import re
import sys

PASSES = {"p1": 1, "p2": 2, "p4": 4, "p6": 6, "p8": 8}
READINGS = ("ppocr-v3-cell", "ppocr-v3-strip", "ppocr-v6-cell", "ppocr-v6-strip")
VERIFIED_BY = "script:tubecount-ch330-ocr-consensus"
MIN_FILL = 0.40    # 8 passes in an 8 in shell keep ~43 % of the lattice
MAX_FILL = 1.05    # two printed 17-1/4 in counts (339, 188; four readings each) exceed the bound by 1-3 %
_REPAIR = str.maketrans({"$": "5", "S": "5", "!": "1", "I": "1", "l": "1", "|": "1", "J": "1",
                         "O": "0", "o": "0"})
TRIANGLE = set("Δ△A4")
SQUARE = set("□口0DO")


def frac(text: str) -> float:
    """'1-1/4' -> 1.25, '13/16' -> 0.8125, '8.07' -> 8.07."""
    whole, _, part = text.partition("-") if "/" in text and "-" in text else ("", "", text)
    if "/" in part:
        n, d = part.split("/")
        return (float(whole) if whole else 0.0) + int(n) / int(d)
    return float(part)


def count_token(text: str) -> str | None:
    """OCR text of a count cell -> digits, '' for an empty reading, None for an unreadable one."""
    t = re.sub(r"[,.·'\":;*\-_ ]", "", text).translate(_REPAIR)
    if t == "":
        return ""
    return t if re.fullmatch(r"\d{1,5}", t) else None


def consensus(values: dict[str, str | None]) -> tuple[str | None, list[str], list[str]]:
    """(kept digits or None, agreeing readings, dissenting readings) of one cell."""
    nums = {k: v for k, v in values.items() if v}
    tally = collections.Counter(nums.values())
    if not tally:
        return None, [], []
    (top, n), *rest = tally.most_common()
    if n < 2 or (rest and rest[0][1] >= n):
        return None, [], sorted(nums)
    return top, sorted(k for k, v in nums.items() if v == top), sorted(k for k, v in nums.items() if v != top)


def lattice_max(radius: float, pitch: float, layout: str, steps: int = 12) -> int:
    """Most lattice points (tube centres) within `radius` of the centre, over a grid of lattice offsets."""
    if layout == "square":
        dx_row, dy = 0.0, pitch
    else:
        dx_row, dy = pitch / 2, pitch * math.sqrt(3) / 2
    n_rows = int(radius / dy) + 2
    n_cols = int(radius / pitch) + 2
    best = 0
    for i in range(steps):
        for j in range(steps):
            ox, oy = pitch * i / steps, dy * j / steps
            n = 0
            for r in range(-n_rows, n_rows + 1):
                y = r * dy + oy
                if abs(y) > radius:
                    continue
                shift = (r % 2) * dx_row + ox
                half = math.sqrt(radius * radius - y * y)
                lo = math.ceil((-half - shift) / pitch - 1e-9)
                hi = math.floor((half - shift) / pitch + 1e-9)
                n += max(0, hi - lo + 1)
            best = max(best, n)
    return best


def read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(line for line in fh if not line.startswith("#")))


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(here: pathlib.Path):
    sources = json.loads((here / "sources.json").read_text(encoding="utf-8"))
    for s in sources["sources"]:
        if "input" in s and sha256(here / s["input"]) != s["inputSha256"]:
            raise SystemExit(f"{s['input']}: sha256 differs from sources.json")
    layout = {(int(r["page"]), int(r["block"]), int(r["row"])): r for r in read_csv(here / "input/layout.csv")}
    cells: dict[tuple, dict[str, str]] = collections.defaultdict(dict)
    for name in READINGS:
        for r in read_csv(here / f"input/{name}.csv"):
            cells[(int(r["page"]), int(r["block"]), int(r["row"]), r["col"])][name] = r["text"]
    return sources, layout, cells


def check_labels(layout, cells) -> list[str]:
    """Problems where layout.csv disagrees with the scan readings (empty list when it agrees)."""
    problems = []
    for (p, b, r), lab in layout.items():
        if r == 0:
            for col, want in (("shellIdIn", lab["shellIdIn"]), ("otlIn", lab["otlIn"])):
                read = cells[(p, b, 0, "shell" if col == "shellIdIn" else "otl")]
                whole = re.match(r"\d+", want.split("-")[0])
                if want and "." in want:
                    hits = sum(t.strip(". ") == want for t in read.values())
                else:
                    hits = sum(re.sub(r"^\D+", "", t).startswith(whole.group(0)) for t in read.values()) if whole else 2
                if hits < 2:
                    problems.append(f"page {p} block {b}: {col} {want!r} not supported by readings {read}")
        sym = cells[(p, b, r, "label")].get("ppocr-v6-cell", "").strip()
        kind = "triangular" if sym[-1:] in TRIANGLE else "square" if sym[-1:] in SQUARE else None
        if kind and kind != lab["layout"]:
            problems.append(f"page {p} block {b} row {r}: layout {lab['layout']} but label reads {sym!r}")
    return problems


def build(here: pathlib.Path):
    sources, layout, cells = load(here)
    problems = check_labels(layout, cells)
    if problems:
        raise SystemExit("layout.csv disagrees with the scan:\n" + "\n".join(problems))
    obs, kept, left = [], {}, []
    for (p, b, r), lab in sorted(layout.items()):
        od, pitch = frac(lab["odIn"]), frac(lab["pitchIn"])
        otl = frac(lab["otlIn"]) if lab["otlIn"] else None
        bound_d = otl if otl else frac(lab["shellIdIn"])
        cap = lattice_max((bound_d - od) / 2, pitch, lab["layout"])
        for col, passes in PASSES.items():
            raw = cells[(p, b, r, col)]
            values = {k: count_token(raw.get(k, "")) for k in READINGS}
            top, agree, dissent = consensus(values)
            verdict = "kept"
            if top is None:
                verdict = "empty" if all(v == "" for v in values.values()) else "no-consensus"
            elif not (MIN_FILL * cap <= int(top) <= MAX_FILL * cap):
                verdict = f"outside-lattice-bound({cap})"
            obs.append([p, b, r, lab["shellIdIn"], lab["odIn"], lab["pitchIn"], lab["layout"], passes,
                        *(raw.get(k, "") for k in READINGS), top or "", verdict])
            if verdict == "kept":
                kept[(p, b, r, passes)] = (int(top), agree, dissent, raw, cap)
            elif verdict != "empty":
                left.append((lab, passes, verdict, raw))
    # order along each column: same label row (od, pitch, layout) and passes, rising shell size
    series = collections.defaultdict(list)
    for (p, b, r, passes), v in kept.items():
        lab = layout[(p, b, r)]
        series[(lab["odIn"], lab["pitchIn"], lab["layout"], passes)].append(((p, b), (p, b, r, passes), v[0]))
    for key, seq in series.items():
        seq.sort()
        for i, (_, k, n) in enumerate(seq):
            lo_bad = i > 0 and seq[i - 1][2] >= n
            hi_bad = i + 1 < len(seq) and seq[i + 1][2] <= n
            if lo_bad and hi_bad:
                lab = layout[k[:3]]
                left.append((lab, k[3], "breaks-shell-order", kept[k][3]))
                obs = [o if (o[0], o[1], o[2], o[7]) != k else [*o[:-1], "breaks-shell-order"] for o in obs]
                del kept[k]
    rows = []
    for (p, b, r, passes), (n, agree, dissent, raw, cap) in sorted(
            kept.items(), key=lambda kv: (frac(layout[kv[0][:3]]["shellIdIn"]), kv[0][2], kv[0][3])):
        lab = layout[(p, b, r)]
        otl = frac(lab["otlIn"]) if lab["otlIn"] else None
        src = (f"page {p + 1}, shell {lab['shellIdIn']} in, {lab['odIn']} on {lab['pitchIn']} "
               f"{'triangle' if lab['layout'] == 'triangular' else 'square'}, {passes} pass = {n}"
               f" [{'+'.join(agree)}]")
        if dissent:
            src += "; dissent: " + ", ".join(f"{k} {raw.get(k, '')!r}" for k in dissent)
        rows.append([lab["shellIdIn"], lab["odIn"], lab["pitchIn"], lab["layout"], passes, n,
                     round(frac(lab["shellIdIn"]) * 25.4, 3), round(otl * 25.4, 3) if otl else None,
                     round(frac(lab["odIn"]) * 25.4, 4), round(frac(lab["pitchIn"]) * 25.4, 4),
                     src, VERIFIED_BY, sources["retrieved"]])
    return sources, rows, obs, left


def write_review(path: pathlib.Path, rows, obs, left) -> None:
    cells = [o for o in obs if o[-1] != "empty"]
    lines = [
        "# tubecount.ch330 — review notes",
        "",
        "Generated by `generate.py`; do not edit by hand.",
        "",
        f"{len(rows)} counts kept of {len(cells)} printed cells. Every kept count was read identically by at "
        "least two of four OCR readings of the scan, outnumbering every other value, and fits the lattice "
        "bound for its tube size; nothing here was typed by hand except the row labels in "
        "`input/layout.csv`.",
        "",
        "## Left out",
        "",
        "| shell ID, in | tube, in | pitch, in | layout | passes | why | readings (v3 cell, v3 strip, v6 cell, v6 strip) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for lab, passes, why, raw in sorted(left, key=lambda x: (frac(x[0]["shellIdIn"]), x[0]["row"], x[1])):
        reads = ", ".join(repr(raw.get(k, "")) for k in READINGS)
        lines.append(f"| {lab['shellIdIn']} | {lab['odIn']} | {lab['pitchIn']} | {lab['layout']} | {passes} "
                     f"| {why} | {reads} |")
    lines += [
        "",
        "## Open questions for a human",
        "",
        "- The row labels (tube OD, pitch, square/triangle) and the shell-ID fractions were read by eye: OCR "
        "cannot read the stacked fractions. The symbol, the integer parts and the lattice bound are "
        "checked by script; the fractions are not.",
        "- The OTL fractions on page 2 (shells 21-1/4 to 42 in) are illegible in the scan, so `otlMm` is "
        "empty there. On page 1 every OTL is shell ID minus 1.25 in.",
        "- The notes do not say which exchanger type (fixed tubesheet, floating head, U-tube) the table is "
        "for; the 1-pass column header carries a footnote mark whose footnote is not reproduced.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    here, out = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    sources, rows, obs, left = build(here)
    src = sources["sources"][0]
    dataset = {
        "name": "tubecount.ch330",
        "version": "1.0.0",
        "kind": "transcribed",
        "source": ("Published shell-and-tube tube counts (shell ID 8.07-42 in, tube 5/8-1 in on square and "
                   "triangular pitch, 1-8 tube passes) as reproduced in Clarkson University CH330 course notes "
                   "'Tube Counts for Shell-and-Tube Heat Exchangers' (R. Shankar Subramanian, 2014); read by "
                   "scripts/tubecount.ch330 from the scan, a count kept only where at least two of four OCR "
                   "readings agree"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/tubecount.ch330/SOURCE.md",
        "sourceRevision": f"retrieved {sources['retrieved']}; sha256 {src['files'][0]['sha256']}",
        "license": "Factual data (tube counts) with attribution; source not redistributed, see "
                   "scripts/tubecount.ch330/SOURCE.md",
        "unitsIn": "in",
        "units": {"length": "mm"},
        "note": ("Test fixture: published tube counts for checking a tube-count estimator. Key: shellIdIn | odIn | "
                 "pitchIn | layout | passes. shellIdIn is printed as in the table ('8.07', '12.00', '13-1/4'). "
                 "layout is 'triangular' or 'square' (the table prints a triangle or a square; it does not give "
                 "the angle to flow). otlMm is the printed outer tube limit, null where the scan is illegible. "
                 "mm = in x 25.4. Cells left out are listed in scripts/tubecount.ch330/REVIEW.md."),
        "columns": ["shellIdIn", "odIn", "pitchIn", "layout", "passes", "count", "shellIdMm", "otlMm", "odMm",
                    "pitchMm", "srcValue", "verifiedBy", "verifiedOn"],
        "rows": rows,
    }
    out.write_text(_compact_rows(dataset), encoding="utf-8")
    with (here / "input/observations.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["page", "block", "row", "shellIdIn", "odIn", "pitchIn", "layout", "passes", *READINGS,
                    "kept", "verdict"])
        w.writerows(obs)
    write_review(here / "REVIEW.md", rows, obs, left)
    print(f"{out}: {len(rows)} rows; {len(left)} cells left out (REVIEW.md)")
    return 0


def _compact_rows(d: dict) -> str:
    head = {k: v for k, v in d.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in d["rows"])
    return f"{text},\n  \"rows\": [\n{rows}\n  ]\n}}\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv))
