#!/usr/bin/env python3
"""Build datasets/stress.sec2d-small.json from the committed observations table.

Usage:
  python -I scripts/stress.sec2d-small/generate.py scripts/stress.sec2d-small/input/observations.csv \
      datasets/stress.sec2d-small.json scripts/stress.sec2d-small/REVIEW.md scripts/stress.sec2d-small/SAMPLE.md

ASME Section VIII Division 1 maximum allowable stress S (Section II Part D Table 1A/1B values as printed by
two vendors) for a few common plate specs, for Tonnage's preliminary thickness helper (PRD §15, M7).
Each row is one (spec, temperature) cell exactly as its single source prints it:
  * stressMPa: MPa as printed (Outokumpu), or ksi x 6.894757 rounded to 0.1 MPa (metalspiping);
  * temp: the printed temperature label with its unit ('RT', '100 C', '-20~100 F'); tempC / tempF are
    the numeric upper bound ('not exceeding'), tempC computed from °F as (F - 32) x 5/9 rounded to 0.1;
    'RT' has no number.
No row is cross-checked by a second source (none overlaps; maintainer decision 2026-12-01). Instead the
maintainer checks whole source tables; input/verified.csv (source, spec, verifiedBy, verifiedOn) records each
checked table and every row of it gets that verifiedBy / verifiedOn. Unlisted tables stay empty.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import OrderedDict

HERE = pathlib.Path(__file__).resolve().parent
NAME = "stress.sec2d-small"
VERSION = "1.0.0"
MPA_PER_KSI = 6.894757
COLUMNS = ["spec", "uns", "form", "temp", "tempC", "tempF", "stressMPa", "srcValue", "verifiedBy", "verifiedOn"]


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def upper(temp: str) -> float | None:
    """'-20~100' -> 100; '650' -> 650; 'RT' -> None."""
    return None if temp == "RT" else float(temp.split("~")[-1])


def _n(v):
    return None if v is None else (int(v) if float(v).is_integer() else v)


def row(o: dict) -> list:
    t = upper(o["temp"])
    if o["tempUnit"] == "C":
        temp_c, temp_f = t, None
    else:
        temp_c, temp_f = round((t - 32) * 5 / 9, 1), t
    s = float(o["stress"])
    mpa = s if o["stressUnit"] == "MPa" else round(s * MPA_PER_KSI, 1)
    label = "RT" if o["temp"] == "RT" else f"{o['temp']} {o['tempUnit']}"
    src = f"{o['source']} {o['where']}: '{o['stress']}' {o['stressUnit']} at {label}"
    return [o["spec"], o["uns"] or None, o["form"], label, _n(temp_c), _n(temp_f), _n(mpa), src, "", ""]


def build(obs, checks=()):
    rows = [row(o) for o in obs]
    tables = OrderedDict()
    for o, r in zip(obs, rows):
        tables.setdefault((o["source"], o["spec"]), []).append((o, r))
    for c in checks:
        key = (c["source"], c["spec"])
        if key not in tables:
            raise ValueError(f"verified.csv names unknown table {key}")
        for _, r in tables[key]:
            r[-2:] = [c["verifiedBy"], c["verifiedOn"]]
    return rows, tables


def _dump(payload: dict) -> str:
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    obs_p, out_p, review_p, sample_p = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    urls = {(s["id"], f.get("spec")): f["url"] for s in manifest["sources"] for f in s["files"]}
    checks_p = obs_p.parent / "verified.csv"
    rows, tables = build(load(obs_p), load(checks_p) if checks_p.exists() else ())
    dataset = {
        "name": NAME,
        "version": VERSION,
        "kind": "transcribed",
        "source": ("ASME Section VIII Division 1 maximum allowable stress (Section II Part D) for a few plate specs, as "
                   "printed by Outokumpu (stainless and duplex SA-240, MPa at RT/100/200/400 °C) and metalspiping.com "
                   "(SA-516 Gr.55-70, SB-265 Gr.2, ksi by °F); extracted by scripts/stress.sec2d-small. "
                   "Single source per row."),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/stress.sec2d-small/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}; Section II-D edition not stated by either vendor",
        "license": "Factual data from public vendor pages; per-source attribution in scripts/stress.sec2d-small/SOURCE.md",
        "unitsIn": "MPa, ksi, °C, °F",
        "units": {"stress": "MPa", "temperature": "C"},
        "note": ("Preliminary-design aid only (PRD §15): S for the helper's UG-27/UG-32 lines; the user can edit or "
                 "type S. Key: spec + temp (label as printed). tempC/tempF: upper bound of the printed row (metal "
                 "temperature not exceeding); RT has no number (the source's room-temperature column). Values "
                 "between rows: linear interpolation, as Section II-D allows. Not cross-checked by a second source; "
                 "verifiedBy 'human:<login>' = the maintainer checked the whole source table."),
        "columns": COLUMNS,
        "rows": rows,
    }
    out_p.write_text(_dump(dataset), encoding="utf-8")
    md = ["# stress.sec2d-small extraction review", "", "Generated by `scripts/stress.sec2d-small/generate.py`.", "",
          f"{len(rows)} rows in {len(tables)} source tables. **No row has a second source**: Outokumpu covers "
          "stainless and duplex SA-240 only, metalspiping covers SA-516 and SB-265 only, and Alleima's table is "
          "ASME B31.3 (piping), not Section VIII-1. The maintainer chose single-source vendor rows on 2026-12-01.", "",
          f"Maintainer check: {sum(1 for rs in tables.values() if rs[0][1][-2])} of {len(tables)} tables checked "
          "against their source (input/verified.csv).", "",
          "## Open items", "",
          "- Neither vendor states the Section II-D edition. Values change between editions; check against the edition "
          "you design to.",
          "- Outokumpu prints values for hot-rolled plate; SA-240 plate is assumed (Table 9 footnote 'For hot rolled "
          "plate from ... ASME IID Tables 1A and 1B').",
          "- Duplex S31803 has no 400 °C value (the source prints '–'; Section VIII-1 limits duplex grades well below "
          "that).",
          "- Carbon steel pipe and forgings (SA-106 B, SA-105), Cr-Mo and stainless pipe have no Section VIII-1 vendor "
          "table found; the helper takes S typed by the user for those.", ""]
    review_p.write_text("\n".join(md), encoding="utf-8")
    sm = ["# stress.sec2d-small: maintainer check (every row)", "",
          "Open each source table, compare every value, and tick the table. Ticked tables get "
          "`verifiedBy` on all their rows.", ""]
    for (src, spec), rs in tables.items():
        url = urls.get((src, spec)) or urls.get((src, "SA-240"))
        unit = rs[0][0]["stressUnit"]
        vals = ", ".join(f"{r[3]}: {o['stress']}" for o, r in rs)
        tick = "x" if rs[0][1][-2] else " "
        sm.append(f"- [{tick}] **{spec}** ({src}, {len(rs)} rows, {unit} as printed; {url}): {vals}")
    sample_p.write_text("\n".join(sm) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} rows ({len(tables)} tables) to {out_p}; review {review_p}; check list {sample_p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
