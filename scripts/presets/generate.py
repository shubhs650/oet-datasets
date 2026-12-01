#!/usr/bin/env python3
"""Build the preset datasets and rules.supports from the committed observations.

Usage:  python -I scripts/presets/generate.py scripts/presets/input/observations.csv datasets \
            scripts/presets/REVIEW.md [--check]

Reads   scripts/presets/input/observations.csv   (written by extract.py from the pinned sources)
        scripts/pipe.b36/input/observations.csv  (published pipe masses, for the handrail preset)
Writes  datasets/preset.<group>.json, datasets/rules.supports.json, scripts/presets/REVIEW.md
(argument paths; the defaults above are the committed locations). With --check nothing is written; the exit code says whether the committed files are up to date.

Every number in the output is either an observation (a number captured from a source by extract.py) or
arithmetic on observations shown in the row's `basis`. Rules (generate.py, not the sources):
- Aggregated presets: value = median of the published nominal values for that key across all documents;
  when a source publishes only a limit, value = median of the upper limits (conservative for weight), else
  of the lower limits. `<col>Lo`/`<col>Hi` = smallest/largest number seen. `nSources` = distinct sources.
- preset.cladding: kgPerM2 = jacketing thickness x aluminium density.
- preset.handrail: pipe railing of top + intermediate rail and posts at the maximum spacing, all of the
  minimum pipe size, posts as long as the rail height: kgPerM = m x (2 + H / S), m = median published
  plain-end mass of that pipe (schedule HANDRAIL_SCHEDULE, an assumption listed in REVIEW.md).
- preset.otl-clearance: diametral clearance = factor x radial clearance, by shell ID band.
"""
from __future__ import annotations

import csv
import json
import pathlib
import statistics
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OBS = HERE / "input" / "observations.csv"
PIPE_OBS = ROOT / "scripts" / "pipe.b36" / "input" / "observations.csv"
SOURCES = HERE / "sources.json"
REVIEW = HERE / "REVIEW.md"
VERSION = "1.0.0"
RETRIEVED = "2026-12-01"
UNITS = {"mass": "kg", "length": "mm"}
HANDRAIL_SCHEDULE = "40"   # the regulation gives a minimum NPS only; schedule 40 (standard weight) is assumed
SPREAD_FLAG = 0.25         # REVIEW.md lists keys whose hi/lo spread exceeds 25 % of the value

APPROX = ("Approximate engineering default for estimating; every value is editable per project. "
          "Not a design value: check the vendor data for the product actually supplied.")

# name -> (value column, decimals, title, note)
AGGREGATED = {
    "preset.insulation": ("kgPerM3", 1, "Insulation densities from manufacturers' data sheets",
                          "Density of the insulation material, kg/m3. Cladding: preset.cladding."),
    "preset.fireproofing": ("kgPerM3", 1, "Fireproofing densities from manufacturers' data sheets",
                            "Applied density, kg/m3; mass = area x thickness x density (operating only)."),
    "preset.packing": ("kgPerM3", 1, "Random packing bulk weights from vendor catalogues",
                       "Bulk weight of the dumped bed, kg/m3, keyed '<shape> <nominal size mm> <material>'. "
                       "Metal = stainless steel at the vendor's standard thickness; plastic = polypropylene."),
    "preset.demister": ("kgPerM3", 1, "Knitted wire mesh pad densities from a vendor table",
                        "Mesh density, kg/m3, keyed 'METAL MESH <kg/m3>'. Pad mass = area x pad thickness x "
                        "density; support grids are not included."),
    "preset.platform": ("kgPerM2", 2, "Bar grating weights from published load/weight tables",
                        "Grating only, kg/m2 of floor area; platform framing is not included. Imperial keys: "
                        "bearing bar height x thickness, inches, 19-W-4 or 19-W-2 spacing; metric keys: "
                        "bearing bar mm, bearing bar pitch x cross bar pitch mm."),
    "preset.trays": ("kgPerM2", 1, "Tray deck weight per tray area",
                     "Tray weight excluding liquid, kg/m2 of tray (column cross-section) area. One generic "
                     "value: no free source gives weights by tray type."),
}
DERIVED_TITLES = {
    "preset.cladding": ("Aluminium jacketing mass per area",
                        "kg/m2 of jacketing = thickness x aluminium density; overlaps and bands not included."),
    "preset.handrail": ("Pipe handrail mass per metre",
                        "kg/m of railing edge: top and intermediate rail plus posts at the maximum spacing, "
                        "minimum pipe size of 29 CFR 1910.23(e)(3)(ii) (2015); toeboard not included."),
    "preset.otl-clearance": ("Shell ID minus outer tube limit (diametral) for fixed-tubesheet and U-tube bundles",
                             "Tonnage generic rule (KERNEL §6): fixed/U = 2 x (8 mm up to shell ID 600 mm, "
                             "else 12 mm). Split-ring (S) and pull-through (T) tables are not yet sourced."),
    "rules.supports": ("Generic support rules (Tonnage KERNEL §4 defaults)",
                       "Scalar rules and the OD-stepped anchor-chair count for the built-in skirt and saddle "
                       "parts. odMaxMm = upper OD bound of a step (empty = above the last bound)."),
}


# ── observations ────────────────────────────────────────────────────────────────────────────────────


def read_obs(path: pathlib.Path = OBS) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _num(o: dict) -> float:
    return float(o["value"])


def _r(x: float, nd: int) -> float | int:
    v = round(x, nd)
    return int(v) if float(v).is_integer() else v


def aggregate(obs: list[dict], nd: int) -> dict:
    """Median of nominal values, else of upper limits, else of lower limits (see module doc)."""
    by = defaultdict(list)
    for o in obs:
        by[o["bound"]].append(_num(o))
    for bound, basis in (("nominal", "nominal"), ("max", "upper limit"), ("min", "lower limit")):
        if by[bound]:
            vals = by[bound]
            value = statistics.median(vals)
            n = len(vals)
            text = (f"published {basis}" if n == 1 else f"median of {n} published {basis} values")
            break
    else:  # pragma: no cover - extract never writes another bound
        raise ValueError("no usable observation")
    allv = [_num(o) for o in obs]
    return {"value": _r(value, nd), "lo": _r(min(allv), nd), "hi": _r(max(allv), nd),
            "nSources": len({o["source"] for o in obs}), "basis": text}


def src_text(obs: list[dict]) -> str:
    return "; ".join(f"[{o['source']}] {o['srcText']}" for o in obs)


def sources_of(obs: list[dict]) -> str:
    return "+".join(sorted({o["source"] for o in obs}))


# ── datasets ────────────────────────────────────────────────────────────────────────────────────────


def _file(name: str, title: str, note: str, source_ids: set[str], cfg: dict, columns: list[str], rows: list) -> dict:
    srcs = [s for s in cfg["sources"] if s["id"] in source_ids]
    d = {
        "name": name,
        "version": VERSION,
        "kind": "preset",
        "source": f"{title}. Sources: " + "; ".join(f"[{s['id']}] {s['title']}" for s in srcs),
        "sourceRevision": f"retrieved {RETRIEVED}; sha256 per file in scripts/presets/sources.json",
        "license": "; ".join(sorted({s["license"] for s in srcs})),
        "units": UNITS,
        "note": f"{note} {APPROX}",
        "columns": columns,
        "rows": rows,
    }
    if len(srcs) == 1:
        d["sourceUrl"] = srcs[0]["files"][0]["url"]
    return d


def build_aggregated(obs: list[dict], cfg: dict) -> dict[str, dict]:
    out = {}
    for name, (col, nd, title, note) in AGGREGATED.items():
        by_key = defaultdict(list)
        for o in obs:
            if o["dataset"] == name and o["column"] == col:
                by_key[o["key"]].append(o)
        rows, ids = [], set()
        for key in sorted(by_key, key=_natural):
            a = aggregate(by_key[key], nd)
            ids |= {o["source"] for o in by_key[key]}
            rows.append([key, a["value"], a["lo"], a["hi"], a["nSources"], a["basis"], sources_of(by_key[key]),
                         src_text(by_key[key])])
        cols = ["key", col, f"{col}Lo", f"{col}Hi", "nSources", "basis", "sources", "srcValue"]
        out[name] = _file(name, title, note, ids, cfg, cols, rows)
    return out


def _one(obs: list[dict], dataset: str, key: str, column: str = "value") -> dict:
    hits = [o for o in obs if o["dataset"] == dataset and o["key"] == key and o["column"] == column]
    if len(hits) != 1:
        raise ValueError(f"expected one observation {dataset}/{key}/{column}, found {len(hits)}")
    return hits[0]


def nps_label(text: str) -> str:
    """'1 1/2' (regulation text) -> '1-1/2' (pipe.b36 label)."""
    parts = text.split()
    return "-".join(parts) if len(parts) == 2 else text


def pipe_mass(nps: str, schedule: str, path: pathlib.Path = PIPE_OBS) -> tuple[float, list[dict]]:
    with open(path, newline="", encoding="utf-8") as fh:
        hits = [r for r in csv.DictReader(fh) if r["nps"] == nps and r["schedule"] == schedule and r["massKgPerM"]]
    if not hits:
        raise ValueError(f"no published mass for NPS {nps} schedule {schedule} in {path}")
    return statistics.median(float(r["massKgPerM"]) for r in hits), hits


def handrail_kg_per_m(pipe_kg_per_m: float, rail_height_mm: float, post_spacing_mm: float, rails: int = 2) -> float:
    """Rails run the full length; one post (as long as the rail height) per post spacing."""
    return pipe_kg_per_m * (rails + rail_height_mm / post_spacing_mm)


def build_derived(obs: list[dict], cfg: dict, pipe_path: pathlib.Path = PIPE_OBS) -> dict[str, dict]:
    out = {}
    # cladding
    rho = _one(obs, "input.cladding", "ALUMINIUM", "kgPerM3")
    rows, ids = [], {rho["source"]}
    for o in sorted((o for o in obs if o["dataset"] == "input.cladding" and o["column"] == "thicknessMm"),
                    key=lambda o: _num(o)):
        t = _num(o)
        kg = t / 1000.0 * _num(rho)
        ids.add(o["source"])
        rows.append([f"{o['key']} IN", _r(t, 4), _r(kg, 3), f"{_r(t, 4)} mm x {_num(rho):g} kg/m3",
                     sources_of([o, rho]), src_text([o, rho])])
    title, note = DERIVED_TITLES["preset.cladding"]
    out["preset.cladding"] = _file("preset.cladding", title, note, ids, cfg,
                                   ["key", "thicknessMm", "kgPerM2", "basis", "sources", "srcValue"], rows)
    # handrail
    nps_o = _one(obs, "input.handrail", "PIPE NPS")
    sp_o = _one(obs, "input.handrail", "POST SPACING")
    h_o = _one(obs, "input.handrail", "RAIL HEIGHT")
    nps = nps_label(nps_o["value"])
    m, pipe_rows = pipe_mass(nps, HANDRAIL_SCHEDULE, pipe_path)
    kg = handrail_kg_per_m(m, _num(h_o), _num(sp_o))
    pipe_txt = "; ".join(f"[pipe.b36:{r['source']}] {r['massText']}" for r in pipe_rows)
    basis = (f"{_r(m, 4)} kg/m x (2 rails + {_num(h_o):g} mm post / {_num(sp_o):g} mm spacing); pipe NPS {nps} "
             f"sch {HANDRAIL_SCHEDULE} = median published plain-end mass")
    title, note = DERIVED_TITLES["preset.handrail"]
    out["preset.handrail"] = _file(
        "preset.handrail", title, note, {nps_o["source"]}, cfg,
        ["key", "kgPerM", "pipeNps", "pipeSchedule", "pipeKgPerM", "railHeightMm", "postSpacingMm", "basis",
         "sources", "srcValue"],
        [[f"PIPE RAILING {nps} SCH {HANDRAIL_SCHEDULE}", _r(kg, 3), nps, HANDRAIL_SCHEDULE, _r(m, 4),
          _r(_num(h_o), 1), _r(_num(sp_o), 1), basis, sources_of([nps_o, sp_o, h_o]) + "+pipe.b36",
          src_text([nps_o, h_o]) + "; " + pipe_txt]])
    # OTL clearance
    k, idb, small, large = (_one(obs, "input.otl", key) for key in ("FACTOR", "ID BREAK", "SMALL", "LARGE"))
    rows = []
    for key in ("FIXED", "U-TUBE"):
        rows.append([key, _r(_num(idb), 1), _r(_num(k) * _num(small), 1), _r(_num(k) * _num(large), 1),
                     f"{_num(k):g} x {_num(small):g} mm up to shell ID {_num(idb):g} mm, else {_num(k):g} x "
                     f"{_num(large):g} mm", k["source"], src_text([k])])
    title, note = DERIVED_TITLES["preset.otl-clearance"]
    out["preset.otl-clearance"] = _file(
        "preset.otl-clearance", title, note, {k["source"]}, cfg,
        ["key", "idBreakMm", "clearanceSmallMm", "clearanceLargeMm", "basis", "sources", "srcValue"], rows)
    # rules.supports
    by_key = defaultdict(dict)
    for o in obs:
        if o["dataset"] == "rules.supports":
            by_key[o["key"]][o["column"]] = o
    rows = []
    for key in sorted(by_key, key=_natural):
        cols = by_key[key]
        v = cols["value"]
        od = cols.get("odMaxMm")
        rows.append([key, _r(_num(od), 1) if od else None, _r(_num(v), 4), v["unit"], "Tonnage KERNEL §4 default",
                     v["source"], src_text([v])])
    title, note = DERIVED_TITLES["rules.supports"]
    out["rules.supports"] = _file("rules.supports", title, note, {"tonnage-kernel"}, cfg,
                                  ["key", "odMaxMm", "value", "unit", "basis", "sources", "srcValue"], rows)
    return out


def _natural(key: str):
    """Sort 'PALL RING 9 METAL' before 'PALL RING 10 METAL'."""
    import re

    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", key)]


# ── review ──────────────────────────────────────────────────────────────────────────────────────────

GAPS = [
    ("preset.davit", "Davit mass by NPS (nozzle builder column `massKg`, key = NPS). No free public table found; "
     "a single worked example only (Kezar KZR-SDS-02, CC BY-NC-ND)."),
    ("preset.ladder", "Ladder and cage kg/m. 29 CFR 1910.27 (2015) gives rung size/spacing only; side-rail and "
     "cage bar sizes are in figures, not text."),
    ("preset.dimple", "Dimple jacket kg/m2. No public weight table found."),
    ("rules.supports (tables)", "Saddle dimensions by OD, anchor chair dimensions, leg and lug tables. Only the "
     "KERNEL §4 scalar rules are sourced; the public tables found are scans of copyrighted handbooks."),
    ("preset.otl-clearance S/T/P/W", "Split-ring and pull-through floating head clearance tables by shell ID."),
    ("preset.platform framing", "Platform framing allowance; rows are grating only."),
    ("preset.handrail toeboard", "Toeboard (29 CFR gives 4 in height, no thickness)."),
    ("preset.fireproofing concrete", "Dense/lightweight concrete densities (Engineering ToolBox tables render "
     "client-side; not captured)."),
    ("preset.packing structured", "Structured packing weights (Sulzer/Koch-Glitsch brochures give area and "
     "void fraction, not weight)."),
    ("preset.trays by type", "Tray weight by type and material; only one generic value is sourced."),
]


def review_md(files: dict[str, dict]) -> str:
    lines = ["# presets / rules.supports — review notes", "",
             "Generated by `generate.py`; do not edit by hand. Preset values are approximate defaults; the "
             "maintainer reviews them against the cited pages (see SOURCE.md).", "",
             "## Source coverage", "",
             "| dataset | rows | rows from one source | rows from two or more |", "| --- | --- | --- | --- |"]
    flagged = []
    for name in AGGREGATED:
        d = files[name]
        c = d["columns"]
        rows = [dict(zip(c, r)) for r in d["rows"]]
        one = sum(1 for r in rows if r["nSources"] == 1)
        lines.append(f"| {name} | {len(rows)} | {one} | {len(rows) - one} |")
        col = c[1]
        for row in rows:
            why = []
            if "limit" in row["basis"]:
                why.append(row["basis"])
            if row[col] and (row[f"{col}Hi"] - row[f"{col}Lo"]) > SPREAD_FLAG * row[col]:
                why.append(f"spread > {SPREAD_FLAG:.0%} (several vendors or material thicknesses)")
            if why:
                flagged.append(f"| {name} | {row['key']} | {row[col]} | {row[f'{col}Lo']}–{row[f'{col}Hi']} | "
                               f"{row['sources']} | {'; '.join(why)} |")
    lines += ["", "## Rows to look at", "", "| dataset | key | value | range | sources | why |",
              "| --- | --- | --- | --- | --- | --- |", *flagged]
    lines += ["", "## Assumptions", "",
              f"- preset.handrail: pipe schedule {HANDRAIL_SCHEDULE} (the regulation gives a minimum NPS only); "
              "posts as long as the rail height; no base plates, toeboard or bends.",
              "- preset.packing: metal rows are stainless steel at each vendor's standard thickness; where a "
              "vendor lists several thicknesses for one size, each is an observation and the median is used.",
              "- preset.otl-clearance keys FIXED and U-TUBE follow the KERNEL wording 'fixed/U'.",
              "", "## Not yet sourced (gaps)", ""]
    lines += [f"- **{k}** — {v}" for k, v in GAPS]
    return "\n".join(lines) + "\n"


def build(obs_path: pathlib.Path = OBS, pipe_path: pathlib.Path = PIPE_OBS) -> tuple[dict[str, dict], str]:
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    obs = read_obs(obs_path)
    files = build_aggregated(obs, cfg)
    files.update(build_derived(obs, cfg, pipe_path))
    return files, review_md(files)


def dump(d: dict) -> str:
    head = {k: v for k, v in d.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in d["rows"])
    return f'{text},\n  "rows": [\n{rows}\n  ]\n}}\n'


def main(argv: list[str]) -> int:
    check = "--check" in argv
    args = [a for a in argv[1:] if a != "--check"]
    if len(args) != 3:
        print(__doc__)
        return 2
    obs_path, out_dir, review_path = pathlib.Path(args[0]), pathlib.Path(args[1]), pathlib.Path(args[2])
    files, review = build(obs_path)
    stale = []
    for name, d in files.items():
        p = out_dir / f"{name}.json"
        text = dump(d)
        if check:
            if not p.exists() or p.read_text(encoding="utf-8") != text:
                stale.append(p.name)
        else:
            p.write_text(text, encoding="utf-8")
    if check:
        if not review_path.exists() or review_path.read_text(encoding="utf-8") != review:
            stale.append(review_path.name)
        if stale:
            print("out of date: " + ", ".join(stale))
            return 1
        print("presets up to date")
        return 0
    review_path.write_text(review, encoding="utf-8")
    for name, d in files.items():
        print(f"{name}: {len(d['rows'])} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
