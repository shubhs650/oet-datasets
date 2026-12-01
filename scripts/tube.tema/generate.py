#!/usr/bin/env python3
"""Build datasets/tube.tema.json from the committed observations table.

Usage:
  python -I scripts/tube.tema/generate.py scripts/tube.tema/input/observations.csv \
      datasets/tube.tema.json verification/tube.tema.json scripts/tube.tema/REVIEW.md

Scope (Tonnage docs/DATASETS.md): tube OD 1/2 in to 2 in x BWG 8 to 22.
Rules (no value typed by hand):
  * a BWG wall is used when at least two gauge tables print it (within WALL_TOL_IN)
    and agreeing tables outnumber dissenting ones;
  * a tube OD is used when at least two independent tube-size lists name it;
  * every OD x BWG combination with a positive bore is emitted (OD = label x 25.4 exactly);
  * the tube ID chart (OD - 2 t) is an arithmetic cross-check, reported in REVIEW.md.
The dataset stores dimensions only; mass is computed by the consumer.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import defaultdict
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from pipenorm import nps_label, parse_nps  # noqa: E402

NAME = "tube.tema"
VERSION = "1.0.0"
VERIFIER = "script:tube-tema-crosscheck"
MM_PER_IN = 25.4
OD_MIN, OD_MAX = Fraction(1, 2), Fraction(2)
BWG_MIN, BWG_MAX = 8, 22
WALL_TOL_IN = 0.0005   # gauge tables print 3-4 decimals of the same number
ID_TOL_IN = 0.0015     # ID chart printed to 0.001 in

COLUMNS = ["odIn", "bwg", "odMm", "wallMm", "srcValue", "verifiedBy", "verifiedOn"]


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def gauge_consensus(obs, precedence):
    """{bwg: (wall_in, text, source, agree)} and a list of review lines."""
    per = defaultdict(dict)
    for o in obs:
        if o["kind"] == "gauge":
            per[int(o["bwg"])].setdefault(o["source"], (float(o["valueIn"]), o["text"]))
    ok, review = {}, []
    for bwg in range(BWG_MIN, BWG_MAX + 1):
        vals = per.get(bwg, {})
        best = []
        for _, (v, _) in vals.items():
            grp = [s for s, (x, _) in vals.items() if abs(x - v) <= WALL_TOL_IN]
            if len(grp) > len(best):
                best = grp
        best.sort(key=lambda s: precedence[s])
        if len(best) >= 2 and len(best) > len(vals) - len(best):
            v, text = vals[best[0]]
            ok[bwg] = (v, text, best[0], best)
            dissent = {s: t for s, (_, t) in vals.items() if s not in best}
            if dissent:
                review.append(f"| BWG {bwg} | kept {text} ({'+'.join(best)}) | dissent: {dissent} |")
        else:
            review.append(f"| BWG {bwg} | left out | {dict((s, t) for s, (_, t) in vals.items())} |")
    return ok, review


def od_consensus(obs, precedence):
    per = defaultdict(set)
    for o in obs:
        if o["kind"] == "od":
            per[parse_nps(o["odIn"])].add(o["source"])
    ok, review = {}, []
    for od in sorted(per):
        if not (OD_MIN <= od <= OD_MAX):
            continue
        srcs = sorted(per[od], key=lambda s: precedence[s])
        if len(srcs) >= 2:
            ok[od] = srcs
        else:
            review.append(f"| OD {nps_label(od)} in | left out: named only by {srcs[0]} | |")
    return ok, review


def build(obs, manifest):
    precedence = {s["id"]: s["precedence"] for s in manifest["sources"]}
    gauges, g_review = gauge_consensus(obs, precedence)
    ods, od_review = od_consensus(obs, precedence)
    id_chart = {(parse_nps(o["odIn"]), int(o["bwg"])): (float(o["valueIn"]), o["text"], o["source"])
                for o in obs if o["kind"] == "id"}
    rows, ver_rows, id_review = [], [], []
    for od, od_srcs in ods.items():
        od_in = float(od)
        for bwg in range(BWG_MIN, BWG_MAX + 1):
            if bwg not in gauges:
                continue
            wall_in, wall_text, wall_src, agree = gauges[bwg]
            bore = od_in - 2 * wall_in
            if bore <= 0:
                id_review.append(f"| {nps_label(od)} | {bwg} | no bore (OD - 2t = {bore:.3f} in); not emitted |")
                continue
            src = (f'OD {nps_label(od)} in [{"+".join(od_srcs)}]; '
                   f'BWG {bwg} = {wall_text} in [{"+".join(agree)}]')
            rows.append([nps_label(od), bwg, round(od_in * MM_PER_IN, 4), round(wall_in * MM_PER_IN, 4),
                         src, VERIFIER, manifest["retrieved"]])
            chart = id_chart.get((od, bwg))
            if chart is None:
                id_review.append(f"| {nps_label(od)} | {bwg} | ID chart has no entry |")
            else:
                if abs(chart[0] - bore) > ID_TOL_IN:
                    id_review.append(f"| {nps_label(od)} | {bwg} | chart ID {chart[1]} in vs OD - 2t = {bore:.4f} in |")
                ver_rows.append([nps_label(od), bwg, round(od_in * MM_PER_IN, 4),
                                 round(chart[0] * MM_PER_IN, 4), chart[2]])
    return rows, ver_rows, g_review + od_review, id_review


def _dump(payload: dict) -> str:
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    obs_path, out_path, ver_path, review_path = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows, ver_rows, review, id_review = build(load(obs_path), manifest)
    dataset = {
        "name": NAME,
        "version": VERSION,
        "kind": "computed",
        "source": ("Heat-exchanger tube OD 1/2-2 in x BWG 8-22: BWG walls and standard tube ODs extracted "
                   "by scripts/tube.tema from public gauge tables and tube-size lists; each kept where at "
                   "least two agree"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/tube.tema/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}",
        "license": "Dimensional facts; per-source attribution in scripts/tube.tema/SOURCE.md",
        "unitsIn": "in",
        "units": {"length": "mm"},
        "note": ("Dimensions only (average wall per BWG). Consumers compute mass: kg/m = pi * rho * (OD - t) * t "
                 "and bore = OD - 2 t. mm = inch x 25.4 exactly. OD labels: '1/2', '3/4', '1-1/4'."),
        "columns": COLUMNS,
        "rows": rows,
    }
    verification = {
        "name": f"{NAME}.verification",
        "dataset": NAME,
        "version": VERSION,
        "note": ("Tube ID printed by a second source's chart for each OD x BWG; consumers check "
                 "OD - 2 wall against idMm (tolerance 0.04 mm, the chart prints 0.001 in)."),
        "retrieved": manifest["retrieved"],
        "columns": ["odIn", "bwg", "odMm", "idMm", "source"],
        "rows": ver_rows,
    }
    out_path.write_text(_dump(dataset), encoding="utf-8")
    ver_path.write_text(_dump(verification), encoding="utf-8")
    md = ["# tube.tema extraction review", "",
          "Generated by `scripts/tube.tema/generate.py`.", "",
          f"Kept: {len(rows)} rows ({len({r[0] for r in rows})} ODs x {len({r[1] for r in rows})} gauges). "
          f"ID chart cross-check: {len(ver_rows)} rows compared, "
          f"{sum(1 for l in id_review if 'chart ID' in l)} disagree.", "",
          "## Gauges and ODs left out or with dissent", "", "| item | outcome | detail |", "| --- | --- | --- |",
          *review, "", "## ID chart cross-check exceptions", "", "| OD | BWG | note |", "| --- | --- | --- |",
          *id_review, ""]
    review_path.write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {len(rows)} rows to {out_path}; {len(ver_rows)} verification rows to {ver_path}; "
          f"{len(review) + len(id_review)} review lines in {review_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
