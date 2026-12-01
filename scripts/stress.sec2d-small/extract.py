#!/usr/bin/env python3
"""Extract ASME Section VIII Division 1 maximum allowable stresses from pinned vendor tables.

Usage:  python -I scripts/stress.sec2d-small/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/stress.sec2d-small/sources.json (sha256-checked).
Output: one row per (spec, temperature) exactly as the source prints it:
  outokumpu     Table 9, 'ASME VIII-1 (II D)' columns RT / 100 / 200 / 400 °C, MPa, by UNS number
                (SA-240 hot-rolled plate); '–' cells are skipped.
  metalspiping  the first 'Temp. | ... | *MAS (or *M.A.S) | ...' table of each page: °F (not exceeding) and
                ksi; the page's first table is the Section VIII-1 one (the titanium page's second table is
                Section VIII-2 and is not read).
generate.py converts units. Nothing is typed by hand.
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
from htmltables import sha256_file  # noqa: E402

FIELDS = ["source", "spec", "form", "uns", "temp", "tempUnit", "stress", "stressUnit", "where"]


def _text(raw: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "|", t))
    return re.sub(r"\s*\|[\s|]*", " | ", t)


def parse_outokumpu_text(pages: list[str], uns_wanted: list[str], spec: str, form: str):
    """Rows of Table 9 ('... S30403 115 115 110 91'): the last four cells after the UNS are RT/100/200/400 °C."""
    out, seen = [], set()
    temps = ["RT", "100", "200", "400"]
    types = {}  # Outokumpu grade number -> ASTM type, from the grade table ('4307 1.4307 304L S30403 ...')
    for text in pages:
        for line in text.splitlines():
            g = re.match(r"^(\d{4}) 1\.\d{4} (\S+) S\d{5}", line)
            if g and g.group(2) not in ("\u2013", "-"):
                types.setdefault(g.group(1), g.group(2))
    for pi, text in enumerate(pages):
        if "ASME VIII" not in text or "Max. design stress" not in text:
            continue
        for line in text.splitlines():
            m = re.search(r"\b(S\d{5})\d? ((?:\S+ ?){4})$", line.strip())
            if not m or m.group(1) not in uns_wanted or m.group(1) in seen:
                continue
            cells = m.group(2).split()
            if len(cells) != 4:
                continue
            seen.add(m.group(1))
            grade = line.split()[0]
            for t, c in zip(temps, cells):
                if re.fullmatch(r"\d+", c):
                    name = f"{spec} {types.get(grade, m.group(1))}"
                    out.append({"source": "outokumpu", "spec": name, "form": form, "uns": m.group(1), "temp": t,
                                "tempUnit": "C", "stress": c, "stressUnit": "MPa",
                                "where": f"page {pi + 1}, Outokumpu {grade}"})
    missing = [u for u in uns_wanted if u not in seen]
    if missing:
        raise SystemExit(f"outokumpu: no Table 9 row for {missing}")
    return out


def parse_metalspiping(raw: str, spec: str, form: str):
    t = _text(raw)
    uns = re.search(r"UNS (?:number of [^:]*: |designation is )(\w+)", t)
    rows, k = [], 0
    # the VIII-1 table is the first run of 'Temp. | ...' / '*MAS | ...' pairs; stop at the first note after it
    first = re.search(r"\*Temp\. \| -20~100.*?\*Temp\.: metal temperature", t, re.S)
    if not first:
        raise SystemExit(f"metalspiping {spec}: table not found")
    for temps, vals in re.findall(r"\*Temp\. \| ((?:[-~\d]+ \| )+)\*M\.?A\.?S\.? \| ((?:[\d.]+ \| )+)", first.group(0)):
        for tt, v in zip(temps.split(" | ")[:-1], vals.split(" | ")[:-1]):
            rows.append({"source": "metalspiping", "spec": spec, "form": form, "uns": uns.group(1) if uns else "",
                         "temp": tt, "tempUnit": "F", "stress": v, "stressUnit": "ksi", "where": f"table 1 cell {k}"})
            k += 1
    if not rows:
        raise SystemExit(f"metalspiping {spec}: no cells")
    return rows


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
            if s["parser"] == "outokumpu":
                import pdfplumber  # PDF library only for this source
                with pdfplumber.open(str(f)) as pdf:
                    pages = [(p.extract_text() or "") for p in pdf.pages]
                obs = parse_outokumpu_text(pages, fd["uns"], fd["spec"], fd["form"])
            else:
                obs = parse_metalspiping(f.read_text(encoding="utf-8", errors="replace"), fd["spec"], fd["form"])
            print(f"{s['id']} {fd['file']}: {len(obs)} values")
            rows += obs
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
