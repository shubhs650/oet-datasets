#!/usr/bin/env python3
"""Build datasets/preset.dimple.json and REVIEW.md from the committed observations.

Usage:  python -I scripts/preset.dimple/generate.py scripts/preset.dimple/input/observations.csv datasets \
            scripts/preset.dimple/REVIEW.md [--check]

Reads input/observations.csv (written by extract.py) and datasets/materials.json (Stainless 304 type density,
for the embossed-panel cross-check only). With --check nothing is written; the exit code says whether the
committed files are up to date.

No vendor prints a dimple jacket mass per m², so this preset stores the jacket sheet thickness (dimensions
only); Tonnage weighs a dimple jacket as covered area x sheet thickness x the jacket material density.

Rows: one per (process, gauge) that at least two jacket makers (mueller, dci, holloway) offer:
- `DIMPLE JACKET <ga> GA`: stamped / plug-welded dimple sheet welded to the vessel (Mueller 'dimpled type'
  and stamped dimple page, DCI plug welded, Holloway).
- `INFLATED JACKET <ga> GA`: laser or resistance welded, then inflated (Mueller single embossed jacket side,
  DCI laser welded).
Thickness tMm = median of the gauge's thickness readings: Mueller (mm as printed), Delta T PLATECOIL
standard gauge (in), Wikipedia Manufacturers' Standard Gauge for sheet steel and stainless steel gauge (in);
tMmLo/Hi = smallest/largest reading. verifiedBy 'script:preset.dimple' when readings from at least two
publishers lie within 8 % of the median (a cross-check by script, not a human check).
Units: in = 25.4 mm, lb = 0.45359237 kg (exact).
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
VERSION = "1.0.0"
RETRIEVED = "2026-12-02"
IN_MM, LB, IN = 25.4, 0.45359237, 0.0254
MAKERS = ("mueller", "dci", "holloway")
PROCESS_KEY = {"dimple": "DIMPLE JACKET", "inflated": "INFLATED JACKET"}
SPREAD_OK = 0.08
VERIFIED_BY = "script:preset.dimple"
APPROX = ("Approximate engineering default for estimating; every value is editable per project. Not a design "
          "value: check the jacket maker's data for the jacket actually supplied.")


def read_obs(path: pathlib.Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def stainless_density(materials: pathlib.Path = ROOT / "datasets" / "materials.json") -> float:
    d = json.loads(materials.read_text(encoding="utf-8"))
    c = d["columns"]
    for r in d["rows"]:
        if r[c.index("id")] == "ss304" and r[c.index("kind")] == "family":
            return float(r[c.index("density")])
    raise ValueError("materials.json has no Stainless 304 type family density")


def slope(points: list[tuple[float, float]]) -> float:
    """Least-squares slope dy/dx."""
    n = len(points)
    if n < 2:
        raise ValueError("need two points for a slope")
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    return sum((x - mx) * (y - my) for x, y in points) / sxx


def _r(x: float, nd: int = 3) -> float:
    return round(x, nd)


def readings(obs: list[dict]) -> dict[str, list[dict]]:
    """Thickness readings in mm per gauge: one per (source, basis); Mueller's repeated prints must agree."""
    by: dict[str, dict[tuple[str, str], dict]] = defaultdict(dict)
    for o in obs:
        if o["item"] != "thickness":
            continue
        mm = float(o["value"]) * (IN_MM if o["unit"] == "in" else 1.0)
        basis = o["process"] if o["source"] == "wikipedia" else "gauge"
        k = (o["source"], basis)
        prev = by[o["gauge"]].get(k)
        if prev is not None:
            if abs(prev["mm"] - mm) > 1e-9:
                raise ValueError(f"{o['source']} prints gauge {o['gauge']} as {prev['mm']} and {mm} mm")
            continue
        by[o["gauge"]][k] = {"source": o["source"], "basis": basis, "mm": mm, "text": o["srcText"]}
    return {g: sorted(v.values(), key=lambda x: (x["source"], x["basis"])) for g, v in by.items()}


def offers(obs: list[dict]) -> dict[tuple[str, str], dict]:
    """(process, gauge) -> {makers, standard (makers calling it standard), texts}."""
    out: dict[tuple[str, str], dict] = defaultdict(lambda: {"makers": set(), "standard": set(), "texts": []})
    for o in obs:
        if o["item"] != "offer":
            continue
        e = out[(o["process"], o["gauge"])]
        e["makers"].add(o["source"])
        if o["quantity"] == "standard" and o["value"] == "yes":
            e["standard"].add(o["source"])
        t = f"[{o['source']}] {o['srcText']}"
        if t not in e["texts"]:
            e["texts"].append(t)
    return out


def panel_check(obs: list[dict], t14_mm: float, rho: float) -> list[dict]:
    """Mueller double-embossed 14 ga panel weights: kg per m² of panel face from the slope of weight against
    length at each width, over the flat mass of two 14 ga sheets (2 x t x rho)."""
    by: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for o in obs:
        if o["item"] == "panel":
            w, l = o["quantity"][1:].split("xL")
            by[int(w)].append((float(l), float(o["value"])))
    flat = 2 * t14_mm / 1000 * rho
    out = []
    for w in sorted(by):
        pts = sorted(by[w])
        k = slope(pts)  # lb per inch of length
        face = k * LB / (IN * w * IN)  # kg/m² of panel face
        drops = [f"{int(a[0])}→{int(b[0])} in: {a[1]:g}→{b[1]:g} lb" for a, b in zip(pts, pts[1:]) if b[1] < a[1]]
        out.append({"widthIn": w, "lbPerIn": k, "kgPerM2": face, "ratio": face / flat, "flat": flat, "drops": drops})
    return out


def build(obs_path: pathlib.Path) -> tuple[dict, str]:
    obs = read_obs(obs_path)
    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    rd, of = readings(obs), offers(obs)
    rows, review_rows = [], []
    for (process, ga), e in sorted(of.items(), key=lambda kv: (kv[0][0], -int(kv[0][1]))):
        makers = sorted(e["makers"])
        if len(makers) < 2:
            review_rows.append((process, ga, makers, None))
            continue
        r = rd.get(ga, [])
        if not r:
            raise ValueError(f"gauge {ga} offered but no thickness reading")
        vals = [x["mm"] for x in r]
        med, lo, hi = statistics.median(vals), min(vals), max(vals)
        pubs = sorted({x["source"] for x in r})
        ok = len(pubs) >= 2 and all(abs(v - med) / med <= SPREAD_OK for v in vals)
        basis = (f"{PROCESS_KEY[process].lower()} sheet {ga} gauge offered by {', '.join(makers)}"
                 + (f" ({', '.join(sorted(e['standard']))}: standard)" if e["standard"] else "")
                 + f"; thickness median of {len(vals)} readings (mm): "
                 + "; ".join(f"{_r(x['mm'])} = {x['source']}"
                             + (f" {x['basis']} gauge" if x["source"] == "wikipedia" else "") for x in r))
        src_value = "; ".join(e["texts"] + [f"[{x['source']}] {x['text']}" for x in r])
        rows.append([f"{PROCESS_KEY[process]} {ga} GA", process, int(ga), _r(med), _r(lo), _r(hi),
                     "+".join(makers), "+".join(sorted(e["standard"])), len(pubs), basis,
                     "+".join(sorted(set(makers) | set(pubs))), src_value, VERIFIED_BY if ok else ""])
        review_rows.append((process, ga, makers, (med, lo, hi, ok)))
    rho = stainless_density()
    t14 = next(x["mm"] for x in rd["14"] if x["source"] == "mueller")
    panels = panel_check(obs, t14, rho)
    ratios = [p["ratio"] for p in panels]
    d = {
        "name": "preset.dimple",
        "version": VERSION,
        "kind": "preset",
        "source": "Dimple and inflated vessel jacket sheet gauges and thicknesses. Sources: "
                  + "; ".join(f"[{s['id']}] {s['title']}" for s in cfg["sources"]),
        "sourceRevision": f"retrieved {RETRIEVED}; sha256 per file in scripts/preset.dimple/sources.json",
        "license": "; ".join(sorted({s["license"] for s in cfg["sources"]})),
        "units": {"length": "mm"},
        "note": "Jacket sheet thickness by gauge (dimensions only): no jacket maker prints a mass per m², so Tonnage "
                "weighs a dimple or inflated jacket as covered area x tMm x the jacket material density. The gauges "
                "are those at least two jacket makers offer; tMm is the median of the vendors' and the standard "
                "gauge tables' thickness for that gauge (carbon and stainless gauge tables differ by about 4 %, "
                "see tMmLo/Hi). This flat-sheet mass leaves out the embossing: Mueller's double-embossed panel "
                f"weight chart gives {min(ratios):.2f}-{max(ratios):.2f} x the flat mass of the two sheets "
                "(scripts/preset.dimple/REVIEW.md). DIMPLE JACKET 14 GA is the gauge every dimple jacket maker "
                "here offers. " + APPROX,
        "columns": ["key", "process", "gauge", "tMm", "tMmLo", "tMmHi", "offeredBy", "standardBy", "nSources",
                    "basis", "sources", "srcValue", "verifiedBy"],
        "rows": rows,
    }
    return d, review_md(d, review_rows, panels, rho, t14)


def review_md(d: dict, review_rows: list, panels: list[dict], rho: float, t14: float) -> str:
    lines = ["# preset.dimple — review notes", "",
             "Generated by `generate.py`; do not edit by hand.", "",
             "| process | gauge | makers | tMm | range | cross-check |", "| --- | --- | --- | --- | --- | --- |"]
    for process, ga, makers, v in review_rows:
        if v is None:
            lines.append(f"| {process} | {ga} | {', '.join(makers)} | — | — | left out: one maker only |")
        else:
            med, lo, hi, ok = v
            lines.append(f"| {process} | {ga} | {', '.join(makers)} | {_r(med)} | {_r(lo)}–{_r(hi)} | "
                         f"{'within 8 %' if ok else '**spread > 8 %**'} |")
    lines += ["", "## Embossing allowance (cross-check, not applied)", "",
              f"Mueller's weight chart (double-embossed panels, 14 gauge) against the flat mass of two 14 ga "
              f"sheets, 2 × {t14:g} mm × {rho:g} kg/m³ = {_r(panels[0]['flat'], 2)} kg/m² of face "
              "(least-squares slope of weight against length at each width, so the connections drop out):", "",
              "| width in | lb per in of length | kg/m² of face | ÷ flat |", "| --- | --- | --- | --- |"]
    for p in panels:
        lines.append(f"| {p['widthIn']} | {p['lbPerIn']:.4f} | {p['kgPerM2']:.2f} | {p['ratio']:.3f} |")
    for p in panels:
        for dr in p["drops"]:
            lines.append(f"\n- Width {p['widthIn']} in: weight drops with length ({dr}); likely a misprint, "
                         "kept in the fit.")
    lines += ["", "## Assumptions", "",
              "- A dimple jacket's mass per covered area is taken as the flat mass of its sheet: the punched plug "
              "holes remove a little metal and the dimpling draws the sheet in, so the blank is a little larger "
              "than the area it covers. The embossed-panel ratios above suggest the real figure is "
              f"{min(p['ratio'] for p in panels) - 1:.0%}–{max(p['ratio'] for p in panels) - 1:.0%} higher; "
              "Tonnage does not add it.",
              "- Gauge thickness is not one standard: Mueller prints manufacturers' standard gauge (14 ga = 1.91 mm) "
              "for stainless and carbon alike, Delta T and the stainless gauge table give 1.98 mm. The median is "
              "used; the jacket weight moves by the same ±2 %.",
              "- Inflated (laser or resistance welded) jackets are listed for completeness; Tonnage's dimple kind "
              "covers both (ADR in oet-tonnage).",
              "- Limpet (half-pipe) jackets have no row: they are weighed from pipe geometry or an entered kg/m².",
              ""]
    return "\n".join(lines)


def dump(d: dict) -> str:
    return json.dumps(d, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--check"]
    if len(args) != 3:
        raise SystemExit(__doc__)
    d, review = build(pathlib.Path(args[0]))
    out, rev = pathlib.Path(args[1]) / "preset.dimple.json", pathlib.Path(args[2])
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
