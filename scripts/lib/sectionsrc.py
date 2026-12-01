"""Source-file readers shared by scripts/section.*/extract.py.

pdfplumber is imported only when a PDF is read, so tests and generate.py need the standard library only.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re

from htmltables import read_tables, sha256_file
from sections import OBS_FIELDS, parse_number

NUM_TOKEN = re.compile(r"^\d{1,3}(?:[.,]\d+)?$|^\d+(?:[.,]\d+)?$")


def checked_files(sources_json, sources_dir) -> dict[str, list[pathlib.Path]]:
    """{source id: [paths]} after checking every file's sha256 against sources.json."""
    meta = json.loads(pathlib.Path(sources_json).read_text(encoding="utf-8"))
    out: dict[str, list[pathlib.Path]] = {}
    for s in meta["sources"]:
        for f in s["files"]:
            p = pathlib.Path(sources_dir) / f["file"]
            if not p.is_file():
                raise SystemExit(f"missing source file {p} (download {f['url']})")
            got = sha256_file(p)
            if got != f["sha256"]:
                raise SystemExit(f"{p}: sha256 {got} differs from sources.json {f['sha256']}")
            out.setdefault(s["id"], []).append(p)
    return out


def pdf_lines(path, pages=None):
    """Yield (page index, line text) from a PDF's text layer (pdfplumber)."""
    import pdfplumber  # noqa: PLC0415 (lazy: only extraction needs it)

    with pdfplumber.open(str(path)) as pdf:
        idx = range(len(pdf.pages)) if pages is None else pages
        for i in idx:
            text = pdf.pages[i].extract_text() or ""
            for line in text.splitlines():
                yield i, re.sub(r"\s+", " ", line).strip()


def html_tables(path):
    return read_tables(pathlib.Path(path).read_text(encoding="utf-8", errors="replace"))


def find_col(header_rows: list[list[str]], *needles: str) -> int | None:
    """Index of the first column whose (stacked) header text contains every needle (case-insensitive)."""
    if not header_rows:
        return None
    for c in range(len(header_rows[0])):
        text = " ".join(r[c] for r in header_rows if c < len(r)).lower()
        if all(n.lower() in text for n in needles):
            return c
    return None


def area_consistent(mass_text: str, tokens: list[str], density_kg_per_m_per_cm2=0.785, tol=0.02):
    """First token (cm2) with |mass - 0.785 A| <= tol * mass, else None."""
    m = parse_number(mass_text)
    if m is None or m.value <= 0:
        return None
    for t in tokens:
        a = parse_number(t)
        if a is not None and a.value > 0 and abs(float(m.value) - density_kg_per_m_per_cm2 * float(a.value)) <= tol * float(m.value):
            return t
    return None


def pick_mass(tokens: list[str], area_window: int = 12):
    """From the numeric tokens after a designation, the mass (first or second token: a minimum-order
    footnote such as '40' may precede it) that 0.785 x a later area token confirms. (mass, area) or None.
    Ambiguous (both candidates confirmed) -> None."""
    hits = []
    for i in (0, 1):
        if i < len(tokens) and NUM_TOKEN.match(tokens[i]):
            area = area_consistent(tokens[i], tokens[i + 1:i + 1 + area_window])
            if area is not None:
                hits.append((tokens[i], area))
    return hits[0] if len(hits) == 1 else None


def write_obs(path, obs: list[dict]) -> None:
    obs = sorted(obs, key=lambda o: (o["source"], o["series"], o["designation"], o["where"]))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OBS_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(obs)
