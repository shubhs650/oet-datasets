#!/usr/bin/env python3
"""Build datasets/fitting.b169.json from the committed observations table.

Usage:
  python -I scripts/fitting.b169/generate.py scripts/fitting.b169/input/observations.csv \
      datasets/fitting.b169.json verification/fitting.b169.json scripts/fitting.b169/REVIEW.md

Rule (no value is typed by hand): a (kind, NPS, schedule) weight is kept only when at least two
sources agree and agreeing sources outnumber dissenting ones. Vendor weights are approximate, so two
printed weights agree when they differ by at most REL_TOL (7.5 %) of the larger plus half of each source's
printed resolution. The kept weight is the highest-precedence agreeing source's printed value.

Designations that share a wall: a fitting's weight follows its wall, so where datasets/pipe.b36.json
gives two designations the same wall at an NPS (STD = 40 up to NPS 10, XS = 80 up to NPS 8), a
source's weight for one also counts for the other, when that source prints none for it. A row is never
made from such evidence alone: at least one agreeing source must print the designation itself.

One vote per source and cell; a source printing two different weights for one cell has no vote.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
from inchfrac import parse_inch  # noqa: E402

NAME = "fitting.b169"
VERSION = "1.0.0"
VERIFIER = "script:fitting-b169-crosscheck"
REL_TOL = 0.075  # vendors' approximate weights differ by a few %; see SOURCE.md
KINDS = ["elbow90", "elbow45", "tee", "cap", "returnBend"]
SCHEDULES = ["STD", "40", "XS", "80", "160", "XXS"]
COLUMNS = ["kind", "nps", "schedule", "massKg", "srcValue", "verifiedBy", "verifiedOn"]


def load_observations(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def pipe_walls(path) -> dict[tuple[str, str], float]:
    d = json.loads(pathlib.Path(path).read_text())
    c = d["columns"]
    return {(r[c.index("nps")], r[c.index("schedule")]): r[c.index("wallMm")] for r in d["rows"]}


def agree(m1: float, h1: float, m2: float, h2: float) -> bool:
    return abs(m1 - m2) <= REL_TOL * max(m1, m2) + h1 + h2 + 1e-12


def _votes(obs_cell: list[dict]) -> dict[str, dict]:
    """One observation per source; a source contradicting itself is dropped."""
    per = defaultdict(list)
    for o in obs_cell:
        per[o["source"]].append(o)
    out = {}
    for s, lst in per.items():
        if len({round(float(o["massKg"]), 6) for o in lst}) == 1:
            out[s] = lst[0]
    return out


def consensus(obs: list[dict], precedence: dict[str, int], walls: dict):
    """Return (accepted, review). Pure function over observation dicts."""
    cells = defaultdict(list)
    for o in obs:
        cells[(o["kind"], o["nps"], o["schedule"])].append(o)
    accepted, review = [], []
    for kind, nps, sched in sorted(cells, key=lambda k: (KINDS.index(k[0]) if k[0] in KINDS else 99,
                                                         parse_inch(k[1]), _sched_sort(k[2]))):
        direct = _votes(cells[(kind, nps, sched)])
        voters = dict(direct)
        via = {}
        w = walls.get((nps, sched))
        if w is not None:
            for other in SCHEDULES:
                if other == sched or walls.get((nps, other)) != w:
                    continue
                for s, o in _votes(cells.get((kind, nps, other), [])).items():
                    if s not in voters and s not in {x["source"] for x in cells[(kind, nps, sched)]}:
                        voters[s] = o
                        via[s] = other
        order = sorted(voters, key=lambda s: precedence[s])
        best = _largest_clique(order, voters, direct)
        dissent = {s: voters[s]["text"] for s in order if s not in best}
        values = {s: voters[s]["text"] + (f" ({via[s]})" if s in via else "") for s in order}
        if len(voters) == 1 or (len(best) < 2 and len(voters) <= 1):
            review.append({"kind": kind, "nps": nps, "schedule": sched, "reason": "single source", "values": values})
            continue
        if len(best) < 2 or len(best) <= len(dissent):
            review.append({"kind": kind, "nps": nps, "schedule": sched, "reason": "sources disagree", "values": values})
            continue
        top = voters[best[0]]
        accepted.append({"kind": kind, "nps": nps, "schedule": sched, "massKg": round(float(top["massKg"]), 4),
                         "text": top["text"], "source": best[0], "agree": best,
                         "via": {s: via[s] for s in best if s in via}, "dissent": dissent,
                         "obs": {s: voters[s] for s in best}})
    return accepted, review


def _largest_clique(order: list[str], voters: dict, direct: dict) -> list[str]:
    """Largest set of sources whose weights all agree pairwise and that holds at least one source
    printing the designation itself; ties go to the set whose members rank highest by precedence.
    The result is in precedence order, led by a direct source (whose value is kept)."""
    from itertools import combinations

    def ok(a, b):
        va, vb = voters[a], voters[b]
        return agree(float(va["massKg"]), float(va["halfResKg"]), float(vb["massKg"]), float(vb["halfResKg"]))
    for n in range(len(order), 0, -1):
        for grp in combinations(order, n):  # combinations keep precedence order, best-ranked first
            if any(s in direct for s in grp) and all(ok(a, b) for a, b in combinations(grp, 2)):
                lead = next(s for s in grp if s in direct)
                return [lead] + [s for s in grp if s != lead]
    return []


def _sched_sort(s: str) -> int:
    return SCHEDULES.index(s) if s in SCHEDULES else len(SCHEDULES)


def sanity(accepted) -> list[str]:
    """Kept rows breaking monotonic expectations (mass grows with NPS and wall; 45 < 90 deg elbow)."""
    by = {(a["kind"], a["nps"], a["schedule"]): a for a in accepted}
    out = []
    series = defaultdict(list)
    for a in accepted:
        series[(a["kind"], a["schedule"])].append(a)
    for (kind, s), lst in series.items():
        lst.sort(key=lambda a: parse_inch(a["nps"]))
        for a, b in zip(lst, lst[1:]):
            if b["massKg"] < a["massKg"]:
                out.append(f"{kind} {s}: NPS {b['nps']} ({b['massKg']} kg) lighter than NPS {a['nps']} ({a['massKg']} kg)")
    for (kind, nps, s), a in by.items():
        e90 = by.get(("elbow90", nps, s))
        if kind == "elbow45" and e90 and a["massKg"] >= e90["massKg"]:
            out.append(f"elbow45 {nps} {s} ({a['massKg']} kg) not lighter than elbow90 ({e90['massKg']} kg)")
        std = by.get((kind, nps, "STD"))
        if s == "XS" and std and a["massKg"] <= std["massKg"]:
            out.append(f"{kind} {nps} XS ({a['massKg']} kg) not heavier than STD ({std['massKg']} kg)")
    return out


def build(obs, precedence, walls, retrieved=""):
    """Return (rows, review, verification rows). Rows failing sanity() are left out (listed in review)."""
    accepted, review = consensus(obs, precedence, walls)
    bad = set()
    for _ in range(5):  # drop sanity offenders until stable (an outlier can make a neighbour look wrong)
        issues = sanity([a for a in accepted if id(a) not in bad])
        if not issues:
            break
        newly = _offenders([a for a in accepted if id(a) not in bad])
        if not newly:
            break
        bad |= newly
    rows, ver = [], []
    for a in accepted:
        if id(a) in bad:
            review.append({"kind": a["kind"], "nps": a["nps"], "schedule": a["schedule"],
                           "reason": "fails sanity check (see below)", "values": {s: o["text"] for s, o in a["obs"].items()}})
            continue
        agree_txt = "+".join(s + (f"({a['via'][s]})" if s in a["via"] else "") for s in a["agree"])
        rows.append([a["kind"], a["nps"], a["schedule"], a["massKg"],
                     f"{a['text']} [{a['source']}]; agree: {agree_txt}", VERIFIER, retrieved])
        second = a["obs"][a["agree"][1]]
        ver.append([a["kind"], a["nps"], a["schedule"], round(float(second["massKg"]), 4),
                    round(float(second["halfResKg"]), 6), second["text"], a["agree"][1],
                    round(float(a["obs"][a["source"]]["halfResKg"]), 6)])
    return rows, review, ver


def _offenders(accepted) -> set:
    """Rows to drop for sanity: within a series, a row heavier than both neighbours' later rows
    or lighter than earlier ones; elbow45 not lighter than elbow90 (the 45 is dropped)."""
    by = {(a["kind"], a["nps"], a["schedule"]): a for a in accepted}
    out = set()
    series = defaultdict(list)
    for a in accepted:
        series[(a["kind"], a["schedule"])].append(a)
    for lst in series.values():
        lst.sort(key=lambda a: parse_inch(a["nps"]))
        for i, a in enumerate(lst):
            later = [b["massKg"] for b in lst[i + 1:]]
            earlier = [b["massKg"] for b in lst[:i]]
            # spike: heavier than every larger size, or dip: lighter than every smaller size
            if (later and a["massKg"] > max(later)) or (earlier and a["massKg"] < min(earlier)):
                out.add(id(a))
    for (kind, nps, s), a in by.items():
        e90 = by.get(("elbow90", nps, s))
        if kind == "elbow45" and e90 and a["massKg"] >= e90["massKg"]:
            out.add(id(a))
        std = by.get((kind, nps, "STD"))
        if s == "XS" and std and a["massKg"] <= std["massKg"]:
            out.add(id(a))
            out.add(id(std))
    return out


def dataset_json(rows, manifest) -> dict:
    return {
        "name": NAME,
        "version": VERSION,
        "kind": "transcribed",
        "source": ("ASME B16.9 butt-weld fitting approximate weights (90 and 45 deg long-radius elbows, straight "
                   "tees, caps, 180 deg long-radius returns) by NPS and schedule, extracted by scripts/fitting.b169 "
                   "from four public vendor tables; a weight is kept only where at least two agree within 7.5 %"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/fitting.b169/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}",
        "license": "Factual data; per-source attribution in scripts/fitting.b169/SOURCE.md",
        "unitsIn": "lb, kg",
        "units": {"mass": "kg"},
        "note": ("Approximate carbon-steel weights as vendors publish them (vendors differ by a few %). kind: "
                 "elbow90 = 90 deg LR, elbow45 = 45 deg LR, tee = straight (equal) tee, cap, returnBend = 180 deg "
                 "LR return. massKg = printed lb x 0.45359237 (or printed kg), the highest-precedence agreeing "
                 "source's value; srcValue gives the printed text and the agreeing sources ('source(STD)' = that "
                 "source's STD weight counted for a designation with the same pipe wall). Reducers and reducing "
                 "tees are not included (two sizes per row)."),
        "columns": COLUMNS,
        "rows": rows,
    }


def verification_json(ver, manifest) -> dict:
    return {
        "name": f"{NAME}.verification",
        "dataset": NAME,
        "version": VERSION,
        "note": ("Second-source weight for every fitting.b169 row: the next agreeing source after the kept one, "
                 "with half its printed resolution (and the kept source's) in kg."),
        "retrieved": manifest["retrieved"],
        "columns": ["kind", "nps", "schedule", "massKg", "halfResKg", "text", "source", "keptHalfResKg"],
        "rows": ver,
    }


def review_md(rows, review, accepted, issues) -> str:
    out = ["# fitting.b169 extraction review", "",
           "Generated by `scripts/fitting.b169/generate.py`. Cells below were **left out** of "
           "`datasets/fitting.b169.json` or are flagged, and need a human with a manufacturer's catalogue "
           "or a further source.", "",
           f"Kept: {len(rows)} rows. Left out: {len(review)} cells.", "",
           "## Left out", "", "| kind | NPS | schedule | reason | values by source |", "| --- | --- | --- | --- | --- |"]
    for r in review:
        vals = "; ".join(f"{s}: {v}" for s, v in r["values"].items())
        out.append(f"| {r['kind']} | {r['nps']} | {r['schedule']} | {r['reason']} | {vals} |")
    out += ["", "## Sanity check (before dropping offenders)", ""]
    out += [f"- {i}" for i in issues] or ["- none"]
    out += ["", "## Kept with a dissenting source", "", "| kind | NPS | schedule | kept | agree | dissent |",
            "| --- | --- | --- | --- | --- | --- |"]
    kept = {(r[0], r[1], r[2]) for r in rows}
    for a in accepted:
        if a["dissent"] and (a["kind"], a["nps"], a["schedule"]) in kept:
            d = "; ".join(f"{s}: {t}" for s, t in a["dissent"].items())
            out.append(f"| {a['kind']} | {a['nps']} | {a['schedule']} | {a['text']} | {'+'.join(a['agree'])} | {d} |")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    obs_path, out_path, ver_path, review_path = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    precedence = {s["id"]: s["precedence"] for s in manifest["sources"]}
    walls = pipe_walls(ROOT / "datasets" / "pipe.b36.json")
    obs = load_observations(obs_path)
    rows, review, ver = build(obs, precedence, walls, manifest["retrieved"])
    accepted, _ = consensus(obs, precedence, walls)
    for p, payload in ((out_path, dataset_json(rows, manifest)), (ver_path, verification_json(ver, manifest))):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_dump(payload), encoding="utf-8")
    review_path.write_text(review_md(rows, review, accepted, sanity(accepted)), encoding="utf-8")
    print(f"wrote {len(rows)} rows to {out_path}; {len(ver)} verification rows to {ver_path}; "
          f"{len(review)} cells left out, listed in {review_path}")
    return 0


def _dump(payload: dict) -> str:
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv))
