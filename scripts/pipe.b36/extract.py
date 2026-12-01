#!/usr/bin/env python3
"""Extract pipe OD / wall observations from the pinned source snapshots.

Usage:  python -I scripts/pipe.b36/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/pipe.b36/sources.json (download
them once; see SOURCE.md). Every file's sha256 is checked before parsing.

Output: one row per (source, NPS, schedule designation) cell found in a source,
with the number exactly as printed (srcText) and converted to inches. No
consensus is applied here; generate.py does that. Nothing is typed by hand.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables, sha256_file  # noqa: E402
from pipenorm import (  # noqa: E402
    first_number_text, nps_label, parse_nps, parse_number, parse_schedules,
)

MM_PER_IN = 25.4
KG_PER_M_PER_LB_PER_FT = 0.45359237 / 0.3048  # exact unit definitions

FIELDS = ["source", "nps", "schedule", "designations", "odIn", "wallIn", "massKgPerM",
          "odText", "wallText", "massText", "where"]


def _obs(source, nps, sched, od_in, wall_in, od_text, wall_text, where,
         mass=None, mass_text="", designations=None):
    """designations: every designation the source prints for this one cell, e.g. 'col:40S/40/STD'
    when a column header combines several, or 'row:STD/40' when a row names them."""
    return {
        "source": source, "nps": nps_label(nps), "schedule": sched, "designations": designations or "",
        "odIn": "" if od_in is None else f"{od_in:.4f}",
        "wallIn": f"{wall_in:.5f}",
        "massKgPerM": "" if mass is None else f"{mass:.4f}",
        "odText": od_text, "wallText": wall_text, "massText": mass_text,
        "where": where,
    }


def _plausible(od_in, wall_in) -> bool:
    return wall_in > 0 and (od_in is None or wall_in < od_in / 2)


def _matrix_tables(html: str):
    """Yield (table index, grid, header row index) for NPS x schedule matrices."""
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 3:
            continue
        hdr_i = next((i for i, r in enumerate(g[:4])
                      if r and parse_nps(r[0]) is None
                      and sum(1 for c in r[1:] if parse_schedules(c)) >= 2), None)
        if hdr_i is not None:
            yield ti, g, hdr_i


def _suspect(raw: str, w: float) -> bool:
    """An inch wall printed without a decimal point (e.g. '312' for .312) is a typo."""
    return "." not in raw and w >= 1


def parse_matrix(html: str, sid: str):
    """Tables laid out as NPS rows x schedule columns, inch values (Wikipedia, Engineers Edge,
    Engineering ToolBox d_1337). OD comes from a column headed OD/O.D./Outside, or from another
    table of the same source for the same NPS."""
    out, rejected, od_by_nps, pending = [], [], {}, []
    for ti, g, hdr_i in _matrix_tables(html):
        hdr = g[hdr_i]
        od_col = next((j for j, c in enumerate(hdr) if re.match(r"(OD|O\.D\.|Outside)", c)), None)
        sched_cols = {j: parse_schedules(c) for j, c in enumerate(hdr)
                      if j > 0 and j != od_col and parse_schedules(c)}
        for r in g[hdr_i + 1:]:
            nps = parse_nps(r[0]) if r else None
            if nps is None:
                continue
            od_text = first_number_text(r[od_col]) if od_col is not None else ""
            if od_text:
                od_by_nps.setdefault(nps, (float(od_text), od_text))
            for j, scheds in sched_cols.items():
                raw = r[j].strip() if j < len(r) else ""
                wt = first_number_text(raw)
                if wt:
                    pending.append((nps, scheds, raw, wt, f"table {ti}, column '{hdr[j]}'"))
    for nps, scheds, raw, wt, where in pending:
        od_in, od_text = od_by_nps.get(nps, (None, ""))
        w = float(wt)
        if _suspect(raw, w) or not _plausible(od_in, w):
            rejected.append((sid, nps_label(nps), "/".join(scheds), raw, where))
            continue
        for s in scheds:
            out.append(_obs(sid, nps, s, od_in, w, od_text, wt, where,
                            designations="col:" + "/".join(scheds)))
    return out, rejected


def parse_wermac(html: str, sid: str):
    """B36.10 listing: NPS (DN) | ID (STD/XS/XXS or ...) | SCH | OD inch (mm) | WT inch (mm) | lb/ft (kg/m)."""
    out, rejected = [], []
    for ti, g in enumerate(read_tables(html)):
        if not g or len(g[0]) < 6 or not g[0][0].startswith("NPS") or g[0][2] != "SCH":
            continue
        for ri, r in enumerate(g[1:], start=1):
            nps = parse_nps(r[0])
            if nps is None:
                continue
            scheds = parse_schedules(r[1]) + [s for s in parse_schedules(r[2]) if s not in parse_schedules(r[1])]
            if not scheds:
                continue  # wall without a schedule designation
            od_text, wt = first_number_text(r[3]), first_number_text(r[4])
            m = re.search(r"\(([\d.]+)\)", r[5])
            mass_text = m.group(1) if m else ""
            od_in, w = float(od_text), float(wt)
            where = f"table {ti}, row {ri}"
            if not _plausible(od_in, w):
                rejected.append((sid, nps_label(nps), "/".join(scheds), r[4], where))
                continue
            for s in scheds:
                out.append(_obs(sid, nps, s, od_in, w, od_text, wt, where,
                                float(mass_text) if mass_text else None,
                                f"{mass_text} kg/m" if mass_text else "", "row:" + "/".join(scheds)))
    return out, rejected


def parse_tubingchina(html: str, sid: str):
    out, rejected = [], []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 50 or not g[0] or g[0][0] != "NPS":
            continue
        for ri, r in enumerate(g):
            nps = parse_nps(r[0])
            scheds = parse_schedules(r[2])
            if nps is None or not scheds:
                continue
            od_text, wt, mt = first_number_text(r[1]), first_number_text(r[3]), first_number_text(r[5])
            if not od_text or not wt:
                continue
            od_in, w = float(od_text), float(wt)
            where = f"table {ti}, row {ri}"
            if not _plausible(od_in, w):
                rejected.append((sid, nps_label(nps), r[2], wt, where))
                continue
            mass = float(mt) * KG_PER_M_PER_LB_PER_FT if mt else None
            for s in scheds:
                out.append(_obs(sid, nps, s, od_in, w, od_text, wt, where, mass, f"{mt} lb/ft" if mt else "",
                                "row:" + "/".join(scheds)))
    return out, rejected


def parse_engineeringtoolbox(html: str, sid: str):
    out, rejected = [], []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 50 or not g[0] or not g[0][0].startswith("Diameter Nominal"):
            continue
        for ri, r in enumerate(g):
            nps = parse_nps(r[0])
            if nps is None:
                continue
            scheds = parse_schedules(r[2]) + [s for s in parse_schedules(r[3]) if s not in parse_schedules(r[2])]
            if not scheds:
                continue  # non-schedule wall
            od_text, wt, mt = first_number_text(r[4]), first_number_text(r[5]), first_number_text(r[8])
            if not od_text or not wt:
                continue
            od_in, w = float(od_text) / MM_PER_IN, float(wt) / MM_PER_IN
            where = f"table {ti}, row {ri}"
            if not _plausible(od_in, w):
                rejected.append((sid, nps_label(nps), "/".join(scheds), wt, where))
                continue
            mass = float(mt) if mt else None
            for s in scheds:
                out.append(_obs(sid, nps, s, od_in, w, f"{od_text} mm", f"{wt} mm", where, mass,
                                f"{mt} kg/m" if mt else "", "row:" + "/".join(scheds)))
    return out, rejected


PARSERS = {
    "wikipedia": parse_matrix,
    "wermac": parse_wermac,
    "engineersedge": parse_matrix,
    "engineeringtoolbox-wall": parse_matrix,
    "tubingchina": parse_tubingchina,
    "engineeringtoolbox-metric": parse_engineeringtoolbox,
}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    src_dir, out_path = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows, rejected = [], []
    for s in manifest["sources"]:
        n_obs = n_rej = 0
        for fd in s["files"]:
            f = src_dir / fd["file"]
            digest = sha256_file(f)
            if digest != fd["sha256"]:
                print(f"{f}: sha256 {digest} does not match sources.json {fd['sha256']}", file=sys.stderr)
                return 1
            obs, rej = PARSERS[s["id"]](f.read_text(encoding="utf-8", errors="replace"), s["id"])
            rows += obs
            rejected += rej
            n_obs, n_rej = n_obs + len(obs), n_rej + len(rej)
        print(f"{s['id']}: {n_obs} observations from {len(s['files'])} file(s), {n_rej} rejected")
    seen, unique = set(), []
    for r in rows:  # overlapping pages (wermac parts i and j) repeat identical rows
        k = (r["source"], r["nps"], r["schedule"], r["wallIn"], r["odIn"])
        if k not in seen:
            seen.add(k)
            unique.append(r)
    rows = sorted(unique, key=lambda r: (r["source"], float(parse_nps(r["nps"])), r["schedule"], r["where"]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    rej_path = out_path.with_name("rejected.csv")
    with rej_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["source", "nps", "schedule", "text", "where"])
        w.writerows(sorted(rejected))
    print(f"wrote {len(rows)} observations to {out_path}; {len(rejected)} rejected cells to {rej_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
