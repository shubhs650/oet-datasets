#!/usr/bin/env python3
"""Extract head blank and thinning factors from Tonnage's kernel spec and kernel defaults.

Usage:  python -I scripts/heads.blank/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/heads.blank/sources.json (sha256-checked).
Output rows: one per (source, factor) with the value and the text it was read from.
  kernel-md    KERNEL.md §2.1 bullet 'Blank and ordered thickness' (the specification)
  kernel-code  geometry/heads.ts DEFAULT_HEAD_BLANK (what the kernel computes with today)
generate.py keeps a factor only where both agree. Nothing is typed by hand.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import sha256_file  # noqa: E402

FIELDS = ["source", "factor", "value", "text", "where"]
FACTORS = ["thinningPct", "ellipFactor", "toriDivisor", "toriKnuckleFactor", "extraMm"]


def _num(text: str) -> float:
    """'1.24' -> 1.24; '2/3' -> 0.666...; '2 / 3' -> 0.666..."""
    t = text.replace(" ", "")
    return float(Fraction(t)) if "/" in t else float(t)


def parse_kernel_md(md: str):
    m = re.search(r"\*\*Blank and ordered thickness\.\*\*(.*)", md)
    if not m:
        raise SystemExit("kernel-md: 'Blank and ordered thickness' bullet not found")
    b = m.group(1)
    pats = {
        "ellipFactor": r"2:1 ellipsoidal (\d+(?:\.\d+)?)·D \+ 2·sf",
        "toriDivisor": r"torispherical D \+ D/(\d+) \+",
        "toriKnuckleFactor": r"\+ \((\d+/\d+)\)·rk",
        "extraMm": r"`extraMm` \(default (\d+(?:\.\d+)?)\)",
        "thinningPct": r"default thinning (\d+(?:\.\d+)?)",
    }
    out = []
    for f in FACTORS:
        mm = re.search(pats[f], b)
        if not mm:
            raise SystemExit(f"kernel-md: {f} not found")
        out.append({"source": "kernel-md", "factor": f, "value": repr(_num(mm.group(1))),
                    "text": mm.group(0), "where": "§2.1 Blank and ordered thickness"})
    return out


def parse_kernel_code(ts: str):
    m = re.search(r"DEFAULT_HEAD_BLANK[^=]*=\s*Object\.freeze\(\{(.*?)\}\)", ts, re.S)
    if not m:
        raise SystemExit("kernel-code: DEFAULT_HEAD_BLANK not found")
    out = []
    for f in FACTORS:
        mm = re.search(rf"\b{f}:\s*([0-9./ ]+?)\s*,", m.group(1))
        if not mm:
            raise SystemExit(f"kernel-code: {f} not found")
        out.append({"source": "kernel-code", "factor": f, "value": repr(_num(mm.group(1))),
                    "text": mm.group(0).rstrip(","), "where": "DEFAULT_HEAD_BLANK"})
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    src_dir, out_path = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows = []
    for s in manifest["sources"]:
        for fd in s["files"]:
            f = src_dir / fd["file"]
            digest = sha256_file(f)
            if digest != fd["sha256"]:
                print(f"{f}: sha256 {digest} does not match sources.json {fd['sha256']}", file=sys.stderr)
                return 1
            text = f.read_text(encoding="utf-8")
            obs = parse_kernel_md(text) if s["id"] == "kernel-md" else parse_kernel_code(text)
            print(f"{s['id']}: {len(obs)} factors")
            rows += obs
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
