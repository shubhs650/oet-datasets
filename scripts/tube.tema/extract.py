#!/usr/bin/env python3
"""Extract BWG gauge walls, standard tube ODs and a tube ID chart from pinned source snapshots.

Usage:  python -I scripts/tube.tema/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/tube.tema/sources.json (download
them once; see SOURCE.md). Every file's sha256 is checked before parsing.

Output rows (kind):
  gauge  one BWG number -> wall in inches, as printed by a gauge table
  od     one tube OD label found in a source's list of tube sizes
  id     one tube ID (OD x BWG) printed by a tube chart, used as an arithmetic cross-check
Nothing is typed by hand; generate.py applies consensus.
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
from pipenorm import first_number_text, nps_label, parse_nps  # noqa: E402

FIELDS = ["kind", "source", "odIn", "bwg", "valueIn", "text", "where"]


def _row(kind, source, od=None, bwg="", value=None, text="", where=""):
    return {"kind": kind, "source": source,
            "odIn": "" if od is None else nps_label(od),
            "bwg": bwg, "valueIn": "" if value is None else f"{value:.5f}",
            "text": text, "where": where}


def _bwg_number(text: str) -> str:
    """'8' -> '8'; '(5/0)', '00 (2/0)', '0000' -> '' (only plain gauge numbers are kept)."""
    t = text.strip()
    return t if re.fullmatch(r"[1-9]\d?", t) else ""


def parse_gauge_table(html: str, sid: str):
    """Two-or-three column BWG tables: gauge | inches | (mm)."""
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 20:
            continue
        hdr = " ".join(g[0]).lower()
        if "bwg" not in hdr and "gauge" not in hdr:
            continue
        in_col = next((j for j, c in enumerate(g[0]) if "inch" in c.lower()), 1)
        for ri, r in enumerate(g[1:], start=1):
            bwg = _bwg_number(r[0])
            txt = first_number_text(r[in_col]) if in_col < len(r) else ""
            if bwg and txt:
                out.append(_row("gauge", sid, bwg=bwg, value=float(txt), text=txt,
                                where=f"table {ti}, row {ri}"))
    return out


def parse_usaindustries(html: str, sid: str):
    """The page's BWG chart is a script literal: gauges: [['8','0.165'], ...] and
    tubes: [['1/2', ',,,,,.024,...'], ...] where each tube string lists IDs aligned to gauges."""
    out = []
    m = re.search(r"gauges:\s*\[(.*?)\]\s*,\s*tubes:\s*\[(.*?)\]\s*\n\s*\]", html, re.S)
    if not m:
        raise SystemExit(f"{sid}: chart literal not found")
    gauges = re.findall(r"\['([0-9]+)','([0-9.]+)'\]", m.group(1))
    for i, (g, w) in enumerate(gauges):
        if _bwg_number(g):
            out.append(_row("gauge", sid, bwg=g, value=float(w), text=w, where=f"gauges[{i}]"))
    for od_label, ids in re.findall(r"\['([0-9 /]+)',\s*'([0-9.,]*)'\]", m.group(2)):
        od = parse_nps(od_label)
        if od is None:
            continue
        out.append(_row("od", sid, od=od, text=od_label, where="tubes list"))
        for i, idt in enumerate(ids.split(",")):
            if idt and i < len(gauges) and _bwg_number(gauges[i][0]):
                out.append(_row("id", sid, od=od, bwg=gauges[i][0], value=float(idt), text=idt,
                                where=f"tubes['{od_label}'][{i}]"))
    return out


def parse_wermac_tubing(html: str, sid: str):
    """Tube OD column of the 'Dimensions and weights of tubing' tables."""
    out, seen = [], set()
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 5 or not g[0] or g[0][0] != "Tube OD":
            continue
        for ri, r in enumerate(g):
            od = parse_nps(r[0])
            if od is not None and od not in seen:
                seen.add(od)
                out.append(_row("od", sid, od=od, text=r[0], where=f"table {ti}, row {ri}"))
    return out


def parse_tps_pdf(path: pathlib.Path, sid: str):
    """Tube OD (inch) labels at the start of the stock-size lines: 3/8“ 20 BWG / ..."""
    import pdfplumber  # imported here so HTML-only runs need no PDF library
    out, seen = [], set()
    with pdfplumber.open(str(path)) as pdf:
        for pi, page in enumerate(pdf.pages):
            for line in (page.extract_text() or "").splitlines():
                m = re.match(r'^\s*(\d+(?: - \d+/\d+|/\d+)?)\s*["“”]\s+\d+\s+BWG', line)
                if not m:
                    continue
                od = parse_nps(m.group(1).replace(" - ", " "))
                if od is not None and od not in seen:
                    seen.add(od)
                    out.append(_row("od", sid, od=od, text=m.group(1), where=f"page {pi + 1}"))
    return out


HTML_PARSERS = {
    "engineeringtoolbox": parse_gauge_table,
    "neutrium": parse_gauge_table,
    "wermac-bwg": parse_gauge_table,
    "projectmaterials": parse_gauge_table,
    "usaindustries": parse_usaindustries,
    "wermac-tubing": parse_wermac_tubing,
}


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
            if s["id"] == "tps-technitube":
                obs = parse_tps_pdf(f, s["id"])
            else:
                obs = HTML_PARSERS[s["id"]](f.read_text(encoding="utf-8", errors="replace"), s["id"])
            kinds = {k: sum(1 for o in obs if o["kind"] == k) for k in ("gauge", "od", "id")}
            print(f"{s['id']}: " + ", ".join(f"{n} {k}" for k, n in kinds.items() if n))
            rows += obs
    rows.sort(key=lambda r: (r["kind"], r["source"],
                             float(parse_nps(r["odIn"])) if r["odIn"] else 0.0,
                             int(r["bwg"]) if r["bwg"] else 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
