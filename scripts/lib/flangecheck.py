"""Checks and writers shared by the flange catalogue generators (flange.texasflange, flange.weldbend).
No data in here."""
from __future__ import annotations

import json

from pipenorm import parse_nps


def sanity_flags(rows: list[dict], type_order: list[str]) -> list[str]:
    """Weight should not fall as NPS rises (same class and type) or as class rises (same NPS and
    type). Series B rows identical to Series A rows are also listed. Rows are dicts with nps, cls,
    type and massKg."""
    flags = []
    by_ct: dict[tuple, list[dict]] = {}
    by_nt: dict[tuple, list[dict]] = {}
    for r in rows:
        by_ct.setdefault((r["cls"], r["type"]), []).append(r)
        by_nt.setdefault((r["nps"], r["type"]), []).append(r)
    for (cls, typ), rs in sorted(by_ct.items(), key=lambda kv: (type_order.index(kv[0][1]), kv[0][0])):
        rs = sorted(rs, key=lambda r: parse_nps(r["nps"]))
        for a, b in zip(rs, rs[1:]):
            if b["massKg"] < a["massKg"]:
                flags.append(f"Class {cls} {typ}: NPS {b['nps']} ({b['massKg']} kg) lighter than NPS {a['nps']} ({a['massKg']} kg)")
    for (nps, typ), rs in sorted(by_nt.items(), key=lambda kv: (type_order.index(kv[0][1]), parse_nps(kv[0][0]))):
        rs = sorted(rs, key=lambda r: r["cls"])
        for a, b in zip(rs, rs[1:]):
            if b["massKg"] < a["massKg"]:
                flags.append(f"NPS {nps} {typ}: Class {b['cls']} ({b['massKg']} kg) lighter than Class {a['cls']} ({a['massKg']} kg)")
    idx = {(r["nps"], r["cls"], r["type"]): r for r in rows}
    same: dict[tuple, list[str]] = {}
    for (nps, cls, typ), r in sorted(idx.items(), key=lambda kv: (kv[0][1], kv[0][2], parse_nps(kv[0][0]))):
        if typ in ("WN-B", "BL-B"):
            a = idx.get((nps, cls, typ[:2]))
            if a and a["massKg"] == r["massKg"]:
                same.setdefault((cls, typ), []).append(nps)
    for (cls, typ), sizes in same.items():
        flags.append(f"Class {cls} {typ}: same weight as Series A at NPS {', '.join(sizes)}")
    return flags


def dump_rows(rows: list[list]) -> str:
    return ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in rows)


def write_table_json(meta: dict, rows: list[list], path) -> None:
    """meta (with 'columns') pretty-printed, then one row per line."""
    head = json.dumps(meta, indent=2, ensure_ascii=False)[:-2]
    path.write_text(head + ',\n  "rows": [\n' + dump_rows(rows) + "\n  ]\n}\n", encoding="utf-8")
