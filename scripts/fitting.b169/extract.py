#!/usr/bin/env python3
"""Extract ASME B16.9 butt-weld fitting weights from the pinned source snapshots.

Usage:  python -I scripts/fitting.b169/extract.py <sources-dir> <observations.csv>

<sources-dir> holds the files listed in scripts/fitting.b169/sources.json (download them once; see
SOURCE.md). Every file's sha256 is checked before parsing. NPS labels are checked against the OD the
source prints (where it prints one) using datasets/pipe.b36.json.

Output: one row per weight cell a source prints: fitting kind (Tonnage FittingKind: elbow90 = 90 deg
long radius, elbow45 = 45 deg long radius, tee = straight tee, cap, returnBend = 180 deg long radius),
NPS, schedule designation, the printed text and unit, the mass in kg (lb x 0.45359237 exactly) and half
the printed resolution in kg. No consensus is applied here; generate.py does that.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables, sha256_file  # noqa: E402
from inchfrac import decimals, label, normalize, parse_inch  # noqa: E402
from pipenorm import parse_schedules  # noqa: E402

LB_KG = 0.45359237
OD_TOL_MM = 1.5  # sources round OD (1.32 in for 1.315 in; 610.00 mm for 609.6 mm)
FIELDS = ["source", "file", "kind", "nps", "schedule", "massKg", "halfResKg", "text", "where"]
KIND_BY_FILE = {
    "tf-elbow-long-radius.html": "elbow90", "tf-elbow-45-long-radius.html": "elbow45",
    "tf-tee-straight.html": "tee", "tf-cap.html": "cap", "tf-return-bend-180-long-radius.html": "returnBend",
    "pd-675-elbow-90-degree-long-radius-buttweld-ansi-wcs.html": "elbow90",
    "pd-672-elbow-45-degree-long-radius-buttweld-ansi-wcs.html": "elbow45",
    "pd-709-tee-straight-buttweld-ansi-wcs-in-mm.html": "tee",
    "pd-374-cap-buttweld-ansi-wcs-in.html": "cap",
    "pd-701-return-180-degree-long-radius-buttweld-ansi-wcs-in.html": "returnBend",
    "cnk-elbow90.html": "elbow90",
}
PM_KIND_COLUMNS = {"45° LR (kg)": "elbow45", "90° LR (kg)": "elbow90", "Tee (kg)": "tee", "Cap (kg)": "cap"}


def mass_kg(text: str, unit: str) -> tuple[float, float] | None:
    """(kg, half the printed resolution in kg), or None for a blank, dash or zero cell."""
    t = text.strip().replace(",", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", t) or float(t) == 0:
        return None
    k = LB_KG if unit == "lb" else 1.0
    return float(t) * k, 0.5 * 10 ** -decimals(t) * k


def reference_od(path=ROOT / "datasets" / "pipe.b36.json") -> dict[str, float]:
    d = json.loads(pathlib.Path(path).read_text())
    c = d["columns"]
    out = {}
    for r in d["rows"]:
        out.setdefault(r[c.index("nps")], r[c.index("odMm")])
    return out


def nps_from(text: str, od_mm: float | None, ref: dict[str, float]) -> str | None:
    """NPS label for a printed size, checked against the printed OD. A run-together mixed number
    ('11/4' for 1-1/4, '21/2' for 2-1/2) is read as whole + fraction when the OD says so."""
    t = normalize(text)
    cands = []
    v = parse_inch(t)
    if v is not None and v > 0:
        cands.append(label(v))
    m = re.fullmatch(r"(\d)(\d/\d)", t)
    if m:
        cands.append(label(parse_inch(f"{m.group(1)} {m.group(2)}")))
    for c in cands:
        if c in ref and (od_mm is None or abs(ref[c] - od_mm) <= OD_TOL_MM):
            return c
    return None


def _sched(text: str) -> str | None:
    s = parse_schedules(text.replace("X.S", "XS").replace("XX.S", "XXS"))
    return s[0] if len(s) == 1 else None


def _obs(sid, file, kind, nps, sched, text, unit, where):
    m = mass_kg(text, unit)
    if m is None or nps is None or sched is None:
        return []
    return [{"source": sid, "file": file, "kind": kind, "nps": nps, "schedule": sched,
             "massKg": f"{m[0]:.6f}", "halfResKg": f"{m[1]:.6f}", "text": f"{text.strip()} {unit}",
             "where": where}]


def _heading_per_table(html: str, tag: str = "h2") -> list[str]:
    """Text of the last <tag> heading before each <table>, in table order."""
    res, last = [], ""
    for m in re.finditer(rf"<{tag}[^>]*>(.*?)</{tag}>|<table\b", html, flags=re.S):
        if m.group(0).startswith("<table"):
            res.append(last)
        else:
            last = " ".join(re.sub(r"<[^>]+>", " ", m.group(1)).split())
    return res


def parse_texasflange(html, sid, file, ref):
    kind = KIND_BY_FILE[file]
    heads = _heading_per_table(html)
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 3 or not g[0][0].startswith("Nom."):
            continue
        m = re.fullmatch(r"Schedule (\S+)", heads[ti] if ti < len(heads) else "")
        sched = _sched(m.group(1)) if m else None
        wi = next(j for j, h in enumerate(g[0]) if "Weight" in h)
        oi = next((j for j, h in enumerate(g[0]) if "Outside Diameter" in h), None)
        for ri, r in enumerate(g[1:], start=1):
            od = parse_inch(r[oi]) if oi is not None else None
            nps = nps_from(r[0], float(od) * 25.4 if od else None, ref)
            out += _obs(sid, file, kind, nps, sched, r[wi], "lb", f"table {ti} ({heads[ti]}), row {ri}")
    return out


def parse_projectmaterials(html, sid, file, ref):
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 3 or g[0][:2] != ["NPS (mm)", "NPS (in)"] or "Sch" not in g[0] \
                or not any(h.startswith("Y - OD") for h in g[0]):
            continue  # reducer tables (no OD column, two sizes) are not used
        hdr = g[0]
        si, oi = hdr.index("Sch"), next(j for j, h in enumerate(hdr) if h.startswith("Y - OD"))
        kinds = {j: PM_KIND_COLUMNS[h] for j, h in enumerate(hdr) if h in PM_KIND_COLUMNS}
        nps = None
        for ri, r in enumerate(g[1:], start=1):
            if r[1].strip():
                od = float(r[oi]) if re.fullmatch(r"[\d.]+", r[oi].strip()) else None
                nps = nps_from(r[1], od, ref)
            for j, kind in kinds.items():
                out += _obs(sid, file, kind, nps, _sched(r[si]), r[j], "kg", f"table {ti}, row {ri}, '{hdr[j]}'")
    return out


def parse_pipingdesigner(html, sid, file, ref):
    kind = KIND_BY_FILE[file]
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 4 or not g[1][0].startswith("Pipe Size"):
            continue
        cols = {j: _sched(h) for j, h in enumerate(g[2]) if j > 0 and _sched(h)}
        for ri, r in enumerate(g[3:], start=3):
            nps = nps_from(r[0], None, ref)
            for j, s in cols.items():
                out += _obs(sid, file, kind, nps, s, r[j], "lb", f"table {ti}, row {ri}, column {g[2][j]}")
    return out


def parse_cnk(html, sid, file, ref):
    heads = _heading_per_table(html)
    out = []
    for ti, g in enumerate(read_tables(html)):
        h = heads[ti] if ti < len(heads) else ""
        m = re.search(r"90° Long Radius Elbows – Schedule (\S+)", h)
        if not m or g[0][:2] != ["NPS", "Weight (LBS)"]:
            continue
        for ri, r in enumerate(g[1:], start=1):
            out += _obs(sid, file, "elbow90", nps_from(r[0], None, ref), _sched(m.group(1)), r[1], "lb",
                        f"table {ti} ({h}), row {ri}")
    return out


PARSERS = {"texasflange": parse_texasflange, "projectmaterials": parse_projectmaterials,
           "pipingdesigner": parse_pipingdesigner, "cnk": parse_cnk}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    src_dir, out_path = pathlib.Path(argv[1]), pathlib.Path(argv[2])
    manifest = json.loads((HERE / "sources.json").read_text())
    ref = reference_od()
    rows = []
    for s in manifest["sources"]:
        n = 0
        for fd in s["files"]:
            f = src_dir / fd["file"]
            digest = sha256_file(f)
            if digest != fd["sha256"]:
                print(f"{f}: sha256 {digest} does not match sources.json {fd['sha256']}", file=sys.stderr)
                return 1
            obs = PARSERS[s["id"]](f.read_text(encoding="utf-8", errors="replace"), s["id"], fd["file"], ref)
            rows += obs
            n += len(obs)
        print(f"{s['id']}: {n} observations from {len(s['files'])} file(s)")
    rows.sort(key=lambda r: (r["source"], r["kind"], parse_inch(r["nps"]), r["schedule"], r["where"]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
