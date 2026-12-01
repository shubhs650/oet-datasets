#!/usr/bin/env python3
"""Extract preset observations from the pinned source documents.

Usage:  python -I scripts/presets/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/presets/sources.json (download them once; see SOURCE.md).
Every file's sha256 is checked before parsing. Each source lists `extracts`: a regular expression applied to
the document text, and what each captured number is (dataset, key, column, unit, bound). Nothing is typed
by hand: a value enters the dataset only as a number captured from the source text, converted to SI here.

Extract types (all patterns run on text with whitespace collapsed to single spaces unless `lines`):
- value    the pattern matches exactly once; each `emit` names a group.
- findall  every match between optional `after`/`before` markers (at least one); `lines: true` runs the
           pattern per line (multiline), `dedouble: true` first undoes doubled bold characters.
- zip      two lines after `after`: `labels` and `values` (group `row`, space-separated); pairs them,
           keeping the first `take` labels.
Key templates use the pattern's groups, e.g. "PALL RING {label} METAL".
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from doctext import collapse, dedouble, page_texts  # noqa: E402

FIELDS = ["dataset", "key", "column", "value", "unit", "bound", "source", "srcText", "where"]

LB_FT3 = 0.45359237 / 0.3048 ** 3          # kg/m3 per lb/ft3 (exact definitions)
LB_FT2 = 0.45359237 / 0.3048 ** 2          # kg/m2 per lb/ft2
G0 = 9.80665                               # standard gravity, kN/m2 -> kg/m2

# unit -> (SI unit, factor)
UNITS = {
    "kg/m3": ("kg/m3", 1.0), "lb/ft3": ("kg/m3", LB_FT3), "g/cm3": ("kg/m3", 1000.0),
    "kg/m2": ("kg/m2", 1.0), "lb/ft2": ("kg/m2", LB_FT2), "kN/m2": ("kg/m2", 1000.0 / G0),
    "kg/m": ("kg/m", 1.0),
    "mm": ("mm", 1.0), "in": ("mm", 25.4), "ft": ("mm", 304.8),
    "count": ("count", 1.0), "ratio": ("ratio", 1.0), "deg": ("deg", 1.0), "text": ("text", 1.0),
}


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_number(text: str, numfmt: str = "en") -> float:
    t = text.strip().replace(" ", "").replace(" ", "")
    if numfmt == "de":                       # 1.000 = one thousand, 0,5 = one half
        t = t.replace(".", "").replace(",", ".")
    m = re.fullmatch(r"(\d+)[ -](\d+)/(\d+)", text.strip())   # '1 1/2', '1-1/4'
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.fullmatch(r"(\d+)/(\d+)", t)
    if m:
        return int(m.group(1)) / int(m.group(2))
    return float(t)


def _region(text: str, after: str | None, before: str | None) -> str:
    if after:
        m = re.search(after, text, re.M)
        if not m:
            raise ValueError(f"marker not found: {after!r}")
        text = text[m.end():]
    if before:
        m = re.search(before, text, re.M)
        if m:
            text = text[:m.start()]
    return text


def _emit(spec, emit, groups, matched, source, where):
    raw = groups[emit.get("group", "v")]
    unit = emit.get("unit", spec.get("unit"))
    si_unit, factor = UNITS[unit]
    if si_unit == "text":
        value = raw
    else:
        value = parse_number(raw, spec.get("numfmt", "en")) * factor
    key = emit.get("key", spec.get("key", "")).format(**groups)
    return {
        "dataset": emit.get("dataset", spec.get("dataset")), "key": key,
        "column": emit.get("column", spec.get("column")),
        "value": value if isinstance(value, str) else f"{value:.6g}",
        "unit": si_unit, "bound": emit.get("bound", spec.get("bound", "nominal")),
        "source": source, "srcText": collapse(matched), "where": where,
    }


def run_extract(spec: dict, pages: list[str], source: str) -> list[dict]:
    kind = spec.get("type", "value")
    page = spec.get("page")
    texts = [pages[page - 1]] if page else pages
    where = f"{spec['file']}" + (f" p{page}" if page else "")
    emits = spec.get("emit") or [{}]
    out = []
    if kind == "value":
        hits = [m for t in texts for m in re.finditer(spec["pattern"], collapse(t))]
        if len(hits) != 1:
            raise ValueError(f"{where}: pattern {spec['pattern']!r} matched {len(hits)} times, expected 1")
        m = hits[0]
        out += [_emit(spec, e, m.groupdict(), m.group(0), source, where) for e in emits]
    elif kind == "findall":
        for t in texts:
            if spec.get("lines"):
                body = "\n".join(dedouble(ln) if spec.get("dedouble") else ln for ln in t.split("\n"))
                body = _region(body, spec.get("after"), spec.get("before"))
                ms = list(re.finditer(spec["pattern"], body, re.M))
            else:
                body = _region(collapse(t), spec.get("after"), spec.get("before"))
                ms = list(re.finditer(spec["pattern"], body))
            for m in ms:
                out += [_emit(spec, e, m.groupdict(), m.group(0), source, where) for e in emits]
        if not out:
            raise ValueError(f"{where}: pattern {spec['pattern']!r} found nothing")
    elif kind == "zip":
        body = _region("\n".join(texts), spec.get("after"), spec.get("before"))
        lab = re.search(spec["labels"], body, re.M)
        val = re.search(spec["values"], body, re.M)
        if not lab or not val:
            raise ValueError(f"{where}: zip lines not found")
        labels, values = lab.group("row").split(), val.group("row").split()
        take = spec.get("take", len(labels))
        if len(labels) != len(values) or take > len(labels):
            raise ValueError(f"{where}: {len(labels)} labels vs {len(values)} values")
        for label, v in list(zip(labels, values))[:take]:
            text = f"{lab.group(0)} / {val.group(0)} [{label}: {v}]"
            out += [_emit(spec, e, {"label": label, "v": v}, text, source, where) for e in emits]
    else:
        raise ValueError(f"unknown extract type {kind!r}")
    return out


def extract_all(cfg: dict, src_dir: pathlib.Path) -> list[dict]:
    rows, cache = [], {}
    for s in cfg["sources"]:
        for f in s["files"]:
            p = src_dir / f["file"]
            if not p.exists():
                raise SystemExit(f"missing source file {p} (download {f['url']})")
            got = sha256_file(p)
            if got != f["sha256"]:
                raise SystemExit(f"{p.name}: sha256 {got} differs from sources.json {f['sha256']}")
            cache[f["file"]] = page_texts(p)
        for spec in s["extracts"]:
            rows += run_extract(spec, cache[spec["file"]], s["id"])
    rows.sort(key=lambda r: (r["dataset"], r["key"], r["column"], r["source"], r["srcText"]))
    return rows


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    rows = extract_all(cfg, pathlib.Path(argv[1]))
    with open(argv[2], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} observations -> {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
