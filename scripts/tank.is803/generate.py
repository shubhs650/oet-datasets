#!/usr/bin/env python3
"""Build datasets/rules.tank.json and datasets/preset.wind-girder.json (IS 803:1976) and REVIEW.md from the
committed observations.

Usage:  python -I scripts/tank.is803/generate.py scripts/tank.is803/input/observations.csv datasets \
            scripts/tank.is803/REVIEW.md [--check]

Reads input/observations.csv (extract.py: three readings of the scan) and datasets/section.is.json (only to
list, in REVIEW.md, the Table 7 members that section.is has no row for). With --check nothing is written; the
exit code says whether the committed files are up to date.

Consensus (per number): kept when at least two readings print the same value and agreeing readings
outnumber dissenting ones; verifiedBy 'script:is803-ocr-consensus'. One exception: a formed-plate row
(details E and F, a smooth series in b) read by one reading only is kept when its second difference in b
is within SMOOTH of its neighbours'; verifiedBy 'script:is803-single-reading-smooth'. Everything else is
left out and listed in REVIEW.md. A consensus formed-plate row that is not smooth is kept as printed and
listed in REVIEW.md with the value its neighbours extrapolate to.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSIONS = {"rules.tank": "1.1.0", "preset.wind-girder": "1.0.0"}  # 1.1.0: supported cone roof rules
CHECKED_ON = "2026-12-02"
READINGS = ("textlayer", "ppocr-v3", "ppocr-v6")
SMOOTH = 1.5  # cm3 (values are printed to 0.1, so second differences carry up to 0.4 of rounding): |second difference - mean of the neighbouring second differences|
CONSENSUS, SINGLE = "script:is803-ocr-consensus", "script:is803-single-reading-smooth"
DETAILS = {"A": "TOP ANGLE", "B": "CURB ANGLE", "C": "SINGLE ANGLE", "D": "TWO ANGLES", "E": "FORMED PLATE",
           "F": "FORMED PLATE"}

# rules.tank: key -> (clause, unit, meaning). Order = output order.
RULES = {
    "TOP CURB ANGLE 1": ("6.3.6.2 a", "section", "Minimum top curb angle, tank diameter <= dMaxMm"),
    "TOP CURB ANGLE 2": ("6.3.6.2 b", "section", "Minimum top curb angle, tank diameter <= dMaxMm"),
    "TOP CURB ANGLE 3": ("6.3.6.2 c", "section", "Minimum top curb angle, tank diameter <= dMaxMm"),
    "TOP CURB ANGLE 4": ("6.3.6.2 d", "section", "Minimum top curb angle, larger tanks"),
    "OPEN TOP CURB ANGLE GIRDER DEPTH": ("6.3.8.6", "mm", "Open-top tank: below this depth of the top wind girder, the reduced top curb angle rows apply"),
    "OPEN TOP CURB ANGLE 1": ("6.3.8.6", "section", "Open-top tank, wind girder deeper than the girder depth: top curb angle for shell t <= tMaxMm"),
    "OPEN TOP CURB ANGLE 2": ("6.3.8.6", "section", "Open-top tank, wind girder deeper than the girder depth: top curb angle for shell t > tMinMm"),
    "WIND GIRDER Z COEFFICIENT": ("6.3.8.2", "cm3/m3", "Required section modulus Z (cm3) = value x D^2 x H, D tank diameter (m), H shell height incl. freeboard (m)"),
    "WIND GIRDER DESIGN PRESSURE": ("6.3.8.2", "N/m2", "External pressure (wind + vacuum) the Z formula covers; above it, Z x P / value"),
    "WIND GIRDER SHELL WIDTH": ("6.3.8.3", "x shell t", "Shell width counted in the girder section modulus, below (and above) the attachment"),
    "WIND GIRDER MIN ANGLE": ("6.3.8.5", "section", "Smallest angle in or as a built-up stiffening ring"),
    "WIND GIRDER MIN PLATE THICKNESS": ("6.3.8.5", "mm", "Smallest plate thickness in formed or built-up stiffening rings"),
    "WIND GIRDER WALKWAY WIDTH": ("6.3.8.8", "mm", "Minimum clear width of a girder used as a walkway"),
    "ROOF RAFTER OUTER SPACING": ("6.4.4 e", "mm", "Supported cone roof: maximum rafter spacing in the outer ring, centres measured along the shell circumference"),
    "ROOF RAFTER INNER SPACING": ("6.4.4 e", "mm", "Supported cone roof: maximum rafter spacing on inner rings"),
    "ROOF CENTRE COLUMN ONLY": ("Fig. 9 Note 1", "count", "Supported cone roof: tanks up to dMaxMm diameter have one centre column only (value = column count)"),
    "ROOF GIRDER LENGTH": ("Fig. 9 Note 3", "mm", "Supported cone roof: girder lengths preferably below this, for economical design"),
    "ROOF RAFTER SPAN": ("Fig. 9 Note 4", "mm", "Supported cone roof: rafter length between supports preferably below this, for economical design"),
    "GANGWAY WIDTH": ("7.7.1 d", "mm", "Standard platform and gangway width"),
    "HANDRAIL HEIGHT": ("7.7.1 e", "mm", "Handrail height on open sides of platforms and gangways"),
    "TOE BOARD HEIGHT": ("7.7.1 e", "mm", "Minimum toe board height"),
    "STAIR WIDTH": ("7.7.2 e", "mm", "Standard stair width"),
    "STAIR TREAD WIDTH": ("7.7.2 f", "mm", "Standard tread width (grating or non-slip)"),
    "STAIR RISE": ("7.7.2 h", "mm", "Preferred uniform tread rise"),
    "STAIR MAX ANGLE": ("7.7.2 g", "deg", "Maximum stair angle to the horizontal"),
    "STAIR INNER HANDRAIL CLEARANCE": ("7.7.2 b", "mm", "Spiral stair: handrail on the shell side too when shell-to-stringer clearance exceeds this"),
    "STAIR HANDRAIL HEIGHT MIN": ("7.7.2 j", "mm", "Stair top rail height above the tread nose, lower bound"),
    "STAIR HANDRAIL HEIGHT MAX": ("7.7.2 j", "mm", "Stair top rail height above the tread nose, upper bound"),
    "STAIR RAIL POST SPACING": ("7.7.2 k", "mm", "Maximum railing post spacing along the slope"),
}
RULE_FIELDS = ("dMaxMm", "tMaxMm", "tMinMm", "value", "section")
DISSENT: list[str] = []  # kept rule values that one reading read differently (filled by build_rules)


def read_obs(path: pathlib.Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def consensus(by_reading: dict[str, str]) -> tuple[str | None, int]:
    """(value, agreeing readings) or (None, 0)."""
    if not by_reading:
        return None, 0
    counts = Counter(by_reading.values())
    (v, n), *rest = counts.most_common()
    dissent = sum(c for _, c in rest)
    return (v, n) if n >= 2 and n > dissent else (None, 0)


def group(obs: list[dict], what: str) -> dict[tuple[str, str], dict[str, str]]:
    g: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for o in obs:
        if o["what"] == what:
            g[(o["key"], o["field"])][o["reading"]] = o["value"]
    return g


def src_of(obs: list[dict], what: str, key: str) -> str:
    seen, parts = set(), []
    for o in obs:
        if o["what"] == what and o["key"] == key and (o["reading"], o["srcText"]) not in seen:
            seen.add((o["reading"], o["srcText"]))
            parts.append(f"[{o['reading']}] {o['srcText']}")
    return "; ".join(parts)


def _num(v: str):
    if v == "":
        return None
    f = float(v)
    return int(f) if f.is_integer() and "." not in v else f


def build_rules(obs: list[dict]) -> tuple[list[list], list[str]]:
    g, rows, gaps = group(obs, "rule"), [], []
    for key, (clause, unit, meaning) in RULES.items():
        vals, n_min, ok = {}, 3, True
        for f in RULE_FIELDS:
            if (key, f) not in g:
                continue
            v, n = consensus(g[(key, f)])
            if n == 0:
                ok = False
                gaps.append(f"{key} {f}: readings {g[(key, f)]}")
            elif len(set(g[(key, f)].values())) > 1:
                DISSENT.append(f"{key} {f}: kept {v}; readings {g[(key, f)]}")
            vals[f], n_min = v, min(n_min, n)
        if not ok or not vals:
            continue
        rows.append([key] + [None if vals.get(f) in (None, "") else (vals[f] if f == "section" else _num(vals[f]))
                             for f in RULE_FIELDS]
                    + [unit, f"IS 803:1976 {clause}: {meaning}; {n_min} of 3 readings agree", src_of(obs, "rule", key),
                       CONSENSUS, CHECKED_ON])
    return rows, gaps


def smooth_ok(series: dict[int, float], b: int) -> bool:
    """Second difference at b (needs b-50 and b+50) within SMOOTH of the mean of its neighbours'."""
    def d2(x):
        if all(k in series for k in (x - 50, x, x + 50)):
            return series[x + 50] - 2 * series[x] + series[x - 50]
        return None
    here = d2(b)
    near = [d for d in (d2(b - 50), d2(b + 50)) if d is not None]
    if here is None or not near:
        # end of a series: compare the neighbour's second difference with the one beyond it
        inner = d2(b + 50) if d2(b + 50) is not None else d2(b - 50)
        outer = d2(b + 100) if d2(b + 50) is not None else d2(b - 100)
        return inner is not None and outer is not None and abs(inner - outer) <= SMOOTH
    return abs(here - sum(near) / len(near)) <= SMOOTH


def expected(series: dict[int, float], b: int) -> float | None:
    """Quadratic extrapolation from the three rows before b (or after it at the start of a series)."""
    for s in (-50, 50):
        p = [series.get(b + s * k) for k in (1, 2, 3)]
        if None not in p:
            return round(3 * p[0] - 3 * p[1] + p[2], 1)
    return None


def build_girders(obs: list[dict]) -> tuple[list[list], list[str], list[str]]:
    g, gaps, rough = group(obs, "table"), [], []
    keys = sorted({k for k, _ in g})
    kept: dict[str, dict] = {}
    single: dict[str, dict] = {}
    for key in keys:
        det, member = key.split(" ", 1)
        row = {"detail": det, "member": member, "n": 3}
        state = "kept"
        for f in ("z5", "z6"):
            if (key, f) not in g:
                row[f] = None
                continue
            v, n = consensus(g[(key, f)])
            if n:
                row[f], row["n"] = float(v), min(row["n"], n)
            elif det in "EF" and len(g[(key, f)]) == 1:
                row[f], state = float(next(iter(g[(key, f)].values()))), "single"
            else:
                state = "gap"
                gaps.append(f"{key} {f}: readings {g[(key, f)]}")
        if state == "kept":
            kept[key] = row
        elif state == "single":
            single[key] = row
    # smoothness over each formed-plate series (kept + single-reading rows)
    for det in "EF":
        series = {int(r["member"].split()[1]): r["z6"] for r in list(kept.values()) + list(single.values())
                  if r["detail"] == det}
        for key, r in list(single.items()) + list(kept.items()):
            if r["detail"] != det:
                continue
            b = int(r["member"].split()[1])
            if not smooth_ok(series, b):
                if key in kept:
                    exp = expected(series, b)
                    if exp is not None and abs(exp - r["z6"]) <= 0.5:
                        continue  # a neighbour of the odd row: its own value extrapolates fine
                    rough.append(f"{key}: printed {r['z6']} (readings agree) is off the smooth series"
                                 + (f"; the neighbours' second differences extrapolate to about {exp}" if exp else ""))
                    continue
                gaps.append(f"{key}: single reading {r['z6']} not smooth")
                del single[key]
    rows = []

    def order(k):
        det, member = k.split(" ", 1)
        nums = [int(x) for x in member.replace("ISA ", "").replace("B ", "").split("X")]
        return det, nums

    for key in sorted(list(kept) + list(single), key=order):
        r = kept.get(key) or single[key]
        b = int(r["member"].split()[1]) if r["member"].startswith("B ") else None
        how = (f"{r['n']} of 3 readings agree" if key in kept
               else "one reading; second difference in b smooth with its neighbours")
        rows.append([key, r["detail"], DETAILS[r["detail"]], None if b else r["member"], b, r["z5"], r["z6"],
                     f"IS 803:1976 Table 7 detail {r['detail']} ({DETAILS[r['detail']].lower()}); {how}",
                     src_of(obs, "table", key), CONSENSUS if key in kept else SINGLE, CHECKED_ON])
    return rows, gaps, rough


def captions(obs: list[dict]) -> list[str]:
    """Caption check: each Table 7 detail's printed name, as at least one reading reads it, must match DETAILS."""
    problems = []
    g = group(obs, "caption")
    for det, name in DETAILS.items():
        seen = set(g.get((det, "name"), {}).values())
        if name not in seen:
            problems.append(f"detail {det}: caption {name!r} not found (read {sorted(seen)})")
    return problems


def section_is_labels() -> set[str]:
    d = json.loads((ROOT / "datasets" / "section.is.json").read_text(encoding="utf-8"))
    return {r[d["columns"].index("designation")] for r in d["rows"]}


SOURCE = ("IS 803:1976 'Code of practice for design, fabrication and erection of vertical mild steel cylindrical "
          "welded oil storage tanks' (first revision), Bureau of Indian Standards, as published by "
          "Public.Resource.Org; three readings of the scan (its text layer, PP-OCRv3, PP-OCRv6)")
COMMON = {
    "sourceUrl": "https://law.resource.org/pub/in/bis/S03/is.803.1976.pdf",
    "sourceRevision": "IS 803:1976; retrieved 2026-12-01; sha256 in scripts/tank.is803/sources.json",
    "license": "Indian Standard made public by Public.Resource.Org; factual values extracted with attribution",
    "units": {"mass": "kg", "length": "mm"},
}


def build(obs_path: pathlib.Path) -> tuple[dict[str, dict], str]:
    obs = read_obs(obs_path)
    DISSENT.clear()
    problems = captions(obs)
    if problems:
        raise ValueError("; ".join(problems))
    rules, rule_gaps = build_rules(obs)
    girders, girder_gaps, rough = build_girders(obs)
    files = {
        "rules.tank": {
            "name": "rules.tank", "version": VERSIONS["rules.tank"], "kind": "transcribed",
            "source": f"Tank shell, wind girder and access rules. Source: {SOURCE}", **COMMON,
            "note": "Rules from IS 803:1976 for the tank builder: minimum top curb angle by tank diameter "
                    "(dMaxMm = upper bound of the band, empty = above the last), the wind girder section modulus "
                    "rule Z = c x D^2 x H (cm3, D and H in m) and its limits, supported cone roof rafter spacing, "
                    "column and span guides (6.4.4, Fig. 9), and platform, gangway and stair geometry. `section` = IS 808 angle label as in section.is. Rule text and clause in `basis`.",
            "columns": ["key", *RULE_FIELDS, "unit", "basis", "srcValue", "verifiedBy", "verifiedOn"],
            "rows": rules,
        },
        "preset.wind-girder": {
            "name": "preset.wind-girder", "version": VERSIONS["preset.wind-girder"], "kind": "transcribed",
            "source": f"Section modulus of wind girders (Table 7). Source: {SOURCE}", **COMMON,
            "note": "IS 803:1976 Table 7: section modulus (cm3) of typical wind girder sections including the "
                    "shell width of 6.3.8.3, for shell thickness 5 mm (zCm3Shell5) and 6 mm (zCm3Shell6). "
                    "Details: A top angle, B curb angle, C single angle on brackets, D two angles on brackets "
                    "(member = each angle), E and F formed plate of width bMm (6.3.8.5: plate at least 6 mm). "
                    "Pick the lightest row with Z >= the rules.tank WIND GIRDER Z COEFFICIENT x D^2 x H.",
            "columns": ["key", "detail", "detailName", "member", "bMm", "zCm3Shell5", "zCm3Shell6", "basis",
                        "srcValue", "verifiedBy", "verifiedOn"],
            "rows": girders,
        },
    }
    return files, review_md(files, rule_gaps + girder_gaps, rough)


def review_md(files: dict[str, dict], gaps: list[str], rough: list[str]) -> str:
    labels = section_is_labels()
    wg = files["preset.wind-girder"]
    c = wg["columns"]
    members = sorted({r[c.index("member")] for r in wg["rows"] if r[c.index("member")]})
    rt = files["rules.tank"]
    sections = sorted({r[rt["columns"].index("section")] for r in rt["rows"] if r[rt["columns"].index("section")]})
    missing = sorted({m for m in members + sections if m not in labels})
    single = [r[0] for r in wg["rows"] if r[c.index("verifiedBy")] == SINGLE]
    lines = ["# tank.is803 — review notes", "", "Generated by `generate.py`; do not edit by hand.", "",
             f"- rules.tank: {len(rt['rows'])} rules; preset.wind-girder: {len(wg['rows'])} Table 7 rows.",
             "- Every number is read from the IS 803:1976 scan three ways (text layer, PP-OCRv3, PP-OCRv6) and kept "
             "where readings agree (see generate.py).", "",
             "## Rows to look at", ""]
    look = [f"- {k}: one reading only, kept because the formed-plate series is smooth there." for k in single]
    look += [f"- {x}. Kept as printed; check the scan." for x in rough]
    look += [f"- {x}: the majority reading is kept; check the scan." for x in DISSENT]
    z5, z6 = c.index("zCm3Shell5"), c.index("zCm3Shell6")
    look += [f"- {r[0]}: Z for a 6 mm shell ({r[z6]}) is below Z for a 5 mm shell ({r[z5]}); all readings agree, "
             "so this is as printed." for r in wg["rows"] if r[z5] is not None and r[z6] < r[z5]]
    lines += look or ["- none"]
    lines += ["", "## Left out (readings disagree or too few)", ""]
    lines += [f"- {gp}" for gp in gaps] or ["- none"]
    lines += ["", "## IS 808 labels with no row in section.is", "",
              "The tank builder resolves angle mass by label from section.is; these labels need a row there "
              "(or a user section) before they weigh anything:", ""]
    lines += [f"- {m}" for m in missing] or ["- none"]
    lines += ["", "## Scope and gaps", "",
              "- IS 803:1976 is the 1976 edition (first revision); API 650 is not freely available. Table 7 Z values "
              "are for 5 and 6 mm shells only.",
              "- Formed plates (E, F): the drawing shows lip and web sizes that are not in the text; mass of a "
              "formed plate needs a developed width chosen by the builder.",
              "- Spiral stair and ladder mass are not in IS 803: the stair rows here are geometry (width, tread, "
              "rise, angle, rail height). Ladder and cage kg/m come from preset.ladder.", ""]
    return "\n".join(lines)


def dump(d: dict) -> str:
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--check"]
    if len(args) != 3:
        raise SystemExit(__doc__)
    files, review = build(pathlib.Path(args[0]))
    out, rev = pathlib.Path(args[1]), pathlib.Path(args[2])
    if "--check" in argv:
        ok = all((out / f"{n}.json").exists() and (out / f"{n}.json").read_text(encoding="utf-8") == dump(d)
                 for n, d in files.items()) and rev.exists() and rev.read_text(encoding="utf-8") == review
        print("up to date" if ok else "stale: re-run generate.py")
        return 0 if ok else 1
    for n, d in files.items():
        (out / f"{n}.json").write_text(dump(d), encoding="utf-8")
        print(f"wrote {out / (n + '.json')} ({len(d['rows'])} rows)")
    rev.write_text(review, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
