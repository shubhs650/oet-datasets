#!/usr/bin/env python3
"""Extract material families, specs, product forms and densities from pinned source snapshots.

Usage:  python -I scripts/materials/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/materials/sources.json (download them once; see
SOURCE.md). Every file's sha256 is checked before parsing. Output rows (kind):

  family   a family of Tonnage docs/PRD.md §14 with its density cell (value, or lo-hi range)
  spec     a spec designation the PRD lists for a family, with the form(s) it prints, if any
  note     PRD text the parser could not turn into a spec (reported in REVIEW.md)
  title    the title ASTM gives a specification (form classified from it by generate.py)
  density  a density (kg/m3; value or lo-hi range) a second source prints for a named material
Nothing is typed by hand; generate.py applies naming.csv and the consensus rules.
"""
from __future__ import annotations

import csv
import html
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
from htmltables import sha256_file  # noqa: E402
import prd  # noqa: E402

FIELDS = ["kind", "source", "subject", "family", "form", "value", "lo", "hi", "text", "where"]
LB_IN3_TO_KG_M3 = 27679.9047102  # 1 lb/in3 = 0.45359237 kg / (0.0254 m)^3
_WS = re.compile(r"\s+")


def _row(kind, source, subject="", family="", form="", value=None, lo=None, hi=None, text="", where=""):
    f = lambda v: "" if v is None else (str(int(v)) if float(v).is_integer() else f"{v:.1f}")  # noqa: E731
    return {"kind": kind, "source": source, "subject": subject, "family": family, "form": form,
            "value": f(value), "lo": f(lo), "hi": f(hi), "text": text, "where": where}


def _text(raw: str) -> str:
    """HTML -> text with '|' between elements (scripts and styles dropped)."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "|", t))
    return re.sub(r"\s*\|[\s|]*", " | ", t)


def _pdf_text(path: pathlib.Path) -> list[str]:
    import pdfplumber  # imported here so HTML-only runs need no PDF library
    with pdfplumber.open(str(path)) as pdf:
        return [(p.extract_text() or "") for p in pdf.pages]


# --- Tonnage PRD §14 -------------------------------------------------------------------------------

def parse_prd(md: str, sid: str):
    fams, specs, notes = prd.parse_prd(md)
    out = []
    for fi, f in enumerate(fams):
        d = f["density"]
        if "values" in d:
            for i, v in enumerate(d["values"]):
                out.append(_row("family", sid, subject=f["label"], value=v, text=f["text"],
                                where=f"§14 row {fi:02d} value {i}"))
        else:
            out.append(_row("family", sid, subject=f["label"], lo=d["lo"], hi=d["hi"], text=f["text"],
                            where=f"§14 row {fi:02d}"))
    for si, s in enumerate(specs):
        for form in s["forms"] or [""]:
            out.append(_row("spec", sid, subject=s["name"], family=s["family"], form=form, text=s["text"],
                            where=f"§14 item {si:03d}"))
    for n in notes:
        out.append(_row("note", sid, text=n, where="§14"))
    return out


# --- ASTM catalogue search pages --------------------------------------------------------------------

def parse_astm_search(raw: str, sid: str, desig: str):
    """Title of the result whose product URL is the designation itself (a0516_a0516m-17.html)."""
    url = rf"{desig[0].lower()}{int(desig[1:]):04d}(?:_{desig[0].lower()}{int(desig[1:]):04d}m)?-[a-z0-9]+"
    pat = re.compile(r'<div class="search-title">\s*<a[^>]*href="https://store\.astm\.org/(' + url
                     + r')\.html"[^>]*>(.*?)</a>', re.S)
    m = pat.search(raw)
    if not m:
        raise SystemExit(f"{sid}: no search result for {desig}")
    title = _WS.sub(" ", html.unescape(m.group(2))).strip()
    return [_row("title", sid, subject=desig, text=title, where=f"store.astm.org/{m.group(1)}.html")]


# --- density tables ---------------------------------------------------------------------------------

def parse_etb(raw: str, sid: str):
    """Engineering ToolBox 'Metals and Alloys - Densities': 'name | kg/m3' pairs, values or a-b ranges."""
    t = _text(raw)
    start = t.index("Metal or Alloy")
    out = []
    for name, val in re.findall(r"\| ([A-Z][A-Za-z0-9 ,()/.-]*?) \| (\d{4,5}(?: - \d{4,5})?) (?=\|)", t[start:]):
        if "-" in val:
            lo, hi = (int(x) for x in val.split(" - "))
            out.append(_row("density", sid, subject=name.strip(), lo=lo, hi=hi, text=val, where="density table"))
        else:
            out.append(_row("density", sid, subject=name.strip(), value=int(val), text=val, where="density table"))
    return out


def parse_outokumpu(path: pathlib.Path, sid: str):
    """Physical-properties table (kg/dm3) keyed by Outokumpu name; the grade table gives each name's ASTM
    type and UNS number, which become the subject ('304L S30403'; duplex grades print no type: 'S32205')."""
    pages = _pdf_text(path)
    grade = {}
    for text in pages:
        for line in text.splitlines():
            m = re.match(r"^(\d{4}) 1\.\d{4} (\S+) (S\d{5})\d?\b", line)
            if m:
                typ = "" if m.group(2) in ("\u2013", "-") else m.group(2) + " "
                grade.setdefault(m.group(1), typ + m.group(3))
    out = []
    for pi, text in enumerate(pages):
        if "Density" not in text:
            continue
        for line in text.splitlines():
            m = re.match(r"^(\d{4}) 1\.\d{4} (\d+\.\d)\b", line)
            if m and m.group(1) in grade:
                v = float(m.group(2)) * 1000
                out.append(_row("density", sid, subject=grade[m.group(1)], value=v, text=f"{m.group(2)} kg/dm3",
                                where=f"page {pi + 1}, Outokumpu {m.group(1)}"))
    return out


def parse_datasheet_density(path: pathlib.Path, sid: str, subject: str):
    """One density from a maker's datasheet: 'g/cm3 ...8.44', 'Mg/m3 ...8.47', '8.82 g/cm3' or 'Density: 0.278 lb./in3'."""
    for pi, text in enumerate(_pdf_text(path)):
        flat = _WS.sub(" ", text)
        for pat, unit in ((r"(?:gram/cc|g/cc|g/cm3|Mg/m3|Mg/m³)[ .…]*?(\d\.\d{1,2})\b", "g/cm3"),
                          (r"\b(\d[.,]\d{1,2}) g/cm3", "g/cm3"),
                          (r"Density:? (0\.\d{2,3}) ?lb\.?/in\.?3", "lb/in3")):
            if "Density" not in flat:
                break
            m = re.search(pat, flat[flat.index("Density"):])
            if m:
                txt = m.group(1).replace(",", ".")
                v = float(txt) * (1000 if unit == "g/cm3" else LB_IN3_TO_KG_M3)
                return [_row("density", sid, subject=subject, value=round(v), text=f"{m.group(1)} {unit}",
                             where=f"page {pi + 1}")]
    raise SystemExit(f"{sid}: no density found in {path.name}")


def parse_cda(raw: str, sid: str, subject: str):
    """Copper Development Association alloy page: 'Specific Gravity | 8.53'."""
    m = re.search(r"Specific Gravity \| (\d\.\d+)", _text(raw))
    if not m:
        raise SystemExit(f"{sid}: specific gravity not found")
    return [_row("density", sid, subject=subject, value=round(float(m.group(1)) * 1000), text=f"SG {m.group(1)}",
                 where="physical properties")]


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    src_dir, out_path = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    manifest = json.loads((HERE / "sources.json").read_text())
    rows = []
    for s in manifest["sources"]:
        for fd in s["files"]:
            f = src_dir / fd["file"]
            digest = sha256_file(f)
            if digest != fd["sha256"]:
                print(f"{f}: sha256 {digest} does not match sources.json {fd['sha256']}", file=sys.stderr)
                return 1
            parser, sid = s["parser"], s["id"]
            if parser == "prd":
                obs = parse_prd(f.read_text(encoding="utf-8"), sid)
            elif parser == "astm":
                obs = parse_astm_search(f.read_text(encoding="utf-8", errors="replace"), sid, fd["subject"])
            elif parser == "etb":
                obs = parse_etb(f.read_text(encoding="utf-8", errors="replace"), sid)
            elif parser == "outokumpu":
                obs = parse_outokumpu(f, sid)
            elif parser == "datasheet":
                obs = parse_datasheet_density(f, sid, fd["subject"])
            elif parser == "cda":
                obs = parse_cda(f.read_text(encoding="utf-8", errors="replace"), sid, fd["subject"])
            else:
                raise SystemExit(f"unknown parser {parser}")
            rows += obs
        n = sum(1 for r in rows if r["source"] == s["id"])
        print(f"{s['id']}: {n} observations")
    order = {k: i for i, k in enumerate(["family", "spec", "note", "title", "density"])}
    rows.sort(key=lambda r: (order[r["kind"]], r["source"], r["subject"], r["form"], r["where"]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
