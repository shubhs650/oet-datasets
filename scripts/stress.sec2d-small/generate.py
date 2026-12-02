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
Version 1.0.0 tables are single-source (maintainer decision 2026-12-01): the maintainer checks whole source
tables; input/verified.csv (source, spec, verifiedBy, verifiedOn) records each checked table and every row of it
gets that verifiedBy / verifiedOn.

Version 1.1.0 (M7 D2) adds Outokumpu tables that no human has checked. Each of their rows is kept only when a
second source agrees: the Rolled Alloys ASME VIII-1 table (source role 'crosscheck', never a row of its own),
column mapped to the row's UNS in sources.json `columnUns`, linearly interpolated in °F at the row's temperature
(RT = 100 °F), within CROSSCHECK_TOL. Kept rows get verifiedBy 'script:stress-crosscheck'; the rest are left out
and listed in REVIEW.md. The checked 1.0.0 tables are cross-checked the same way for information only (REVIEW.md).
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import OrderedDict

HERE = pathlib.Path(__file__).resolve().parent
NAME = "stress.sec2d-small"
VERSION = "1.1.0"
CROSSCHECK_TOL = 0.02  # relative, plus half a printed unit (Outokumpu prints whole MPa)
PRINT_HALF_UNIT_MPA = 0.5
CROSSCHECK_BY = "script:stress-crosscheck"
CROSSCHECK_ON = "2026-12-02"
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


def row_temp_f(o: dict) -> float:
    """The row's metal temperature in °F for the cross-check: RT -> 100 °F (the room-temperature column)."""
    t = upper(o["temp"])
    if t is None:
        return 100.0
    return t if o["tempUnit"] == "F" else t * 9 / 5 + 32


def interp(series: list[tuple[float, float]], x: float) -> float | None:
    """Linear interpolation in a sorted (x, y) series; None outside it."""
    for (x0, y0), (x1, y1) in zip(series, series[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    if series and x == series[0][0]:
        return series[0][1]
    return None


def crosscheck_series(obs: list[dict], manifest: dict) -> dict[str, tuple[str, str, list[tuple[float, float]]]]:
    """UNS -> (source id, column, [(°F, MPa)]) from the cross-check sources."""
    out = {}
    for s in manifest["sources"]:
        if s.get("role") != "crosscheck":
            continue
        for col, uns_list in s["columnUns"].items():
            pts = sorted((float(o["temp"]), float(o["stress"]) * MPA_PER_KSI) for o in obs
                         if o["source"] == s["id"] and o["spec"] == col)
            if not pts:
                raise ValueError(f"{s['id']}: no observations for column '{col}'")
            for u in uns_list:
                out[u] = (s["id"], col, pts)
    return out


def check_row(o: dict, r: list, series) -> dict:
    """Compare a row with the cross-check source: {'ok', 'other', 'note'}."""
    hit = series.get(o["uns"])
    if hit is None:
        return {"ok": False, "other": None, "note": "no second source for this UNS"}
    src, col, pts = hit
    tf = row_temp_f(o)
    other = interp(pts, tf)
    if other is None:
        return {"ok": False, "other": None, "note": f"{src} '{col}' does not reach {tf:g} °F"}
    mpa = r[6]
    ok = abs(mpa - other) <= CROSSCHECK_TOL * max(mpa, other) + PRINT_HALF_UNIT_MPA
    return {"ok": ok, "other": other,
            "note": f"{src} '{col}' at {tf:g} °F = {other:.1f} MPa ({(mpa - other) / other * 100:+.1f} %)"}


def build(obs, checks=(), manifest=None):
    manifest = manifest or {"sources": []}
    cross_ids = {s["id"] for s in manifest["sources"] if s.get("role") == "crosscheck"}
    series = crosscheck_series(obs, manifest)
    obs = [o for o in obs if o["source"] not in cross_ids]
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
    results = {}
    kept_tables = OrderedDict()
    human_tables = {key for key, rs in tables.items() if rs[0][1][-2]}
    for key, rs in tables.items():
        human = key in human_tables
        kept = []
        for o, r in rs:
            res = check_row(o, r, series)
            results[id(r)] = res
            if not human and res["ok"]:
                r[-2:] = [CROSSCHECK_BY, CROSSCHECK_ON]
                r[7] += f"; cross-check {res['note']}"
            if human or res["ok"]:
                kept.append((o, r))
        if kept:
            kept_tables[key] = kept
    dropped = [(key, o, r, results[id(r)]) for key, rs in tables.items() for o, r in rs
               if key not in human_tables and not results[id(r)]["ok"]]
    kept_ids = {id(r) for rs in kept_tables.values() for _, r in rs}
    rows = [r for r in rows if id(r) in kept_ids]  # observation (page) order
    return rows, kept_tables, tables, results, dropped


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
    rows, tables, all_tables, results, dropped = build(load(obs_p), load(checks_p) if checks_p.exists() else (),
                                                        manifest)
    dataset = {
        "name": NAME,
        "version": VERSION,
        "kind": "transcribed",
        "source": ("ASME Section VIII Division 1 maximum allowable stress (Section II Part D) for a few plate specs, as "
                   "printed by Outokumpu (stainless, ferritic and duplex SA-240, MPa at RT/100/200/400 °C, and "
                   "high-temperature austenitic grades at 600-900 °C) and metalspiping.com (SA-516 Gr.55-70, SB-265 "
                   "Gr.2, ksi by °F); extracted by scripts/stress.sec2d-small. Rows added in 1.1.0 are kept only where "
                   "the Rolled Alloys Alloy Performance Guide (ASME 2007 VIII-1 Tables 1A/1B, plate) agrees."),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/stress.sec2d-small/SOURCE.md",
        "sourceRevision": f"sources retrieved {manifest['retrieved']}; Section II-D edition not stated by either vendor",
        "license": "Factual data from public vendor pages; per-source attribution in scripts/stress.sec2d-small/SOURCE.md",
        "unitsIn": "MPa, ksi, °C, °F",
        "units": {"stress": "MPa", "temperature": "C"},
        "note": ("Preliminary-design aid only (PRD §15): S for the helper's UG-27/UG-32 lines; the user can edit or "
                 "type S. Key: spec + temp (label as printed). tempC/tempF: upper bound of the printed row (metal "
                 "temperature not exceeding); RT has no number (the source's room-temperature column). Values "
                 "between rows: linear interpolation, as Section II-D allows. verifiedBy 'human:<login>' = the "
                 "maintainer checked the whole source table (1.0.0 tables); 'script:stress-crosscheck' = the row agrees "
                 "within 2 % + 0.5 MPa with the Rolled Alloys ASME VIII-1 table interpolated at its temperature (1.1.0 rows; "
                 "rows that did not agree or had no second value were left out). High-temperature grades (UNS-named "
                 "specs S30409, S30909, S31009, S30815) have rows at 600 °C and above only."),
        "columns": COLUMNS,
        "rows": rows,
    }
    out_p.write_text(_dump(dataset), encoding="utf-8")
    md = ["# stress.sec2d-small extraction review", "", "Generated by `scripts/stress.sec2d-small/generate.py`.", "",
          f"{len(rows)} rows in {len(tables)} source tables.", "",
          f"- 1.0.0 tables: single source, maintainer-checked ({sum(1 for rs in tables.values() if rs[0][1][-2].startswith('human:'))} "
          "tables, input/verified.csv).",
          f"- 1.1.0 tables (M7 D2): {sum(1 for r in rows if r[-2] == CROSSCHECK_BY)} rows kept because the Rolled Alloys "
          f"ASME VIII-1 table (2007 edition) agrees within {CROSSCHECK_TOL:.0%} + {PRINT_HALF_UNIT_MPA} MPa (half the "
          f"printed MPa unit); {len(dropped)} rows left out (marked **no** below).", "",
          "## Cross-check of every Outokumpu row against Rolled Alloys", "",
          "Rolled Alloys column interpolated linearly in °F at the row's temperature (RT = 100 °F), ksi × 6.894757.", "",
          "| spec | temp | MPa | Rolled Alloys | kept |", "| --- | --- | --- | --- | --- |"]
    for (src, spec), rs in all_tables.items():
        if src != "outokumpu":
            continue
        for o, r in rs:
            res = results[id(r)]
            human = r[-2].startswith("human:")
            kept = "1.0.0 (human)" if human else ("yes" if res["ok"] else "**no**")
            md.append(f"| {spec} | {r[3]} | {r[6]} | {res['note']}{'' if res['ok'] or res['other'] is None else ' **differs**'} | {kept} |")
    md += ["",
          "## Open items", "",
          "- Neither vendor states the Section II-D edition. Values change between editions; check against the edition "
          "you design to.",
          "- Outokumpu prints values for hot-rolled plate; SA-240 plate is assumed (Table 9 footnote 'For hot rolled "
          "plate from ... ASME IID Tables 1A and 1B').",
          "- Duplex S31803 has no 400 °C value (the source prints '–'; Section VIII-1 limits duplex grades well below "
          "that).",
          "- Carbon steel pipe and forgings (SA-106 B, SA-105), Cr-Mo plate and pipe (SA-387, SA-335), stainless pipe "
          "and forgings (SA-312, SA-182) and 347H have no Section VIII-1 vendor table found, and 321H (Outokumpu Table 8, "
          "600-800 °C) has no second source (metalspiping's P11, "
          "P91 and T91 pages print ASME B31.1/B31.3 values, not Section VIII-1); the helper takes S typed by the user "
          "for those.",
          "- Rolled Alloys prints the 2007 edition; a row it confirms agrees with that edition. Outokumpu does not state "
          "its edition.",
          "- High-temperature grades come from Outokumpu Table 8 (600-900 °C only; the table has no lower "
          "temperatures), so the helper has S for them only from 600 °C.",
          "- SA-240 S32101 (LDX 2101) values are Code Case 2418 values (both sources say so), not Table 1A.", ""]
    review_p.write_text("\n".join(md), encoding="utf-8")
    sm = ["# stress.sec2d-small: maintainer check (every row)", "",
          "Open each source table, compare every value, and tick the table. Ticked tables get "
          "`verifiedBy` on all their rows.", ""]
    for (src, spec), rs in tables.items():
        if not rs[0][1][-2].startswith("human:"):
            continue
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
