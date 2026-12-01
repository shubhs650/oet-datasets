#!/usr/bin/env python3
"""Build datasets/heads.blank.json from the committed observations table.

Usage:
  python -I scripts/heads.blank/generate.py scripts/heads.blank/input/observations.csv \
      datasets/heads.blank.json scripts/heads.blank/REVIEW.md

One row per head type (Tonnage Element types head-hemi, head-ellip, head-tori, head-flat) carrying the
HeadBlankFactors (oet-tonnage KERNEL §2.1, ADR-0020) that apply to that type; a factor that the type's
blank rule does not use is null. A factor is kept only when the kernel specification (KERNEL.md) and the
kernel defaults (geometry/heads.ts) print the same value. Which factor applies to which type follows the
KERNEL §2.1 rules:
  hemispherical  Db = sqrt(4/pi * A_mid * (1 + thinningPct)) + extraMm;  t_ord = t / (1 - thinningPct)
  2:1 ellipsoid  Db = ellipFactor*D + 2*sf + extraMm;                     t_ord = t / (1 - thinningPct)
  torispherical  Db = D + D/toriDivisor + 2*sf + toriKnuckleFactor*rk + extraMm; t_ord = t / (1 - thinningPct)
  flat           Db = D + 2*sf + extraMm;                                 t_ord = t (no thinning)
Values are approximate forming practice (kind 'preset'); the maintainer reviews them (oet-tonnage #27).
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
NAME = "heads.blank"
VERSION = "1.0.0"
COLUMNS = ["type", "thinningPct", "ellipFactor", "toriDivisor", "toriKnuckleFactor", "extraMm", "rule", "srcValue"]
FACTORS = COLUMNS[1:6]
APPLIES = {
    "head-hemi": ["thinningPct", "extraMm"],
    "head-ellip": ["thinningPct", "ellipFactor", "extraMm"],
    "head-tori": ["thinningPct", "toriDivisor", "toriKnuckleFactor", "extraMm"],
    "head-flat": ["extraMm"],
}
RULES = {
    "head-hemi": "Db = sqrt(4/pi * A_mid * (1 + thinningPct)) + extraMm (A_mid: dish + straight flange mid-surface); "
                 "ordered t = t / (1 - thinningPct)",
    "head-ellip": "Db = ellipFactor * D + 2 * sf + extraMm; ordered t = t / (1 - thinningPct)",
    "head-tori": "Db = D + D / toriDivisor + 2 * sf + toriKnuckleFactor * rk + extraMm; ordered t = t / (1 - thinningPct)",
    "head-flat": "Db = D + 2 * sf + extraMm; ordered t = t",
}


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def consensus(obs):
    """{factor: (value, text by source)} where kernel-md and kernel-code agree; review lines otherwise."""
    per = {}
    for o in obs:
        per.setdefault(o["factor"], {})[o["source"]] = (float(o["value"]), o["text"])
    ok, review = {}, []
    for f in FACTORS:
        got = per.get(f, {})
        vals = {v for v, _ in got.values()}
        if set(got) == {"kernel-md", "kernel-code"} and len(vals) == 1:
            ok[f] = (vals.pop(), got)
        else:
            review.append(f"| {f} | left out (null) | {got} |")
    return ok, review


def _clean(v: float):
    return int(v) if v.is_integer() else v


def build(obs):
    factors, review = consensus(obs)
    rows = []
    for typ, used in APPLIES.items():
        vals = [(_clean(factors[f][0]) if f in used and f in factors else None) for f in FACTORS]
        src = "; ".join(f"{f}: KERNEL.md '{factors[f][1]['kernel-md'][1]}' = heads.ts '{factors[f][1]['kernel-code'][1]}'"
                        for f in used if f in factors)
        rows.append([typ, *vals, RULES[typ], src])
    return rows, review


def _dump(payload: dict) -> str:
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__)
        return 2
    obs_p, out_p, review_p = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows, review = build(load(obs_p))
    dataset = {
        "name": NAME,
        "version": VERSION,
        "kind": "preset",
        "source": ("Head blank-diameter and forming-thinning factors of Tonnage KERNEL §2.1 (ADR-0020), extracted by "
                   "scripts/heads.blank and checked against the kernel's DEFAULT_HEAD_BLANK"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/heads.blank/SOURCE.md",
        "sourceRevision": "oet-tonnage 0edcd63",
        "license": "MIT (oet-tonnage specification)",
        "units": {"length": "mm"},
        "note": ("Approximate forming practice; published variants differ (some use OD, add t or a trim; 2:1 factors of "
                 "1.16-1.25 appear). Affects ordered (blank) weight only, never the five weights. D = inside "
                 "diameter, sf = straight flange, rk = knuckle radius, A_mid = mid-surface area; thinningPct is a "
                 "fraction. null = the factor is not used by that head type's rule. Key: type (Element head type). "
                 "Under maintainer review: oet-tonnage issue #27."),
        "columns": COLUMNS,
        "rows": rows,
    }
    out_p.write_text(_dump(dataset), encoding="utf-8")
    md = ["# heads.blank extraction review", "", "Generated by `scripts/heads.blank/generate.py`.", "",
          f"Kept: {len(rows)} head types. Factors where KERNEL.md and heads.ts differ are left null:", "",
          "| factor | outcome | detail |", "| --- | --- | --- |", *review, "",
          "## Open for the maintainer", "",
          "- The values are the kernel's current defaults, not an independent published table; review issue "
          "oet-tonnage #27 lists the choices (inside vs outside diameter, 2:1 factor, 10 % thinning on every dished "
          "head, hemispherical thinning applied to area and thickness).",
          "- One row per head type: KERNEL has no forming-method distinction (pressed / spun). Rows per forming "
          "method can be added later as a minor version with a `forming` key column.", ""]
    review_p.write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {len(rows)} rows to {out_p}; {len(review)} review lines in {review_p} (retrieved {manifest['retrieved']})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
