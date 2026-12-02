#!/usr/bin/env python3
"""Build datasets/preset.ladder.json and REVIEW.md from the committed observations.

Usage:  python -I scripts/preset.ladder/generate.py scripts/preset.ladder/input/observations.csv datasets \
            scripts/preset.ladder/REVIEW.md [--check]

Reads input/observations.csv (written by extract.py) and datasets/materials.json (carbon steel density).
With --check nothing is written; the exit code says whether the committed files are up to date.

Rows (key, kgPerM = kg per metre of ladder height):
- STEEL FIXED LADDER: two side rails + rungs, no cage, no brackets or walk-through rails counted directly.
- STEEL LADDER CAGE: cage hoops and bars per metre of caged height.

Each row is the median of these estimates (`kgPerMLo`/`Hi` = smallest/largest; every estimate is listed in
`basis`; `nSources` = publishers):
- catalogue slope: least-squares slope of a publisher's shipping weight against ladder length over its
  whole model range. The slope drops what every unit carries once (brackets, walk-through rails, crate
  ends); per-foot crating, if any, stays in. Cage = slope(ladder with cage) - slope(ladder alone) from the
  same publisher, or the slope of a cage-only series.
- member sizes: 2 x flat bar rail + (pi/4) d^2 x rung length / rung spacing, x steel density; the rung
  length is taken as the ladder width (an assumption listed in REVIEW.md). Sizes from the Tri-Arc sheet,
  checked against UFGS 05 51 33 (rail flat and rung rod must agree).
Units: lb = 0.45359237 kg, ft = 0.3048 m, in = 25.4 mm (exact).
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import statistics
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "1.0.0"
RETRIEVED = "2026-12-01"
LB, FT, IN = 0.45359237, 0.3048, 0.0254
LB_PER_FT = LB / FT  # kg/m per lb/ft
KEYS = ("STEEL FIXED LADDER", "STEEL LADDER CAGE")
APPROX = ("Approximate engineering default for estimating; every value is editable per project. Not a design "
          "value: check the vendor data for the product actually supplied.")


def read_obs(path: pathlib.Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def steel_density(materials: pathlib.Path = ROOT / "datasets" / "materials.json") -> float:
    d = json.loads(materials.read_text(encoding="utf-8"))
    c = d["columns"]
    for r in d["rows"]:
        if r[c.index("id")] == "cs" and r[c.index("kind")] == "family":
            return float(r[c.index("density")])
    raise ValueError("materials.json has no carbon steel family density")


def slope(points: list[tuple[float, float]]) -> float:
    """Least-squares slope dy/dx."""
    n = len(points)
    if n < 2:
        raise ValueError("need two points for a slope")
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    return sum((x - mx) * (y - my) for x, y in points) / sxx


def series(obs: list[dict], source: str, item: str) -> list[tuple[float, float, str]]:
    """(length ft, shipping lb, model) per model."""
    by = defaultdict(dict)
    for o in obs:
        if o["source"] == source and o["item"] == item:
            by[o["model"]][o["quantity"]] = float(o["value"])
    return sorted((v["lengthFt"], v["shippingLb"], m) for m, v in by.items())


def members(obs: list[dict], source: str) -> dict[str, float]:
    return {o["quantity"]: float(o["value"]) for o in obs if o["source"] == source and o["item"] == "members"}


def ladder_from_members(m: dict[str, float], rho: float) -> float:
    """kg/m = rho x (2 x w x t + (pi/4) d^2 x L / s), sizes in inches converted to metres."""
    rails = 2 * (m["railWidthIn"] * IN) * (m["railThicknessIn"] * IN)
    rungs = math.pi / 4 * (m["rungDiaIn"] * IN) ** 2 * (m["ladderWidthIn"] * IN) / (m["rungSpacingIn"] * IN)
    return rho * (rails + rungs)


def _r(x: float, nd: int = 2) -> float:
    return round(x, nd)


def estimates(obs: list[dict], rho: float) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {k: [] for k in KEYS}

    def cat(source, item):
        s = series(obs, source, item)
        return slope([(x, y) for x, y, _ in s]), s

    for src, name, cage_item in (("cotterman", "Cotterman Series F", "ladder+cage"),
                                 ("triarc", "Tri-Arc WLFS", "ladder+cage")):
        k_l, s_l = cat(src, "ladder")
        out[KEYS[0]].append({"source": src, "kgPerM": k_l * LB_PER_FT,
                             "text": f"{name} catalogue slope {k_l:.2f} lb/ft over {len(s_l)} models "
                                     f"({s_l[0][2]} {s_l[0][1]:g} lb at {s_l[0][0]:g} ft ... "
                                     f"{s_l[-1][2]} {s_l[-1][1]:g} lb at {s_l[-1][0]:g} ft)"})
        k_lc, s_lc = cat(src, cage_item)
        out[KEYS[1]].append({"source": src, "kgPerM": (k_lc - k_l) * LB_PER_FT,
                             "text": f"{src} ladder-with-cage slope {k_lc:.2f} lb/ft over {len(s_lc)} models "
                                     f"({s_lc[0][2]} ... {s_lc[-1][2]}) minus ladder slope {k_l:.2f} lb/ft"})
    k_c, s_c = cat("cotterman", "cage")
    out[KEYS[1]].append({"source": "cotterman", "kgPerM": k_c * LB_PER_FT,
                         "text": f"Cotterman Series C cage-only catalogue slope {k_c:.2f} lb/ft over {len(s_c)} "
                                 f"models ({s_c[0][2]} {s_c[0][1]:g} lb ... {s_c[-1][2]} {s_c[-1][1]:g} lb)"})
    t, u = members(obs, "triarc"), members(obs, "ufgs-05-51-33")
    for q in ("railWidthIn", "railThicknessIn", "rungDiaIn"):
        if t[q] != u[q]:
            raise ValueError(f"Tri-Arc and UFGS member sizes differ: {q} {t[q]} vs {u[q]}")
    if t["rungSpacingIn"] > u["rungSpacingMaxIn"]:
        raise ValueError("Tri-Arc rung spacing exceeds the UFGS maximum")
    out[KEYS[0]].append({"source": "triarc+ufgs-05-51-33", "kgPerM": ladder_from_members(t, rho),
                         "text": f"member sizes: 2 rails {t['railWidthIn']:g} x {t['railThicknessIn']:g} in flat + "
                                 f"{t['rungDiaIn']:g} in rod rungs {t['ladderWidthIn']:g} in long at "
                                 f"{t['rungSpacingIn']:g} in, steel {rho:g} kg/m3"})
    return out


def src_text(obs: list[dict], sources: set[str], with_members: bool) -> str:
    """The source text behind the member sizes and the first and last catalogue rows of each series."""
    parts, seen = [], set()
    for o in obs:
        if o["source"] not in sources or o["srcText"] in seen:
            continue
        if o["item"] != "members" or not with_members:
            continue
        seen.add(o["srcText"])
        parts.append(f"[{o['source']}] {o['srcText']}")
    for src in sorted(sources):
        for item in ("ladder", "ladder+cage", "cage"):
            s = series(obs, src, item)
            if not s:
                continue
            for _, _, m in (s[0], s[-1]):
                text = next(o["srcText"] for o in obs if o["source"] == src and o["model"] == m)
                if text not in seen:
                    seen.add(text)
                    parts.append(f"[{src}] {text}")
    return "; ".join(parts)


def build(obs_path: pathlib.Path) -> tuple[dict, str]:
    obs = read_obs(obs_path)
    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    rho = steel_density()
    est = estimates(obs, rho)
    rows = []
    for key in KEYS:
        e = est[key]
        vals = [x["kgPerM"] for x in e]
        srcs = {s for x in e for s in x["source"].split("+")}
        rows.append([key, _r(statistics.median(vals)), _r(min(vals)), _r(max(vals)), len(srcs),
                     f"median of {len(e)} estimates (kg/m): " + "; ".join(f"{_r(x['kgPerM'])} = {x['text']}" for x in e),
                     "+".join(sorted(srcs)), src_text(obs, srcs, key == KEYS[0])])
    d = {
        "name": "preset.ladder",
        "version": VERSION,
        "kind": "preset",
        "source": "Steel fixed ladder and safety cage mass per metre of height. Sources: "
                  + "; ".join(f"[{s['id']}] {s['title']}" for s in cfg["sources"]),
        "sourceRevision": f"retrieved {RETRIEVED}; sha256 per file in scripts/preset.ladder/sources.json",
        "license": "; ".join(sorted({s["license"] for s in cfg["sources"]})),
        "units": {"mass": "kg", "length": "mm"},
        "note": "kg per metre of ladder height. STEEL FIXED LADDER = two side rails and rungs (feeds Ladder.kgPerM); "
                "STEEL LADDER CAGE = cage per metre of caged height (feeds cageKgPerM; cages usually start "
                "2.1-2.4 m above the base). Values are medians of catalogue weight slopes and a member-size "
                "calculation; the spread is wide (see kgPerMLo/Hi and basis). " + APPROX,
        "columns": ["key", "kgPerM", "kgPerMLo", "kgPerMHi", "nSources", "basis", "sources", "srcValue"],
        "rows": rows,
    }
    return d, review_md(d, est)


def review_md(d: dict, est: dict[str, list[dict]]) -> str:
    lines = ["# preset.ladder — review notes", "",
             "Generated by `generate.py`; do not edit by hand.", "",
             "| key | kg/m | range | estimates |", "| --- | --- | --- | --- |"]
    c = d["columns"]
    for r in d["rows"]:
        lines.append(f"| {r[0]} | {r[c.index('kgPerM')]} | {r[c.index('kgPerMLo')]}–{r[c.index('kgPerMHi')]} | "
                     + "; ".join(f"{_r(x['kgPerM'])} ({x['source']})" for x in est[r[0]]) + " |")
    lines += ["", "## Rows to look at", ""]
    for r in d["rows"]:
        lo, hi, v = r[c.index("kgPerMLo")], r[c.index("kgPerMHi")], r[c.index("kgPerM")]
        if (hi - lo) / v > 0.25:
            lines.append(f"- **{r[0]}**: estimates spread {lo}–{hi} kg/m (more than 25 % of the median {v}).")
    lines += ["", "## Assumptions", "",
              "- Catalogue weights are shipping weights. The slope against length drops per-unit items (brackets, "
              "walk-through rails, crate ends) but keeps any per-foot crating, so catalogue estimates lean heavy.",
              "- Member-size estimate: rung length = ladder width (18 in, Tri-Arc); rails and rungs only, no "
              "brackets. UFGS 05 51 33 prints the same flat and rod sizes and a 14 in maximum spacing.",
              "- Tri-Arc ladder and caged models cover different height ranges (3–19 ft and 10–29 ft); the cage "
              "estimate is the difference of their slopes.",
              "- The Cotterman Series C cage-only slope is far above the Series F cage difference; both are kept "
              "and the median decides. A maintainer with a fabricator's drawing should replace these.",
              "- Tonnage applies cageKgPerM over the whole ladder height (KERNEL §5); real cages start 2.1–2.4 m "
              "above the base, so the cage mass is slightly overstated.",
              "- Carbon steel only. Stainless or aluminium ladders: scale by density or override.", ""]
    return "\n".join(lines)


def dump(d: dict) -> str:
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--check"]
    if len(args) != 3:
        raise SystemExit(__doc__)
    d, review = build(pathlib.Path(args[0]))
    out, rev = pathlib.Path(args[1]) / "preset.ladder.json", pathlib.Path(args[2])
    if "--check" in argv:
        ok = out.exists() and out.read_text(encoding="utf-8") == dump(d) and rev.read_text(encoding="utf-8") == review
        print("up to date" if ok else "stale: re-run generate.py")
        return 0 if ok else 1
    out.write_text(dump(d), encoding="utf-8")
    rev.write_text(review, encoding="utf-8")
    print(f"wrote {out} ({len(d['rows'])} rows) and {rev}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
