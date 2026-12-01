#!/usr/bin/env python3
"""Build datasets/pipe.b36.json from the committed observations table.

Usage:
  python -I scripts/pipe.b36/generate.py scripts/pipe.b36/input/observations.csv \
      datasets/pipe.b36.json verification/pipe.b36.json scripts/pipe.b36/REVIEW.md

Rule (no value is typed by hand): a (NPS, schedule) row is kept only when at
least two independent sources print the same wall (within WALL_TOL_IN) and the
same OD (within OD_TOL_IN), and agreeing sources outnumber dissenting ones.
The printed inch text of the highest-precedence agreeing inch source is kept in
srcValue and converted exactly (x 25.4) to mm. Single-source and conflicting
cells are left out and listed in REVIEW.md for a human.

The dataset stores dimensions only; mass is computed by the consumer.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
from collections import defaultdict
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from pipenorm import parse_nps, standard_for  # noqa: E402

NAME = "pipe.b36"
VERSION = "1.0.0"
VERIFIER = "script:pipe-b36-crosscheck"
MM_PER_IN = 25.4
WALL_TOL_IN = 0.0015   # 0.001 in rounding differences (0.187 vs 0.188) still agree
OD_TOL_IN = 0.003      # metric-rounded OD (10.3 mm = 0.4055 in) vs 0.405 in
# Steel plain-end mass, from Tonnage docs/PRD.md section 13: kg/m = 0.02466 (OD - t) t, mm.
STEEL_KG_PER_M = 0.02466
MASS_TOL = 0.005       # docs/DATASETS.md acceptance: kg/m within 0.5 %
KG_PER_M_PER_LB_PER_FT = 0.45359237 / 0.3048

COLUMNS = ["nps", "schedule", "standard", "odMm", "wallMm", "srcValue", "verifiedBy", "verifiedOn"]


def load_observations(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def steel_kg_per_m(od_mm: float, wall_mm: float) -> float:
    return STEEL_KG_PER_M * (od_mm - wall_mm) * wall_mm


def to_mm(inches: float) -> float:
    return round(inches * MM_PER_IN, 4)


def _cluster(values: list[tuple[str, float]], tol: float):
    """Largest group of (source, value) whose values lie within tol of the group's first value."""
    best: list[tuple[str, float]] = []
    for _, v in values:
        grp = [(s, x) for s, x in values if abs(x - v) <= tol]
        if len({s for s, _ in grp}) > len({s for s, _ in best}):
            best = grp
    return best


def consensus(obs: list[dict], precedence: dict[str, int]):
    """Return (accepted, review) lists. Pure function over observation dicts."""
    by_key: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for o in obs:
        by_key[(o["nps"], o["schedule"])][o["source"]].append(o)

    # OD consensus per NPS across all sources
    od_vals: dict[str, dict[str, float]] = defaultdict(dict)
    od_text: dict[tuple[str, str], str] = {}
    for o in obs:
        if o["odIn"]:
            od_vals[o["nps"]].setdefault(o["source"], float(o["odIn"]))
            od_text.setdefault((o["nps"], o["source"]), o["odText"])
    od_ok: dict[str, tuple[float, str, str]] = {}
    od_review = []
    for nps, per_src in od_vals.items():
        grp = _cluster(sorted(per_src.items()), OD_TOL_IN)
        agree = sorted({s for s, _ in grp}, key=lambda s: precedence[s])
        if len(agree) >= 2 and len(agree) > len(per_src) - len(agree):
            inch_srcs = [s for s in agree if not od_text[(nps, s)].endswith("mm")]
            src = inch_srcs[0] if inch_srcs else agree[0]
            text = od_text[(nps, src)]
            val = float(text) if not text.endswith("mm") else round(float(text[:-3]) / MM_PER_IN, 4)
            od_ok[nps] = (val, text, src)
        else:
            od_review.append((nps, "OD", {s: v for s, v in per_src.items()}))

    accepted, review = [], list(od_review)
    for (nps, sched), per_src in sorted(by_key.items(), key=lambda kv: (parse_nps(kv[0][0]), kv[0][1])):
        vals = []
        for s, lst in per_src.items():
            distinct = {round(float(o["wallIn"]), 5) for o in lst}
            if len(distinct) > 1:
                continue  # a source contradicting itself carries no vote
            vals.append((s, float(lst[0]["wallIn"])))
        sources = sorted({s for s, _ in vals}, key=lambda s: precedence[s])
        grp = _cluster(sorted(vals), WALL_TOL_IN)
        agree = sorted({s for s, _ in grp}, key=lambda s: precedence[s])
        dissent = [s for s in sources if s not in agree]
        if len(agree) < 2 or len(agree) <= len(dissent) or nps not in od_ok:
            reason = ("single source" if len(sources) == 1 else
                      "no OD consensus" if nps not in od_ok else "sources disagree")
            review.append((nps, sched, {s: per_src[s][0]["wallText"] for s in per_src}, reason))
            continue
        # printed text: majority among agreeing inch sources, ties by precedence
        texts = [(s, per_src[s][0]["wallText"]) for s in agree if not per_src[s][0]["wallText"].endswith("mm")]
        if texts:
            counts = defaultdict(int)
            for _, t in texts:
                counts[float(t)] += 1
            top = max(counts.values())
            chosen_src, chosen_text = next((s, t) for s, t in texts if counts[float(t)] == top)
            wall_in = float(chosen_text)
        else:
            chosen_src = agree[0]
            chosen_text = per_src[chosen_src][0]["wallText"]
            wall_in = round(float(chosen_text[:-3]) / MM_PER_IN, 4)
        od_in, od_txt, od_src = od_ok[nps]
        accepted.append({
            "nps": nps, "schedule": sched, "odIn": od_in, "wallIn": wall_in,
            "odText": od_txt, "odSource": od_src, "wallText": chosen_text, "wallSource": chosen_src,
            "agree": agree, "dissent": {s: per_src[s][0]["wallText"] for s in dissent},
            "obs": {s: per_src[s][0] for s in agree},
        })
    return accepted, review


def _sched_sort(s: str):
    order = ["5", "5S", "10", "10S", "20", "30", "STD", "40", "40S", "60", "XS", "80", "80S",
             "100", "120", "140", "160", "XXS"]
    return order.index(s) if s in order else len(order)


def build(obs: list[dict], manifest: dict):
    precedence = {s["id"]: s["precedence"] for s in manifest["sources"]}
    accepted, review = consensus(obs, precedence)
    accepted.sort(key=lambda a: (parse_nps(a["nps"]), _sched_sort(a["schedule"])))
    rows, ver_rows, mass_dev, combined_only = [], [], [], []
    for a in accepted:
        od_mm, wall_mm = to_mm(a["odIn"]), to_mm(a["wallIn"])
        od_txt = a["odText"] if a["odText"].endswith("mm") else f'{a["odText"]} in'
        wall_txt = a["wallText"] if a["wallText"].endswith("mm") else f'{a["wallText"]} in'
        src = f'OD {od_txt} [{a["odSource"]}]; t {wall_txt} [{a["wallSource"]}]; agree: {"+".join(a["agree"])}'
        rows.append([a["nps"], a["schedule"], standard_for(a["schedule"]), od_mm, wall_mm, src,
                     VERIFIER, manifest["retrieved"]])
        computed = steel_kg_per_m(od_mm, wall_mm)
        # second-source verification row: first agreeing source other than the wall source,
        # preferring one that publishes a mass
        others = [s for s in a["agree"] if s != a["wallSource"]]
        others.sort(key=lambda s: (a["obs"][s]["massKgPerM"] == "",))
        o = a["obs"][others[0]]
        pub = float(o["massKgPerM"]) if o["massKgPerM"] else None
        ver_rows.append([a["nps"], a["schedule"], round(float(o["odIn"]) * MM_PER_IN, 3),
                         round(float(o["wallIn"]) * MM_PER_IN, 3),
                         None if pub is None else round(pub, 3), o["source"]])
        for s, ob in a["obs"].items():
            if ob["massKgPerM"]:
                p = float(ob["massKgPerM"])
                if not mass_agrees(computed, p, ob["massText"]):
                    mass_dev.append((a["nps"], a["schedule"], s, ob["massText"], round(computed, 3),
                                     (computed - p) / p))
        if re.fullmatch(r"\d+S", a["schedule"]) and all(
                ob["designations"].startswith("col:") and "/" in ob["designations"]
                for ob in a["obs"].values()):
            combined_only.append(a)
    return rows, ver_rows, review, mass_dev, combined_only


def mass_agrees(computed: float, published: float, printed: str) -> bool:
    """Within 0.5 %, or within half a unit of the last digit the source printed."""
    num = printed.split()[0] if printed else ""
    decimals = len(num.split(".")[1]) if "." in num else 0
    unit = 10 ** -decimals * (KG_PER_M_PER_LB_PER_FT if printed.endswith("lb/ft") else 1)
    return abs(computed - published) <= max(MASS_TOL * published, unit / 2 + 1e-9)


def dataset_json(rows, manifest) -> dict:
    return {
        "name": NAME,
        "version": VERSION,
        "kind": "computed",
        "source": ("ASME B36.10M / B36.19M pipe OD and wall by NPS and schedule, extracted by "
                   "scripts/pipe.b36 from six public tables; a row is kept only where at least two agree"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/pipe.b36/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}",
        "license": "Dimensional facts; per-source attribution in scripts/pipe.b36/SOURCE.md",
        "unitsIn": "in",
        "units": {"length": "mm"},
        "note": ("Dimensions only. Consumers compute mass: kg/m = pi * rho * (OD - t) * t "
                 "(steel 0.02466 (OD - t) t with mm). mm = published inch value x 25.4 exactly. "
                 "NPS labels: '1/8', '1-1/4', '24'. One row per designation, so STD and 40 both appear "
                 "where they share a wall."),
        "columns": COLUMNS,
        "rows": rows,
    }


def verification_json(ver_rows, manifest) -> dict:
    return {
        "name": f"{NAME}.verification",
        "dataset": NAME,
        "version": VERSION,
        "note": ("Second-source values for every pipe.b36 row: the agreeing source other than the one "
                 "whose text was kept. massKgPerM is that source's published plain-end mass where it "
                 "prints one (tubingchina lb/ft converted exactly; engineeringtoolbox kg/m)."),
        "retrieved": manifest["retrieved"],
        "columns": ["nps", "schedule", "odMm", "wallMm", "massKgPerM", "source"],
        "rows": ver_rows,
    }


def review_md(rows, review, mass_dev, rejected_path, combined_only=()) -> str:
    out = ["# pipe.b36 extraction review", "",
           "Generated by `scripts/pipe.b36/generate.py`. Rows below were **left out** of "
           "`datasets/pipe.b36.json` (or are flagged) and need a human with the standard or a "
           "further source.", "",
           f"Kept: {len(rows)} rows. Left out: {sum(1 for r in review if r[1] != 'OD')} cells, "
           f"{sum(1 for r in review if r[1] == 'OD')} NPS without OD consensus.", ""]
    out += ["## Left out", "", "| NPS | schedule | reason | values by source |", "| --- | --- | --- | --- |"]
    for r in review:
        if r[1] == "OD":
            vals = ", ".join(f"{s}: {v:.4f} in" for s, v in sorted(r[2].items()))
            out.append(f"| {r[0]} | (OD) | no OD consensus | {vals} |")
        else:
            vals = ", ".join(f"{s}: {v}" for s, v in sorted(r[2].items()))
            out.append(f"| {r[0]} | {r[1]} | {r[3]} | {vals} |")
    out += ["", "## Kept rows with a dissenting source", "", "| NPS | schedule | kept | dissent |",
            "| --- | --- | --- | --- |"]
    out += ["", "## Published mass outside 0.5 % of 0.02466 (OD - t) t (and outside the printed rounding)", "",
            "| NPS | schedule | source | published | computed kg/m | deviation |", "| --- | --- | --- | --- | --- | --- |"]
    for nps, s, src, txt, comp, dev in mass_dev:
        out.append(f"| {nps} | {s} | {src} | {txt} | {comp} | {dev * 100:+.2f} % |")
    out += ["", "## Stainless (S) rows named only through combined column headers", "",
            "Each source that supports these rows prints the S designation only in a column header that "
            "also names a carbon-steel designation (e.g. '40s & Std'), so the S size range is not "
            "independently confirmed. The wall equals the carbon-steel designation's wall.", "",
            "| NPS | schedule | wall | sources |", "| --- | --- | --- | --- |"]
    for a in combined_only:
        out.append(f'| {a["nps"]} | {a["schedule"]} | {a["wallText"]} | {"+".join(a["agree"])} |')
    if rejected_path.exists():
        out += ["", "## Cells rejected by extract.py", "", "```", rejected_path.read_text().strip(), "```"]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    obs_path, out_path, ver_path, review_path = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    obs = load_observations(obs_path)
    rows, ver_rows, review, mass_dev, combined_only = build(obs, manifest)
    # dissent table rows are inserted after the header written in review_md
    md = review_md(rows, review, mass_dev, obs_path.with_name("rejected.csv"), combined_only)
    dissent_lines = []
    precedence = {s["id"]: s["precedence"] for s in manifest["sources"]}
    for a in sorted(consensus(obs, precedence)[0], key=lambda a: (parse_nps(a["nps"]), _sched_sort(a["schedule"]))):
        if a["dissent"]:
            d = ", ".join(f"{s}: {t}" for s, t in sorted(a["dissent"].items()))
            dissent_lines.append(f'| {a["nps"]} | {a["schedule"]} | {a["wallText"]} ({"+".join(a["agree"])}) | {d} |')
    marker = "| NPS | schedule | kept | dissent |\n| --- | --- | --- | --- |\n"
    md = md.replace(marker, marker + "".join(l + "\n" for l in dissent_lines))
    for p, payload in ((out_path, dataset_json(rows, manifest)), (ver_path, verification_json(ver_rows, manifest))):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_dump(payload), encoding="utf-8")
    review_path.write_text(md, encoding="utf-8")
    left = sum(1 for r in review if r[1] != "OD")
    print(f"wrote {len(rows)} rows to {out_path}; {len(ver_rows)} verification rows to {ver_path}; "
          f"{left} cells left out and {len(mass_dev)} mass deviations listed in {review_path}")
    return 0


def _dump(payload: dict) -> str:
    """JSON with one dataset row per line (diff-friendly, deterministic)."""
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv))
