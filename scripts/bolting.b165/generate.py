#!/usr/bin/env python3
"""Build datasets/bolting.b165.json from the committed observations table.

Usage:
  python -I scripts/bolting.b165/generate.py scripts/bolting.b165/input/observations.csv \
      datasets/bolting.b165.json verification/bolting.b165.json scripts/bolting.b165/REVIEW.md

Rule (no value is typed by hand). Per flange (NPS, class):
- bolt count and bolt diameter: kept when at least two sources print the same value and agreeing
  sources outnumber dissenting ones;
- stud length (raised face): sources print lengths on different bases (gasket allowance, point
  heights), so lengths within LENGTH_WINDOW_IN of each other agree; the longest agreeing length is
  kept (a stud that fits every agreeing basis). Same majority rule.
Per bolt size, heavy hex nut width across flats F and thickness H (ASME B18.2.2 basic) must agree
exactly in at least two sources. A row is written only when all of the above hold.

A source votes once per cell: its files are pooled; a source whose files contradict each other
(beyond the length window) carries no vote. sources.json 'votes' bars a file from some fields.

The dataset stores dimensions only (oet-datasets CLAUDE.md); consumers compute mass:
stud kg = rho * pi/4 * d^2 * L, nut kg = rho * (sqrt(3)/2 * F^2 - pi/4 * d^2) * H.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys
from collections import defaultdict
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from inchfrac import parse_inch  # noqa: E402

NAME = "bolting.b165"
VERSION = "1.0.0"
VERIFIER = "script:bolting-b165-crosscheck"
MM_PER_IN = 25.4
LB_KG = 0.45359237
LENGTH_WINDOW_IN = Fraction(1, 4)
STEEL = 7850  # kg/m3, Tonnage PRD section 13 carbon steel (used only for the verification check)
NUT_TOL = 0.12  # published nut weights vs the hex-prism formula

COLUMNS = ["nps", "cls", "count", "boltDia", "boltDiaMm", "studLenMm", "nutAfMm", "nutHMm",
           "srcValue", "verifiedBy", "verifiedOn"]


def load_observations(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def mm(inches: Fraction | float) -> float:
    return round(float(inches) * MM_PER_IN, 4)


def stud_kg(d_mm: float, l_mm: float, rho: float) -> float:
    return rho * math.pi / 4 * d_mm ** 2 * l_mm * 1e-9


def nut_kg(f_mm: float, h_mm: float, d_mm: float, rho: float) -> float:
    return rho * (math.sqrt(3) / 2 * f_mm ** 2 - math.pi / 4 * d_mm ** 2) * h_mm * 1e-9


def _ordered(sources, precedence):
    return sorted(sources, key=lambda s: precedence[s])


def vote(values: dict[str, str], precedence: dict[str, int]) -> dict:
    """Exact-match vote over one value per source."""
    if not values:
        return {"value": None, "reason": "no source", "agree": [], "dissent": {}}
    groups = defaultdict(list)
    for s, v in values.items():
        groups[v].append(s)
    best = max(groups.items(), key=lambda kv: (len(kv[1]), -min(precedence[s] for s in kv[1])))
    agree = _ordered(best[1], precedence)
    dissent = {s: v for s, v in values.items() if s not in agree}
    if len(values) == 1:
        return {"value": None, "reason": "single source", "agree": agree, "dissent": dissent}
    if len(agree) < 2 or len(agree) <= len(dissent):
        return {"value": None, "reason": "sources disagree", "agree": agree, "dissent": dissent}
    return {"value": best[0], "reason": "", "agree": agree, "dissent": dissent}


def vote_window(values: dict[str, str], precedence: dict[str, int], window=LENGTH_WINDOW_IN) -> dict:
    """Vote where values within `window` agree; the longest agreeing value is kept."""
    if not values:
        return {"value": None, "reason": "no source", "agree": [], "dissent": {}}
    num = {s: parse_inch(v) for s, v in values.items()}
    best: list[str] = []
    for lo in sorted(set(num.values())):
        grp = [s for s, x in num.items() if lo <= x <= lo + window]
        key = (len(grp), -min(precedence[s] for s in grp))
        if not best or key > (len(best), -min(precedence[s] for s in best)):
            best = grp
    agree = _ordered(best, precedence)
    dissent = {s: v for s, v in values.items() if s not in agree}
    if len(values) == 1:
        return {"value": None, "reason": "single source", "agree": agree, "dissent": dissent}
    if len(agree) < 2 or len(agree) <= len(dissent):
        return {"value": None, "reason": "sources disagree", "agree": agree, "dissent": dissent}
    top = max(agree, key=lambda s: (num[s], -precedence[s]))
    return {"value": values[top], "reason": "", "agree": agree, "dissent": dissent,
            "spread": sorted({values[s] for s in agree}, key=parse_inch)}


def votes(obs: list[dict], precedence: dict[str, int], restrictions=None) -> dict:
    """{(item, key, field): vote}. restrictions: {(source, file): [fields the file may vote on]}."""
    restrictions = restrictions or {}
    cells: dict[tuple, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    for o in obs:
        allowed = restrictions.get((o["source"], o.get("file", "")))
        if allowed is not None and o["field"] not in allowed:
            continue
        cells[(o["item"], o["key"], o["field"])][o["source"]].add(o["value"])
    out = {}
    for cell, per_src in cells.items():
        field = cell[2]
        values = {}
        for s, vs in per_src.items():
            if len(vs) == 1:
                values[s] = next(iter(vs))
            elif field == "length":
                nums = sorted(vs, key=parse_inch)
                if parse_inch(nums[-1]) - parse_inch(nums[0]) <= LENGTH_WINDOW_IN:
                    values[s] = nums[-1]
        out[cell] = (vote_window if field == "length" else vote)(values, precedence)
        out[cell]["all"] = {s: sorted(vs, key=lambda v: parse_inch(v) if field != "lb" else float(v))
                            for s, vs in per_src.items()}
    return out


def restrictions_of(manifest: dict) -> dict:
    return {(s["id"], f["file"]): f["votes"] for s in manifest["sources"] for f in s["files"] if "votes" in f}


def _sort_key(key: str):
    nps, cls = key.split("|")
    return (parse_inch(nps), int(cls))


def build(obs: list[dict], precedence: dict[str, int], retrieved: str = "", restrictions=None):
    """Return (rows, review, verification). Pure function over observation dicts."""
    v = votes(obs, precedence, restrictions)
    review, rows, ver = [], [], []
    flange_keys = sorted({k for (item, k, _f) in v if item == "flange"}, key=_sort_key)
    for key in flange_keys:
        cells = {f: v.get(("flange", key, f)) for f in ("count", "dia", "length")}
        missing = [f for f, c in cells.items() if c is None or c["value"] is None]
        for f in missing:
            c = cells[f]
            review.append({"key": key, "field": f, "reason": c["reason"] if c else "no source",
                           "values": c["all"] if c else {}})
        if missing:
            continue
        dia = cells["dia"]["value"]
        nut = {f: v.get(("nut", dia, f)) for f in ("F", "H")}
        bad = [f for f, c in nut.items() if c is None or c["value"] is None]
        if bad:
            review.append({"key": key, "field": "nut " + "/".join(bad),
                           "reason": f"no nut consensus for {dia} in", "values": {}})
            continue
        nps, cls = key.split("|")
        d_in, l_in = parse_inch(dia), parse_inch(cells["length"]["value"])
        f_in, h_in = parse_inch(nut["F"]["value"]), parse_inch(nut["H"]["value"])
        c, d, ln = cells["count"], cells["dia"], cells["length"]
        src = (f'{c["value"]} x {dia} in [{"+".join(c["agree"])}'
               f'{"" if d["agree"] == c["agree"] else "; dia " + "+".join(d["agree"])}]; '
               f'L {ln["value"]} in RF [{"+".join(ln["agree"])}'
               f'{"; printed " + ", ".join(ln["spread"]) if len(ln["spread"]) > 1 else ""}]; '
               f'nut F {nut["F"]["value"]} H {nut["H"]["value"]} in '
               f'[{"+".join(sorted(set(nut["F"]["agree"]) & set(nut["H"]["agree"]), key=lambda s: precedence[s]))}]')
        rows.append([nps, int(cls), int(c["value"]), dia, mm(d_in), mm(l_in), mm(f_in), mm(h_in),
                     src, VERIFIER, retrieved])
        # second source: the first agreeing length source other than the kept one's top source
        second = [s for s in ln["agree"] if s != ln["agree"][0]][0]
        lb = v.get(("nut", dia, "lb"))
        pub = float(lb["all"]["engineersedge"][0]) if lb and "engineersedge" in lb["all"] else None
        ver.append([nps, int(cls), int(c["value"]), dia,
                    mm(max(parse_inch(x) for x in ln["all"][second])), pub, second])
    return rows, review, ver


def nut_check(obs, precedence, restrictions=None):
    """[(size, published lb, computed kg)] for every nut size with F/H consensus and a printed weight."""
    v = votes(obs, precedence, restrictions)
    out = []
    sizes = sorted({k for (item, k, f) in v if item == "nut"}, key=parse_inch)
    for size in sizes:
        f, h, lb = (v.get(("nut", size, x)) for x in ("F", "H", "lb"))
        if not (f and h and lb and f["value"] and h["value"]):
            continue
        pub = float(next(iter(lb["all"].values()))[0])
        comp = nut_kg(mm(parse_inch(f["value"])), mm(parse_inch(h["value"])), mm(parse_inch(size)), STEEL)
        out.append([size, pub, round(comp, 4)])
    return out


def dataset_json(rows, manifest) -> dict:
    return {
        "name": NAME,
        "version": VERSION,
        "kind": "computed",
        "source": ("ASME B16.5 flange bolting (stud count, diameter, raised-face stud length by NPS and class) "
                   "and ASME B18.2.2 heavy hex nut dimensions, extracted by scripts/bolting.b165 from public "
                   "tables; a value is kept only where at least two sources agree"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/bolting.b165/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}",
        "license": "Dimensional facts; per-source attribution in scripts/bolting.b165/SOURCE.md",
        "unitsIn": "in",
        "units": {"length": "mm"},
        "note": ("Dimensions only; consumers compute mass with the bolting material density rho: "
                 "stud kg = rho * pi/4 * boltDiaMm^2 * studLenMm * 1e-9 (full-diameter rod; threads ignored), "
                 "nut kg = rho * (sqrt(3)/2 * nutAfMm^2 - pi/4 * boltDiaMm^2) * nutHMm * 1e-9 (heavy hex, "
                 "basic dimensions); a joint has count studs and 2 x count nuts. studLenMm is the raised-face "
                 "length; where sources print lengths within 1/4 in of each other the longest is kept "
                 "(srcValue lists them). mm = inch x 25.4 exactly. boltDia is the inch size label."),
        "columns": COLUMNS,
        "rows": rows,
    }


def verification_json(ver, nuts, manifest) -> dict:
    return {
        "name": f"{NAME}.verification",
        "dataset": NAME,
        "version": VERSION,
        "note": ("Second-source values for every bolting.b165 row: count and diameter as voted, and the stud "
                 "length a second agreeing source prints (within 1/4 in of the kept length). nutLbPublished is "
                 "Engineers Edge's approximate weight per heavy hex nut. 'nuts' compares those weights with "
                 "the hex-prism formula at 7850 kg/m3."),
        "retrieved": manifest["retrieved"],
        "columns": ["nps", "cls", "count", "boltDia", "studLenMm", "nutLbPublished", "source"],
        "rows": ver,
        "nuts": {"columns": ["size", "publishedLb", "computedKg"], "rows": nuts},
    }


def review_md(rows, review, nuts, votes_) -> str:
    out = ["# bolting.b165 extraction review", "",
           "Generated by `scripts/bolting.b165/generate.py`. Cells below were **left out** of "
           "`datasets/bolting.b165.json` or are flagged, and need a human with ASME B16.5 / B18.2.2 or a "
           "further source.", "",
           f"Kept: {len(rows)} flange rows. Left out: {len({r['key'] for r in review})} flange sizes.", "",
           "## Left out", "", "| NPS\\|class | field | reason | values by source |", "| --- | --- | --- | --- |"]
    for r in review:
        vals = "; ".join(f"{s}: {', '.join(v)}" for s, v in sorted(r["values"].items()))
        out.append(f"| {r['key']} | {r['field']} | {r['reason']} | {vals} |")
    out += ["", "## Kept with a dissenting source or a length spread", "",
            "| NPS\\|class | field | kept | agree | dissent / spread |", "| --- | --- | --- | --- | --- |"]
    for (item, key, field), c in sorted(votes_.items(), key=lambda kv: (kv[0][0], _sort_key(kv[0][1])
                                                                       if kv[0][0] == "flange" else (parse_inch(kv[0][1]), 0), kv[0][2])):
        if item != "flange" or c["value"] is None:
            continue
        spread = c.get("spread", [])
        if c["dissent"] or len(spread) > 1:
            d = ", ".join(f"{s}: {v}" for s, v in sorted(c["dissent"].items()))
            sp = f"printed {', '.join(spread)}" if len(spread) > 1 else ""
            out.append(f"| {key} | {field} | {c['value']} | {'+'.join(c['agree'])} | {'; '.join(x for x in (d, sp) if x)} |")
    out += ["", "## Nut dimensions", "", "| size | F | H | agree | dissent |", "| --- | --- | --- | --- | --- |"]
    sizes = sorted({k for (item, k, f) in votes_ if item == "nut"}, key=parse_inch)
    for size in sizes:
        f, h = votes_.get(("nut", size, "F")), votes_.get(("nut", size, "H"))
        if not f or not h:
            continue
        d = "; ".join(f"{s}: {v}" for s, v in sorted({**f["dissent"], **{k: 'H ' + x for k, x in h['dissent'].items()}}.items()))
        out.append(f"| {size} | {f['value'] or '—'} | {h['value'] or '—'} | "
                   f"{'+'.join(sorted(set(f['agree']) & set(h['agree'])))} | {d} |")
    out += ["", "## Nut mass check (Engineers Edge approximate weight vs hex-prism formula, 7850 kg/m3)", "",
            "| size | published lb | published kg | computed kg | deviation |", "| --- | --- | --- | --- | --- |"]
    for size, lb, kg in nuts:
        pub = lb * LB_KG
        flag = " **check**" if abs(kg - pub) / pub > NUT_TOL else ""
        out.append(f"| {size} | {lb} | {pub:.4f} | {kg} | {(kg - pub) / pub * 100:+.1f} %{flag} |")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    obs_path, out_path, ver_path, review_path = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    precedence = {s["id"]: s["precedence"] for s in manifest["sources"]}
    restr = restrictions_of(manifest)
    obs = load_observations(obs_path)
    rows, review, ver = build(obs, precedence, manifest["retrieved"], restr)
    nuts = nut_check(obs, precedence, restr)
    for p, payload in ((out_path, dataset_json(rows, manifest)), (ver_path, verification_json(ver, nuts, manifest))):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_dump(payload), encoding="utf-8")
    review_path.write_text(review_md(rows, review, nuts, votes(obs, precedence, restr)), encoding="utf-8")
    print(f"wrote {len(rows)} rows to {out_path}; {len(ver)} verification rows to {ver_path}; "
          f"{len(review)} cells left out, listed in {review_path}")
    return 0


def _dump(payload: dict) -> str:
    """JSON with one dataset row per line (diff-friendly, deterministic)."""
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv))
