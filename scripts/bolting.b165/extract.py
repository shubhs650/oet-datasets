#!/usr/bin/env python3
"""Extract B16.5 flange bolting and heavy hex nut observations from the pinned source snapshots.

Usage:  python -I scripts/bolting.b165/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/bolting.b165/sources.json (download them once;
see SOURCE.md). Every file's sha256 is checked before parsing.

Output: one row per cell a source prints, with the text exactly as printed and a canonical value
(count as an integer, inch sizes as exact fraction labels such as '1-1/8'). No consensus is
applied here; generate.py does that. Nothing is typed by hand.

Items and fields:
  flange  key 'nps|cls'  fields count, dia (in), length (stud length for raised-face flanges, in)
  nut     key bolt size  fields F (width across flats, basic), H (thickness, basic), lb (printed
                         approximate weight per nut; verification only)
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables, sha256_file  # noqa: E402
from inchfrac import label, normalize, parse_inch, snap  # noqa: E402

FIELDS = ["source", "file", "item", "key", "field", "value", "text", "where"]
EIGHTH = Fraction(1, 8)
SIXTEENTH = Fraction(1, 16)
CLASSES = (150, 300, 400, 600, 900, 1500, 2500)


def _obs(source, item, key, field, value, text, where):
    return {"source": source, "item": item, "key": key, "field": field, "value": value,
            "text": text, "where": where}


def _nps(text: str) -> str | None:
    v = parse_inch(text)
    return label(v) if v is not None and v > 0 else None


def _dia(text: str) -> str | None:
    """A bolt diameter: exact fraction, or a 2-decimal print snapped to the nearest 1/8 in."""
    v = parse_inch(text)
    if v is None:
        return None
    s = snap(v, EIGHTH, 0.0051)
    return label(s) if s is not None else None


def _length(text: str) -> str | None:
    """A stud length: exact fraction, or a decimal print that is a whole 1/16 in."""
    v = parse_inch(text)
    if v is None or v <= 0:
        return None
    s = snap(v, SIXTEENTH, 1e-9)
    return label(s) if s is not None else None


def count_by_dia(text: str) -> tuple[int, Fraction] | None:
    """'8 x 1-1/8”' -> (8, 9/8)."""
    m = re.fullmatch(r"(\d+)\s*[x×]\s*(.+)", normalize(text))
    if not m:
        return None
    d = parse_inch(m.group(2))
    return (int(m.group(1)), d) if d is not None else None


def _class_from(text: str) -> int | None:
    m = re.search(r"(?:Class\s*|^)(\d{3,4})\b(?:\s*(?:LB|#))?", text, flags=re.I)
    if m and int(m.group(1)) in CLASSES:
        return int(m.group(1))
    return None


def _flange(sid, nps, cls, count_t, dia_t, len_t, where):
    out = []
    key = f"{nps}|{cls}"
    if count_t is not None and re.fullmatch(r"\d+", count_t.strip()):
        out.append(_obs(sid, "flange", key, "count", str(int(count_t)), count_t.strip(), where))
    if dia_t is not None:
        d = _dia(dia_t)
        if d:
            out.append(_obs(sid, "flange", key, "dia", d, dia_t.strip(), where))
    if len_t is not None:
        ln = _length(len_t)
        if ln:
            out.append(_obs(sid, "flange", key, "length", ln, len_t.strip(), where))
    return out


def parse_texasflange(html: str, sid: str):
    """Two wide tables: per class block '# Bolts | Dia | Length RF | Length RTJ'; RF length kept."""
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 5 or not any("Flanges" in c for c in g[0]):
            continue
        blocks = [(j, _class_from(c)) for j, c in enumerate(g[0]) if _class_from(c)]
        for r in g[3:]:
            nps = _nps(r[0])
            if not nps:
                continue
            for j, cls in blocks:
                if "RF" not in g[2][j + 2]:
                    continue
                out += _flange(sid, nps, cls, r[j], r[j + 1], r[j + 2], f"table {ti}, class {cls}, RF ({g[2][j + 2]})")
    return out


def parse_etb_flanges(html: str, sid: str):
    """One table per class: NPS | flange OD | No. of Bolts | Diameter of Bolts | hole | bolt circle."""
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 4 or not g[0][0].startswith("Nominal Pipe Size"):
            continue
        cls = _class_from(g[0][1])
        hdr = g[1]
        ci = hdr.index("No. of Bolts")
        di = hdr.index("Diameter of Bolts (inches)")
        for r in g[2:]:
            nps = _nps(r[0])
            if nps and cls:
                out += _flange(sid, nps, cls, r[ci], r[di], None, f"d_464 table {ti}, class {cls}")
    return out


def parse_etb_studs(html: str, sid: str):
    """One table per class (class from the table order of the h3 headings: 150, 300, 400, 600, 900, 1500)."""
    out = []
    heads = [int(m) for m in re.findall(r"Stud Charts - Class (\d+)", html)]
    tables = [g for g in read_tables(html) if g and g[0][:2] == ["NPS (in)", "No. of Studs"]]
    for ti, (g, cls) in enumerate(zip(tables, heads)):
        for r in g[1:]:
            nps = _nps(r[0])
            if nps:
                out += _flange(sid, nps, cls, r[1], r[2], r[3], f"d_1015 table {ti}, class {cls}")
    return out


def _classes_by_table(html: str) -> list[int | None]:
    last = None
    res = []
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>|<table\b", html, flags=re.S):
        if m.group(0).startswith("<table"):
            res.append(last)
        else:
            text = re.sub(r"<[^>]+>", " ", m.group(1))
            mm = re.search(r"Class (\d{3,4})", text)
            last = int(mm.group(1)) if mm and int(mm.group(1)) in CLASSES else None
    return res


def parse_pm(html: str, sid: str, page: str):
    """Project Materials pages: one table per class (h2 'Class 150 ...'), NPS | (dia/count/length...).
    The 'Class 900 and Above' table on the bolt chart page prints 'count x dia' per class column."""
    out = []
    classes = _classes_by_table(html)
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 3:
            continue
        hdr = [h.lower() for h in g[0]]
        cls = classes[ti] if ti < len(classes) else None
        if any("class" in h and "bolts" in h for h in hdr):  # '2” | 8 x 3/4” | 8 x 7/8” | 8 x 1”'
            col_cls = {j: _class_from(g[0][j]) for j in range(1, len(hdr))}
            for r in g[1:]:
                nps = _nps(r[0])
                for j, c in col_cls.items():
                    cd = count_by_dia(r[j]) if nps and c else None
                    if cd:
                        out += _flange(sid, nps, c, str(cd[0]), label(cd[1]), None,
                                       f"{page} table {ti}, class {c}")
            continue
        if cls is None:
            continue

        def col(pred):
            return next((j for j, h in enumerate(hdr) if pred(h)), None)
        ci = col(lambda h: "no. of bolts" in h or "number of bolts" in h)
        di = col(lambda h: "dia" in h)
        li = col(lambda h: "length" in h and "(mm)" not in h)
        if ci is None or di is None:
            continue
        for r in g[1:]:
            nps = _nps(r[0])
            if nps:
                out += _flange(sid, nps, cls, r[ci], r[di], r[li] if li is not None else None,
                               f"{page} table {ti}, class {cls}")
    return out


def parse_projectmaterials(html: str, sid: str, file: str):
    return parse_pm(html, sid, file.replace(".html", ""))


def _nut_rows(g, size_col, f_col, h_col, lb_col, sid, where):
    out = []
    for r in g:
        size = parse_inch(r[size_col]) if r and size_col < len(r) else None
        if size is None or size <= 0:
            continue
        key = label(size)
        if f_col is not None:
            f = parse_inch(r[f_col])
            if f is not None:
                out.append(_obs(sid, "nut", key, "F", label(f), r[f_col], where))
        if h_col is not None:
            h = parse_inch(r[h_col])
            if h is not None:
                out.append(_obs(sid, "nut", key, "H", label(h), r[h_col], where))
        if lb_col is not None and re.fullmatch(r"\d*\.\d+|\d+", r[lb_col].strip()):
            out.append(_obs(sid, "nut", key, "lb", r[lb_col].strip(), r[lb_col].strip(), where))
    return out


def _basic_cols(g, name_row, basic_row, names):
    """Index of the 'Basic' column under each header name (F, H/T)."""
    res = {}
    for j in range(len(g[0])):
        nm = g[name_row][j].strip()
        if nm in names and g[basic_row][j].strip().lower() == "basic" and names[nm] not in res:
            res[names[nm]] = j
    return res


def parse_wermac_nuts(html: str, sid: str):
    """Two tables: SIZE | F basic/max/min | C..., and SIZE | T basic/max/min."""
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 5 or g[0][0] != "SIZE":
            continue
        cols = _basic_cols(g, 1, 2, {"F": "F", "T": "H"})
        out += _nut_rows(g[3:], 0, cols.get("F"), cols.get("H"), None, sid, f"table {ti}")
    return out


def parse_engineersedge_nuts(html: str, sid: str):
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 5 or g[0][0] != "Nominal Thread Size":
            continue
        cols = _basic_cols(g, 0, 2, {"F": "F", "H": "H"})
        lb = next(j for j, c in enumerate(g[0]) if "Weight" in c)
        out += _nut_rows(g[3:], 0, cols["F"], cols["H"], lb, sid, f"table {ti}")
    return out


def parse_amesweb_nuts(html: str, sid: str):
    """One table with repeated 3-row headers; heavy hex nut H (not jam nut H1)."""
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 5 or g[0][0] != "Nominal Size":
            continue
        cols = _basic_cols(g, 0, 2, {"F": "F", "H": "H"})
        out += _nut_rows(g[3:], 0, cols["F"], cols["H"], None, sid, f"table {ti}")
    return out


PARSERS = {
    "texasflange": lambda html, sid, f: parse_texasflange(html, sid),
    "engineeringtoolbox": lambda html, sid, f: (parse_etb_flanges(html, sid) if "d464" in f
                                                else parse_etb_studs(html, sid)),
    "projectmaterials": parse_projectmaterials,
    "wermac": lambda html, sid, f: parse_wermac_nuts(html, sid),
    "engineersedge": lambda html, sid, f: parse_engineersedge_nuts(html, sid),
    "amesweb": lambda html, sid, f: parse_amesweb_nuts(html, sid),
}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    src_dir, out_path = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows = []
    for s in manifest["sources"]:
        n = 0
        for fd in s["files"]:
            f = src_dir / fd["file"]
            digest = sha256_file(f)
            if digest != fd["sha256"]:
                print(f"{f}: sha256 {digest} does not match sources.json {fd['sha256']}", file=sys.stderr)
                return 1
            obs = PARSERS[s["id"]](f.read_text(encoding="utf-8", errors="replace"), s["id"], fd["file"])
            rows += [dict(o, file=fd["file"]) for o in obs]
            n += len(obs)
        print(f"{s['id']}: {n} observations from {len(s['files'])} file(s)")
    seen, unique = set(), []
    for r in rows:
        k = (r["source"], r["file"], r["item"], r["key"], r["field"], r["value"])
        if k not in seen:
            seen.add(k)
            unique.append(r)

    def sort_key(r):
        parts = r["key"].split("|")
        return (r["source"], r["file"], r["item"], parse_inch(parts[0]), int(parts[1]) if len(parts) > 1 else 0,
                r["field"], r["where"])
    unique.sort(key=sort_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(unique)
    print(f"wrote {len(unique)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
