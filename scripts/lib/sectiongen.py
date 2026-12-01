"""Build a section.<region> dataset, its verification file and REVIEW.md from committed observations.

Used by scripts/section.<region>/generate.py, which supplies the dataset metadata (CONFIG).
Rule (no value is typed by hand): see sections.consensus. Sources marked "compareOnly" in sources.json
are left out of the consensus and compared with the kept rows in REVIEW.md. Kept rows carry the printed text of the
highest-precedence agreeing source in srcValue and verifiedBy = CONFIG['verifier'].
"""
from __future__ import annotations

import csv
import json
import re
from decimal import Decimal

from sections import agree, consensus, kg_per_m_value, obs_mass, parse_number

COLUMNS = ["designation", "series", "kgPerM", "srcValue", "verifiedBy", "verifiedOn"]
# Mass per metre of steel per cm2 of section area at 7850 kg/m3 (EN 10365 / IS 808 basis): 0.785 kg/m.
KG_PER_M_PER_CM2 = Decimal("0.785")
AREA_FLAG = Decimal("0.01")  # report a source whose mass and area differ by more than 1 % (and its rounding)


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _nat_key(designation: str):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", designation)]


def _sort_key(series_order: list[str]):
    def k(r):
        s = r["series"]
        return (series_order.index(s) if s in series_order else len(series_order), s, _nat_key(r["designation"]))
    return k


def area_flags(obs: list[dict]) -> list[dict]:
    """Observations whose printed mass differs from 0.785 x printed area (cm2) beyond rounding + 1 %."""
    out = []
    for o in obs:
        a = parse_number(o.get("areaText", ""))
        if a is None or o["unit"] != "kg/m":
            continue
        m = obs_mass(o)
        calc = KG_PER_M_PER_CM2 * a.value
        slack = m.half + KG_PER_M_PER_CM2 * a.half + AREA_FLAG * m.kg
        if abs(m.kg - calc) > slack:
            out.append({**o, "calc": calc, "dev": (m.kg - calc) / calc * 100})
    return out


def compare_ids(sources: dict) -> list[str]:
    """Sources marked "compareOnly" in sources.json: reported in REVIEW.md, never counted by consensus."""
    return [s["id"] for s in sources["sources"] if s.get("compareOnly")]


def build(obs: list[dict], sources: dict, cfg: dict):
    prec = {s["id"]: s["precedence"] for s in sources["sources"]}
    cmp_ids = set(compare_ids(sources))
    acc, rev = consensus([o for o in obs if o["source"] not in cmp_ids], prec)
    for r in rev:  # show what a comparison source prints for a left-out designation (information only)
        for o in obs:
            if o["source"] in cmp_ids and o["designation"] == r["designation"]:
                r["values"].setdefault(f"{o['source']} (comparison)", o["massText"])
    key = _sort_key(cfg["seriesOrder"])
    acc.sort(key=key)
    rev.sort(key=key)
    retrieved = sources["retrieved"]
    rows, vrows = [], []
    for a in acc:
        unit = a["unit"]
        src = f"{a['massText']} {unit} [{a['source']}]; agree: {'+'.join(a['agree'])}"
        rows.append([a["designation"], a["series"], kg_per_m_value(a["obs"]), src, cfg["verifier"], retrieved])
        second = next(o for o in a["agreeObs"] if o["source"] != a["source"])
        vrows.append([a["designation"], kg_per_m_value(second), f"{second['massText']} {second['unit']}",
                      second["source"]])
    dataset = {
        "name": cfg["name"], "version": cfg["version"], "kind": "transcribed",
        "source": cfg["source"], "sourceUrl": cfg["sourceUrl"],
        "sourceRevision": f"sources retrieved {retrieved}", "license": cfg["license"],
        "unitsIn": cfg["unitsIn"], "units": {"mass": "kg", "length": "mm"}, "note": cfg["note"],
        "columns": COLUMNS, "rows": rows,
    }
    verification = {
        "name": f"{cfg['name']}.verification", "dataset": cfg["name"], "version": cfg["version"],
        "note": "Second-source mass for every row: an agreeing source other than the one whose text was kept.",
        "retrieved": retrieved, "columns": ["designation", "kgPerM", "srcText", "source"], "rows": vrows,
    }
    return dataset, verification, acc, rev


def comparison_md(sid: str, title: str, obs: list[dict], acc: list[dict], rev: list[dict], cfg: dict) -> list[str]:
    """REVIEW.md section: kept rows against a comparison-only source, and what only that source prints."""
    theirs: dict[str, list[dict]] = {}
    for o in obs:
        if o["source"] == sid:
            theirs.setdefault(o["designation"], []).append(o)
    same, differ, missing = 0, [], 0
    for a in acc:
        os_ = theirs.get(a["designation"])
        if not os_:
            missing += 1
        elif all(agrees(a["obs"], o) for o in os_):
            same += 1
        else:
            differ.append((a, os_))
    ours = {a["designation"] for a in acc} | {r["designation"] for r in rev}
    only = sorted((os_[0] for d, os_ in theirs.items() if d not in ours), key=_sort_key(cfg["seriesOrder"]))
    L = [f"## Comparison with {sid}: {title} (not counted)", "",
         f"Of the {len(acc)} kept rows, {same} print the same mass in {sid}, {len(differ)} a different one "
         f"(listed), and {missing} were not read from it.", "",
         f"| designation | kept | {sid} |", "| --- | --- | --- |"]
    for a, os_ in differ:
        L.append(f"| {a['designation']} | {a['massText']} {a['unit']} | {' / '.join(o['massText'] for o in os_)} |")
    L += ["", f"Designations read only from {sid}: "
          + (", ".join(f"{o['designation']} ({o['massText']})" for o in only) or "none") + ".", ""]
    return L


def review_md(cfg: dict, obs: list[dict], acc: list[dict], rev: list[dict], extra: str = "",
              sources: dict | None = None) -> str:
    by_series: dict[str, int] = {}
    for a in acc:
        by_series[a["series"]] = by_series.get(a["series"], 0) + 1
    L = [f"# {cfg['name']} extraction review", "",
         f"Generated by `scripts/{cfg['name']}/generate.py`. Rows below were **left out** of "
         f"`datasets/{cfg['name']}.json` (or are flagged) and need a human with the source documents.", "",
         f"Kept: {len(acc)} rows ({', '.join(f'{s} {n}' for s, n in by_series.items())}). Left out: {len(rev)} designations.",
         ""]
    if extra:
        L += [extra.rstrip(), ""]
    L += ["## Left out", "", "| designation | series | reason | values by source |", "| --- | --- | --- | --- |"]
    for r in rev:
        vals = ", ".join(f"{s}: {t}" for s, t in r["values"].items())
        L.append(f"| {r['designation']} | {r['series']} | {r['reason']} | {vals} |")
    L += ["", "## Kept rows with a dissenting or self-contradicting source", "",
          "| designation | kept | dissent |", "| --- | --- | --- |"]
    for a in acc:
        if a["dissent"] or a["selfConflict"]:
            d = [f"{s}: {t}" for s, t in a["dissent"].items()]
            d += [f"{s}: {' / '.join(t)} (contradicts itself)" for s, t in a["selfConflict"].items()]
            L.append(f"| {a['designation']} | {a['massText']} {a['unit']} ({'+'.join(a['agree'])}) | {', '.join(d)} |")
    L.append("")
    for src in (sources or {}).get("sources", []):
        if src.get("compareOnly"):
            L += comparison_md(src["id"], src.get("short", src["title"]), obs, acc, rev, cfg)
    if L[-1] == "":
        L.pop()
    flags = area_flags(obs)
    L += ["", "## Printed mass vs 0.785 x printed area beyond rounding + 1 %", "",
          "Information only (some sections are rolled to a different density basis or have rounded areas); "
          "it does not change the kept value.", "",
          "| designation | source | mass | area cm2 | 0.785 x area | deviation |", "| --- | --- | --- | --- | --- | --- |"]
    for f in sorted(flags, key=lambda f: (_nat_key(f["designation"]), f["source"])):
        L.append(f"| {f['designation']} | {f['source']} | {f['massText']} | {f['areaText']} | "
                 f"{f['calc']:.2f} | {f['dev']:+.2f} % |")
    return "\n".join(L) + "\n"


def write_json(path, obj) -> None:
    """Datasets keep one row per line (compact, diff-friendly), like pipe.b36."""
    head = {k: v for k, v in obj.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in obj["rows"])
    text = text[:-2] + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(obs_path, sources_path, cfg, dataset_path, verification_path, review_path, extra_review: str = ""):
    obs = load(obs_path)
    with open(sources_path, encoding="utf-8") as fh:
        sources = json.load(fh)
    dataset, verification, acc, rev = build(obs, sources, cfg)
    write_json(dataset_path, dataset)
    write_json(verification_path, verification)
    with open(review_path, "w", encoding="utf-8") as fh:
        fh.write(review_md(cfg, obs, acc, rev, extra_review, sources))
    print(f"{cfg['name']}: {len(acc)} rows kept, {len(rev)} left out -> {dataset_path}")
    return dataset, acc, rev


def agrees(a: dict, b: dict) -> bool:
    return agree(obs_mass(a), obs_mass(b))
