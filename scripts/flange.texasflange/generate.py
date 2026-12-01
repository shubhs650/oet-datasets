#!/usr/bin/env python3
"""Build datasets/flange.texasflange.json from the committed observations.

Usage:
  python -I scripts/flange.texasflange/generate.py scripts/flange.texasflange/input/observations.csv \\
      datasets/flange.texasflange.json verification/flange.texasflange.json scripts/flange.texasflange/REVIEW.md

Rule: a (standard, class, NPS, type) weight is kept when the Texas Flange catalogue prints a clean
number and at least one other reading of the same catalogue data agrees with it (the publisher's
website table exactly; wermac's kg chart within its 0.45 kg/lb rounding) and no reading disagrees.
The kept value is always the catalogue's printed pounds, converted exactly (1 lb = 0.45359237 kg).
Everything else is listed in REVIEW.md. Sanity flags (weight not rising with size or class) are
listed there too but do not drop rows.
"""
from __future__ import annotations

import csv
import math
import json
import pathlib
import sys
from dataclasses import dataclass, field
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from pipenorm import parse_nps  # noqa: E402

KG_PER_LB = 0.45359237
MM_PER_IN = 25.4
RETRIEVED = "2026-12-01"
VERIFIED_BY = "script:flange-texasflange-crosscheck"
VERSION = "1.0.0"

STANDARD_LABEL = {"B16.5": "B16.5", "B16.47A": "B16.47 Series A", "B16.47B": "B16.47 Series B"}
TYPE_ORDER = ["WN", "SO", "TH", "SW", "LJ", "BL", "LWN", "WN-B", "BL-B"]
COLUMNS = ["nps", "cls", "type", "standard", "massKg", "lengthMm", "kgPerMm", "srcValue", "verifiedBy", "verifiedOn"]

DATASET_META = {
    "name": "flange.texasflange",
    "version": VERSION,
    "kind": "transcribed",
    "source": "Texas Flange Product Catalog ver 5.1: ANSI B16.5 approximate weight list (pp. 10-12), "
              "B16.47 Series A and B weld neck & blind (pp. 17-27), long weld neck standard connections "
              "(pp. 56-62); extracted by scripts/flange.texasflange and kept where a second reading agrees",
    "sourceUrl": "https://media.texasflange.com/wp-content/uploads/2026/06/catalog-v5.1.pdf",
    "sourceRevision": "Product Catalog ver 5.1 (PDF modified 2026-06-03; sha256 b928ea9a...62e3)",
    "license": "Factual data transcribed from a public catalogue; attribution required (Texas Flange & Fitting Supply)",
    "unitsIn": "lb, in",
    "units": {"mass": "kg", "length": "mm"},
    "note": "Approximate catalogue weights of carbon steel forgings; vendors vary about +/-5 %. "
            "type: WN weld neck, SO slip-on, TH threaded, SW socket weld, LJ lap joint, BL blind, "
            "LWN long weld neck (massKg at base length lengthMm; add kgPerMm per extra mm). "
            "NPS 26-60 WN/BL are B16.47 Series A; WN-B/BL-B are Series B. Class 75 is Series B only.",
}


@dataclass
class Result:
    rows: list[dict] = field(default_factory=list)
    verification: list[list] = field(default_factory=list)
    left_out: list[dict] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    counts: dict = field(default_factory=dict)


def agrees(lb: float, unit_a: str, other: float, unit_b: str) -> bool:
    """Catalogue pounds against another reading.

    Pounds against pounds (the publisher's website): equal.
    Pounds against wermac kilograms: wermac converts at 0.45 kg/lb and then rounds or truncates to
    0.1 kg, and prints the whole kilogram when the product ends in .95 (11 lb -> '4', 91 lb -> '40').
    A reading agrees when it is within max(0.1 kg, 1 %) of lb x 0.45359237, or equals lb x 0.45
    rounded or truncated to 0.1 kg or to 1 kg. A real typo such as 15 lb against 51.8 kg (= 115 lb)
    fails every test."""
    assert unit_a == "lb"
    if unit_b == "lb":
        return abs(lb - other) < 1e-9
    kg = lb * KG_PER_LB
    if abs(kg - other) <= max(0.1, 0.01 * kg) + 1e-9:
        return True
    x = lb * 0.45
    candidates = (round(x, 1), math.floor(x * 10 + 1e-9) / 10, float(round(x)), float(math.floor(x + 1e-9)))
    return any(abs(c - other) < 1e-6 for c in candidates)


def _num(s: str) -> float | None:
    return float(s) if s not in ("", None) else None


def _sort_key(k):
    std, cls, nps, typ = k
    return (TYPE_ORDER.index(typ), cls, parse_nps(nps))


def build(observations: list[dict]) -> Result:
    groups: dict[tuple, list[dict]] = {}
    for o in observations:
        groups.setdefault((o["standard"], int(o["cls"]), o["nps"], o["type"]), []).append(o)
    res = Result()
    for k in sorted(groups, key=_sort_key):
        std, cls, nps, typ = k
        g = groups[k]
        cat = next((o for o in g if o["source"] == "tf-catalogue"), None)
        others = [o for o in g if o["source"] != "tf-catalogue" and o["value"] != ""]
        shown = "; ".join(f"{o['source']}: {o['text'] or '(blank)'} {o['unit']}" +
                          (f" L {o['lengthIn']} in, {o['perInLb']} lb/in" if o["lengthIn"] else "") for o in g)
        base = {"standard": std, "cls": cls, "nps": nps, "type": typ, "readings": shown}
        if cat is None:
            res.left_out.append({**base, "reason": "not in catalogue"})
            continue
        if cat["value"] == "":
            res.left_out.append({**base, "reason": "catalogue cell unreadable"})
            continue
        lb = float(cat["value"])
        if not others:
            res.left_out.append({**base, "reason": "single source"})
            continue
        ok = [o for o in others if agrees(lb, "lb", float(o["value"]), o["unit"])]
        if typ == "LWN":
            ok = [o for o in ok if _num(o["lengthIn"]) == _num(cat["lengthIn"])
                  and _num(o["perInLb"]) == _num(cat["perInLb"])]
        if len(ok) != len(others):
            res.left_out.append({**base, "reason": "sources disagree"})
            continue
        row = {"nps": nps, "cls": cls, "type": typ, "standard": STANDARD_LABEL[std],
               "massKg": round(lb * KG_PER_LB, 3), "lengthMm": None, "kgPerMm": None}
        src = f"{cat['text']} lb [{cat['where']}]"
        if typ == "LWN":
            row["lengthMm"] = round(float(cat["lengthIn"]) * MM_PER_IN, 4)
            row["kgPerMm"] = round(float(cat["perInLb"]) * KG_PER_LB / MM_PER_IN, 6)
            src += f"; base L {cat['lengthIn']} in, {cat['perInLb']} lb per 1 in"
        src += "; agree: " + "+".join(f"{o['source']} {o['text']} {o['unit']}" for o in ok)
        row.update({"srcValue": src, "verifiedBy": VERIFIED_BY, "verifiedOn": RETRIEVED})
        res.rows.append(row)
        o = ok[0]
        res.verification.append([nps, cls, typ, float(o["value"]), o["unit"], o["source"]])
    res.counts = {"catalogue cells": sum(1 for g in groups.values() if any(o["source"] == "tf-catalogue" for o in g)),
                  "kept": len(res.rows), "left out": len(res.left_out)}
    res.flags = sanity_flags(res.rows)
    return res


def sanity_flags(rows: list[dict]) -> list[str]:
    """Weight should not fall as NPS rises (same class and type) or as class rises (same NPS and
    type). Series B rows identical to Series A rows are also listed."""
    flags = []
    by_ct: dict[tuple, list[dict]] = {}
    by_nt: dict[tuple, list[dict]] = {}
    for r in rows:
        by_ct.setdefault((r["cls"], r["type"]), []).append(r)
        by_nt.setdefault((r["nps"], r["type"]), []).append(r)
    for (cls, typ), rs in sorted(by_ct.items(), key=lambda kv: (TYPE_ORDER.index(kv[0][1]), kv[0][0])):
        rs = sorted(rs, key=lambda r: parse_nps(r["nps"]))
        for a, b in zip(rs, rs[1:]):
            if b["massKg"] < a["massKg"]:
                flags.append(f"Class {cls} {typ}: NPS {b['nps']} ({b['massKg']} kg) lighter than NPS {a['nps']} ({a['massKg']} kg)")
    for (nps, typ), rs in sorted(by_nt.items(), key=lambda kv: (TYPE_ORDER.index(kv[0][1]), parse_nps(kv[0][0]))):
        rs = sorted(rs, key=lambda r: r["cls"])
        for a, b in zip(rs, rs[1:]):
            if b["massKg"] < a["massKg"]:
                flags.append(f"NPS {nps} {typ}: Class {b['cls']} ({b['massKg']} kg) lighter than Class {a['cls']} ({a['massKg']} kg)")
    idx = {(r["nps"], r["cls"], r["type"]): r for r in rows}
    same: dict[tuple, list[str]] = {}
    for (nps, cls, typ), r in sorted(idx.items(), key=lambda kv: (kv[0][1], kv[0][2], parse_nps(kv[0][0]))):
        if typ in ("WN-B", "BL-B"):
            a = idx.get((nps, cls, typ[:2]))
            if a and a["massKg"] == r["massKg"]:
                same.setdefault((cls, typ), []).append(nps)
    for (cls, typ), sizes in same.items():
        flags.append(f"Class {cls} {typ}: same weight as Series A at NPS {', '.join(sizes)}")
    return flags


def _dump_rows(rows: list[list]) -> str:
    return ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in rows)


def write_dataset(res: Result, path: pathlib.Path):
    head = json.dumps({**DATASET_META, "columns": COLUMNS}, indent=2, ensure_ascii=False)[:-2]
    rows = [[r[c] for c in COLUMNS] for r in res.rows]
    path.write_text(head + ',\n  "rows": [\n' + _dump_rows(rows) + "\n  ]\n}\n", encoding="utf-8")


def write_verification(res: Result, path: pathlib.Path):
    meta = {"name": "flange.texasflange.verification", "dataset": "flange.texasflange", "version": VERSION,
            "note": "Second reading for every flange.texasflange row: the Texas Flange website table "
                    "(B16.47, LWN; pounds) or wermac.org's B16.5 weight chart (kilograms). Both reproduce "
                    "the Texas Flange catalogue, so they verify the transcription, not other vendors.",
            "retrieved": RETRIEVED, "columns": ["nps", "cls", "type", "value", "unit", "source"]}
    head = json.dumps(meta, indent=2, ensure_ascii=False)[:-2]
    path.write_text(head + ',\n  "rows": [\n' + _dump_rows(res.verification) + "\n  ]\n}\n", encoding="utf-8")


def write_review(res: Result, path: pathlib.Path):
    c = res.counts
    lines = ["# flange.texasflange extraction review", "",
             "Generated by `scripts/flange.texasflange/generate.py`. Cells below were **left out** of "
             "`datasets/flange.texasflange.json` or are **flagged**, and need a human with the catalogue.", "",
             f"Catalogue weight cells: {c['catalogue cells']}. Kept: {c['kept']}. Left out: {c['left out']}.", "",
             "## Left out", "",
             "| standard | class | NPS | type | reason | readings |", "| --- | --- | --- | --- | --- | --- |"]
    for l in res.left_out:
        lines.append(f"| {STANDARD_LABEL[l['standard']]} | {l['cls']} | {l['nps']} | {l['type']} | {l['reason']} | {l['readings']} |")
    lines += ["", "## Sanity flags (rows kept)", ""]
    lines += [f"- {f}" for f in res.flags] or ["- none"]
    lines += ["", "## Not extracted", "",
              "- B16.47 slip-on to Series A/B dimensions (pp. 28-30): the catalogue says these are not covered by "
              "B16.47 or MSS SP-44, and no second reading exists.",
              "- Long weld neck heavy barrel (HB) and equal barrel (E) weights (pp. 56-62): Tonnage's nozzle "
              "builder uses LWN only.",
              "- Class 125/250 (B16.1), AWWA C207, boiler-code, orifice, studding-outlet and spectacle-blind "
              "tables: outside PRD section 13 scope.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv):
    if len(argv) != 5:
        sys.exit(__doc__)
    with open(argv[1], newline="", encoding="utf-8") as fh:
        obs = list(csv.DictReader(fh))
    res = build(obs)
    write_dataset(res, pathlib.Path(argv[2]))
    write_verification(res, pathlib.Path(argv[3]))
    write_review(res, pathlib.Path(argv[4]))
    print(f"{len(res.rows)} rows -> {argv[2]}; {len(res.left_out)} cells left out; {len(res.flags)} sanity flags")


if __name__ == "__main__":
    main(sys.argv)
