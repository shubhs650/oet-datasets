#!/usr/bin/env python3
"""Build datasets/flange.weldbend.json from the committed observations.

Usage:
  python -I scripts/flange.weldbend/generate.py scripts/flange.weldbend/input/observations.csv \\
      datasets/flange.weldbend.json verification/flange.weldbend.json scripts/flange.weldbend/REVIEW.md

Rule: a (standard, class, NPS, type) weight is kept when the Weldbend imperial catalogue prints a
clean number and the Weldbend metric catalogue prints the same weight in kilograms. The metric
edition converts at 0.45359 kg/lb and prints 0.01 kg; one of its sections (Class 600 B16.5)
multiplies by that factor twice. So the conversion is decided per section (standard, class): the
factor that most cells fit, single or double, and a cell is kept only when it fits its section's
factor within one unit in the last printed place (0.01 kg). Either way the metric cell is a
function of the same printed pounds, so it confirms the transcription.

The kept value is always the imperial catalogue's printed pounds, converted exactly
(1 lb = 0.45359237 kg). Everything else is listed in REVIEW.md, with sanity flags (weight not
rising with size or class), which do not drop rows.
"""
from __future__ import annotations

import csv
import pathlib
import sys
from collections import Counter
from dataclasses import dataclass, field

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from flangecheck import sanity_flags, write_table_json  # noqa: E402
from pipenorm import parse_nps  # noqa: E402

KG_PER_LB = 0.45359237
METRIC_FACTORS = {"single": (0.45359, KG_PER_LB), "double": (0.45359 ** 2, KG_PER_LB ** 2)}
METRIC_ULP = 0.01
RETRIEVED = "2026-12-01"
VERIFIED_BY = "script:flange-weldbend-crosscheck"
VERSION = "1.0.0"
CATALOGUE, METRIC = "wb-catalogue", "wb-metric"

STANDARD_LABEL = {"B16.5": "B16.5", "B16.47A": "B16.47 Series A", "B16.47B": "B16.47 Series B"}
TYPE_ORDER = ["WN", "SO", "TH", "LJ", "BL", "WN-B", "BL-B"]
COLUMNS = ["nps", "cls", "type", "standard", "massKg", "srcValue", "verifiedBy", "verifiedOn"]

DATASET_META = {
    "name": "flange.weldbend",
    "version": VERSION,
    "kind": "transcribed",
    "source": "Weldbend Corporation Catalog, 63rd edition: 'calculated flange weights' (pp. 99-104), ASME B16.5 "
              "NPS 1/2-24 Class 150-2500 and B16.47 Series A and B NPS 30-48 Class 150-900; extracted by "
              "scripts/flange.weldbend and kept where the metric edition of the same catalogue agrees",
    "sourceUrl": "https://www.weldbend.com/catalog.pdf",
    "sourceRevision": "Catalog 63rd edition (PDF modified 2024-12-04; sha256 c92aba90...7c6d)",
    "license": "Factual data transcribed from a public catalogue; attribution required (Weldbend Corporation)",
    "unitsIn": "lb",
    "units": {"mass": "kg", "length": "mm"},
    "note": "Approximate ('approximated or estimated') catalogue weights of ASTM A105 carbon steel forgings. "
            "type: WN weld neck, SO slip-on, TH threaded, LJ lap joint, BL blind; SO and TH share the "
            "catalogue's 'threaded & slip-on' column (threaded only in Class 2500). NPS 30-48 WN/BL are B16.47 Series A; WN-B/BL-B are "
            "Series B. Not in this catalogue: socket weld, long weld neck, Class 400, Class 2500 slip-on, NPS 3-1/2 above Class 600, "
            "B16.47 NPS 26-28, 32-34, 38-40, 44-46, 50-60.",
}


@dataclass
class Result:
    rows: list[dict] = field(default_factory=list)
    verification: list[list] = field(default_factory=list)
    left_out: list[dict] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    blocks: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)


def metric_fit(lb: float, kg: float) -> set[str]:
    """Which metric conversions ('single', 'double') reproduce the printed kg from the printed lb,
    within one unit in the last printed place (0.01 kg; the edition mostly rounds, sometimes truncates)."""
    return {mode for mode, fs in METRIC_FACTORS.items()
            if any(abs(kg - lb * f) <= METRIC_ULP + 1e-9 for f in fs)}


def _sort_key(k):
    std, cls, nps, typ = k
    return (TYPE_ORDER.index(typ), cls, parse_nps(nps))


def _pair(g: list[dict]):
    cat = next((o for o in g if o["source"] == CATALOGUE), None)
    met = next((o for o in g if o["source"] == METRIC), None)
    return cat, met


def build(observations: list[dict]) -> Result:
    groups: dict[tuple, list[dict]] = {}
    for o in observations:
        groups.setdefault((o["standard"], int(o["cls"]), o["nps"], o["type"]), []).append(o)
    res = Result()

    votes: dict[tuple, Counter] = {}
    for (std, cls, _nps, _typ), g in groups.items():
        cat, met = _pair(g)
        if cat and met and cat["value"] and met["value"]:
            votes.setdefault((std, cls), Counter()).update(metric_fit(float(cat["value"]), float(met["value"])))
    for blk, c in votes.items():
        if c:
            res.blocks[blk] = "single" if c["single"] >= c["double"] else "double"

    for k in sorted(groups, key=_sort_key):
        std, cls, nps, typ = k
        cat, met = _pair(groups[k])
        shown = "; ".join(f"{o['source']}: {o['text'] or '(blank)'} {o['unit']}" for o in groups[k])
        base = {"standard": std, "cls": cls, "nps": nps, "type": typ, "readings": shown}
        if cat is None:
            res.left_out.append({**base, "reason": "not in imperial catalogue"})
            continue
        if cat["value"] == "":
            res.left_out.append({**base, "reason": "catalogue cell unreadable"})
            continue
        if met is None or met["value"] == "":
            res.left_out.append({**base, "reason": "single reading"})
            continue
        lb, kg = float(cat["value"]), float(met["value"])
        mode = res.blocks.get((std, cls))
        if mode not in metric_fit(lb, kg):
            res.left_out.append({**base, "reason": "readings disagree"})
            continue
        src = f"{cat['text']} lb [{cat['where']}, {cat['column']}]; agree: {METRIC} {met['text']} kg"
        if mode == "double":
            src += " (metric page converts twice: lb x 0.45359^2)"
        res.rows.append({"nps": nps, "cls": cls, "type": typ, "standard": STANDARD_LABEL[std],
                         "massKg": round(lb * KG_PER_LB, 3), "srcValue": src,
                         "verifiedBy": VERIFIED_BY, "verifiedOn": RETRIEVED})
        res.verification.append([nps, cls, typ, kg, "kg", METRIC])
    res.counts = {"catalogue cells": sum(1 for g in groups.values() if _pair(g)[0] is not None),
                  "kept": len(res.rows), "left out": len(res.left_out)}
    res.flags = sanity_flags(res.rows, TYPE_ORDER)
    return res


def write_dataset(res: Result, path: pathlib.Path):
    write_table_json({**DATASET_META, "columns": COLUMNS}, [[r[c] for c in COLUMNS] for r in res.rows], path)


def write_verification(res: Result, path: pathlib.Path):
    meta = {"name": "flange.weldbend.verification", "dataset": "flange.weldbend", "version": VERSION,
            "note": "Second reading for every flange.weldbend row: the same cell of the Weldbend 63rd edition "
                    "English metric catalogue (kg as printed). It is the same publisher's data, so it verifies "
                    "the transcription; the vendor-to-vendor comparison with flange.texasflange is "
                    "scripts/flange.weldbend/CROSSCHECK.md.",
            "retrieved": RETRIEVED, "columns": ["nps", "cls", "type", "value", "unit", "source"]}
    write_table_json(meta, res.verification, path)


def write_review(res: Result, path: pathlib.Path):
    c = res.counts
    lines = ["# flange.weldbend extraction review", "",
             "Generated by `scripts/flange.weldbend/generate.py`. Cells below were **left out** of "
             "`datasets/flange.weldbend.json` or are **flagged**, and need a human with the catalogue.", "",
             f"Imperial catalogue weight cells (the 'threaded & slip-on' cell counts once as SO and once as TH, except Class 2500: TH only): "
             f"{c['catalogue cells']}. Kept: {c['kept']}. Left out: {c['left out']}.", "",
             "## Metric edition conversion by section", "",
             "| standard | class | metric kg = |", "| --- | --- | --- |"]
    for (std, cls), mode in sorted(res.blocks.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        lines.append(f"| {STANDARD_LABEL[std]} | {cls} | " +
                     ("lb x 0.45359" if mode == "single" else "**lb x 0.45359 x 0.45359** (converted twice)") + " |")
    if any(m == "double" for m in res.blocks.values()):
        lines += ["", "Sections marked *converted twice* print kilograms that are 0.4536 times too low in the metric "
                  "edition. The imperial pounds are what the dataset uses; the metric cells still confirm the "
                  "transcription because they are a fixed function of the same printed pounds."]
    lines += ["", "## Left out", ""]
    if res.left_out:
        lines += ["| standard | class | NPS | type | reason | readings |", "| --- | --- | --- | --- | --- | --- |"]
        for l in res.left_out:
            lines.append(f"| {STANDARD_LABEL[l['standard']]} | {l['cls']} | {l['nps']} | {l['type']} | {l['reason']} | {l['readings']} |")
    else:
        lines.append("- none")
    lines += ["", "## Sanity flags (rows kept)", ""]
    lines += [f"- {f}" for f in res.flags] or ["- none"]
    lines += ["", "## Not extracted", "",
              "- Class 125 (p. 85, ASME B16.1 cast-iron dimensions) and the reducing slip-on/threaded table (p. 98): "
              "outside PRD section 13 scope.",
              "- Socket-weld flanges: the catalogue prints no socket-weld weight column, so `SW` has no rows "
              "(the threaded & slip-on weight is not copied to it).", ""]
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
