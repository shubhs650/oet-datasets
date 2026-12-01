#!/usr/bin/env python3
"""Build datasets/materials.json from the committed observations and naming tables.

Usage:
  python -I scripts/materials/generate.py scripts/materials/input/observations.csv \
      scripts/materials/input/naming.csv scripts/materials/input/checks.csv \
      datasets/materials.json verification/materials.json scripts/materials/REVIEW.md

Rows (one dataset, two kinds, key `id`):
  family  PRD §14 family; density = the PRD default (kg/m3), kept when a second source agrees
          (within DENSITY_TOL of a printed value, or inside a printed range); none when the PRD gives
          only a range (nickel, copper alloys), in which case each spec carries one.
  spec    PRD §14 spec designation x product form. Form: as the PRD prints it, else as naming.csv
          reads the PRD, else from the ASTM title of the specification (first product word); where
          the PRD and ASTM both give one they must agree. Density: none (= family) unless naming.csv
          says 'prd:<i>' (the i-th PRD value of the family) or 'measured' (the highest-precedence
          maker's value, kept when another source agrees).
naming.csv holds Tonnage's own choices (ids, aliases, how an ambiguous PRD cell is read); it carries
no physical value. Every number comes from observations.csv.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prd  # noqa: E402

NAME = "materials"
VERSION = "1.0.0"
VERIFIER = "script:materials-crosscheck"
DENSITY_TOL = 0.015  # family defaults are rounded catalogue values; grades of one family differ by ~1 %
COLUMNS = ["id", "kind", "name", "familyId", "form", "density", "aliases", "srcValue", "verifiedBy", "verifiedOn"]

# First product word in an ASTM title decides the form ('Forged ... Pipe Flanges' is a forging).
TITLE_FORMS = [
    (r"\bPlates?\b", "plate"), (r"\bForg(?:ings?|ed)\b", "forging"), (r"\bPipes?\b", "pipe"),
    (r"\bTub(?:es?|ing)\b", "tube"), (r"\b(?:Bolting|Bolts|Nuts)\b", "bolting"), (r"\bFittings?\b", "fitting"),
    (r"\bCastings?\b", "casting"),
]


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def title_form(title: str) -> str | None:
    subject = title.split("Specification for", 1)[-1]
    best = None
    for pat, form in TITLE_FORMS:
        m = re.search(pat, subject)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), form)
    return best[1] if best else None


def slug(name: str) -> str:
    s = re.sub(r"\bgr\.\s*", "", name.lower())
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _num(x: str):
    return None if x == "" else float(x)


def _int(v):
    """7850.0 -> 7850 (densities are whole kg/m3 in every source used)."""
    return int(v) if v is not None and float(v).is_integer() else v


def agrees(value: float, obs: dict) -> tuple[bool, str]:
    """(agrees, printed text with deviation) for one second-source observation."""
    v, lo, hi = _num(obs["value"]), _num(obs["lo"]), _num(obs["hi"])
    if v is not None:
        dev = (v - value) / value
        return abs(dev) <= DENSITY_TOL + 1e-12, f"{obs['source']} {obs['subject']} {v:g} ({dev * 100:+.1f} %)"
    inside = lo <= value <= hi
    return inside, f"{obs['source']} {obs['subject']} {lo:g}-{hi:g} ({'inside' if inside else 'outside'})"


class Builder:
    def __init__(self, obs, naming, checks, manifest):
        self.prec = {s["id"]: s["precedence"] for s in manifest["sources"]}
        self.retrieved = manifest["retrieved"]
        self.density_obs = defaultdict(list)
        for o in obs:
            if o["kind"] == "density":
                same = self.density_obs[(o["source"], o["subject"])]
                if not any((x["value"], x["lo"], x["hi"]) == (o["value"], o["lo"], o["hi"]) for x in same):
                    same.append(o)  # a grade listed twice (Outokumpu 4306 and 4307 are both 304L)
        self.titles = {o["subject"]: o for o in obs if o["kind"] == "title"}
        self.notes = [o["text"] for o in obs if o["kind"] == "note"]
        self.fam_obs = defaultdict(list)
        for o in sorted((o for o in obs if o["kind"] == "family"), key=lambda o: o["where"]):
            self.fam_obs[o["subject"]].append(o)
        self.spec_obs = defaultdict(list)
        for o in sorted((o for o in obs if o["kind"] == "spec"), key=lambda o: o["where"]):
            self.spec_obs[(o["where"], o["family"], o["subject"], o["text"])].append(o["form"])
        self.naming = {(n["kind"], n["subject"]): n for n in naming}
        self.checks = defaultdict(list)
        for c in checks:
            self.checks[c["row"]].append(c)
        self.rows, self.verification, self.review = [], [], []

    def _check(self, row_key: str, value: float, skip_source: str | None = None):
        """(confirmed, [texts]) for value against every check observation of row_key."""
        ok, texts = False, []
        for c in self.checks.get(row_key, []):
            if c["source"] == skip_source:
                continue
            found = self.density_obs.get((c["source"], c["subject"]))
            if not found:
                texts.append(f"{c['source']} {c['subject']}: not found")
                continue
            for o in found:
                a, t = agrees(value, o)
                ok = ok or a
                texts.append(t)
                self.verification.append([row_key, o["source"], o["subject"], o["text"],
                                          _int(_num(o["value"])), _int(_num(o["lo"])), _int(_num(o["hi"])), _int(value), a])
        return ok, texts

    def _measured(self, name: str):
        """Highest-precedence maker value among the row's check sources, and its confirmation."""
        cands = []
        for c in self.checks.get(name, []):
            for o in self.density_obs.get((c["source"], c["subject"]), []):
                if o["value"] != "":
                    cands.append((self.prec[o["source"]], o))
        if not cands:
            return None, False, [f"{name}: no measured density"]
        _, primary = min(cands, key=lambda x: x[0])
        value = float(primary["value"])
        ok, texts = self._check(name, value, skip_source=primary["source"])
        return value, ok, [f"{primary['source']} {primary['subject']} '{primary['text']}'"] + texts

    def families(self):
        self.fam = {}
        for label, obs in sorted(self.fam_obs.items(), key=lambda kv: kv[1][0]["where"]):
            n = self.naming.get(("family", label))
            if n is None:
                self.review.append(f"| family {label} | left out | no id in naming.csv |")
                continue
            values = [float(o["value"]) for o in obs if o["value"] != ""]
            rng = (float(obs[0]["lo"]), float(obs[0]["hi"])) if obs[0]["lo"] != "" else None
            density, ok, texts = None, True, []
            if n["density"].startswith("prd:"):
                density = values[int(n["density"][4:])]
                ok, texts = self._check(n["id"], density)
            src = f"PRD §14 '{label}' density '{obs[0]['text']}'" + (f"; {'; '.join(texts)}" if texts else "")
            self.fam[label] = {"id": n["id"], "ok": ok, "range": rng, "values": values}
            if not ok:
                self.review.append(f"| family {label} | left out with its specs: no second source agrees | {src} |")
                continue
            self.rows.append([n["id"], "family", label, None, None, _int(density), n["aliases"] or None, src,
                              VERIFIER, self.retrieved])

    def specs(self):
        seen = set()
        for (where, family, name, text), prd_forms in sorted(self.spec_obs.items()):
            fam = self.fam.get(family)
            if fam is None or not fam["ok"]:
                continue
            n = self.naming.get(("spec", name), {})
            desig = prd.designation(name)
            title = self.titles.get(desig) if desig else None
            tform = title_form(title["text"]) if title else None
            if desig and title is None:
                self.review.append(f"| {name} | left out | no ASTM title for {desig} |")
                continue
            explicit = [f for f in prd_forms if f]
            if explicit:
                forms, basis = explicit, "PRD"
            elif n.get("form"):
                forms, basis = [n["form"]], "naming.csv"
            elif tform:
                forms, basis = [tform], f"ASTM {desig}"
            elif ("expand", family) in self.naming:
                forms = [f.strip() for f in self.naming[("expand", family)]["form"].split(";")]
                basis = "naming.csv (one spec per vessel form)"
            else:
                self.review.append(f"| {name} | left out | no form in the PRD, naming.csv or an ASTM title |")
                continue
            bad = [f for f in forms if tform and f != tform]
            if bad and basis != f"ASTM {desig}":
                self.review.append(f"| {name} | left out | {basis} form {bad} vs ASTM {desig} title form {tform} |")
                continue
            density, ok, dtexts = None, True, []
            mode = n.get("density", "")
            if mode.startswith("prd:"):
                density = fam["values"][int(mode[4:])]
                ok, dtexts = self._check(name, density)
                dtexts = [f"PRD §14 value {mode[4:]} '{density:g}'"] + dtexts
            elif mode == "measured":
                density, ok, dtexts = self._measured(name)
            if density is not None and fam["range"] and not (fam["range"][0] <= density <= fam["range"][1]):
                self.review.append(f"| {name} | kept {density:g} kg/m3 | outside the PRD family range "
                                   f"{fam['range'][0]:g}-{fam['range'][1]:g}: {'; '.join(dtexts)} |")
            for form in forms:
                nf = self.naming.get(("spec", f"{name}|{form}"), {})
                sid = nf.get("id") or n.get("id") or (slug(name) + (f"-{form}" if len(forms) > 1 else ""))
                if sid in seen:
                    raise SystemExit(f"duplicate spec id {sid}")
                seen.add(sid)
                src = f"PRD §14 '{text}' ({family}); form {form} from {basis}"
                if title:
                    src += f"; ASTM {desig}: '{title['text']}'"
                if dtexts:
                    src += "; density " + "; ".join(dtexts)
                if not ok:
                    self.review.append(f"| {name} ({form}) | left out | density not confirmed: {src} |")
                    continue
                self.rows.append([sid, "spec", name, fam["id"], form, _int(density),
                                  (nf.get("aliases") or n.get("aliases")) or None, src, VERIFIER, self.retrieved])
                if title:
                    self.verification.append([sid, "astm", desig, title["text"], None, None, None, form,
                                              tform == form])


def _dump(payload: dict) -> str:
    head = {k: v for k, v in payload.items() if k != "rows"}
    text = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in payload["rows"])
    return text + ',\n  "rows": [\n' + rows + "\n  ]\n}\n"


def build(obs, naming, checks, manifest):
    b = Builder(obs, naming, checks, manifest)
    b.families()
    b.specs()
    return b


def main(argv: list[str]) -> int:
    if len(argv) != 7:
        print(__doc__)
        return 2
    obs_p, naming_p, checks_p, out_p, ver_p, review_p = map(pathlib.Path, argv[1:])
    manifest = json.loads((HERE / "sources.json").read_text())
    b = build(load(obs_p), load(naming_p), load(checks_p), manifest)
    dataset = {
        "name": NAME,
        "version": VERSION,
        "kind": "transcribed",
        "source": ("Material families, specs, product forms and densities: Tonnage docs/PRD.md §14 (families, "
                   "spec designations, default densities), ASTM specification titles (product form) and maker "
                   "datasheets / public density tables (cross-check, alloy densities); extracted by "
                   "scripts/materials"),
        "sourceUrl": "https://github.com/shubhs650/oet-datasets/blob/main/scripts/materials/SOURCE.md",
        "sourceRevision": f"PRD at oet-tonnage 0edcd63; sources retrieved {manifest['retrieved']}",
        "license": "Factual data; per-source attribution in scripts/materials/SOURCE.md",
        "unitsIn": "kg/m3, g/cm3, lb/in3",
        "units": {"density": "kg/m3"},
        "note": ("Two row kinds keyed by id. kind 'family': name, density (kg/m3; null = the family has no "
                 "single value and every spec carries one), aliases. kind 'spec': name, familyId, form "
                 "(plate|forging|pipe|tube|fitting|bolting|section|casting), density (null = the family "
                 "density), aliases. aliases: '; '-separated datasheet names, null when none. Maps onto "
                 "Tonnage MaterialFamily / MaterialSpec (scope builtin)."),
        "columns": COLUMNS,
        "rows": b.rows,
    }
    verification = {
        "name": f"{NAME}.verification",
        "dataset": NAME,
        "version": VERSION,
        "note": ("Second-source checks. source 'astm': the ASTM title of the spec and the form it implies "
                 "(expected = the row's form). Other sources: a printed density (value, or lo-hi range, kg/m3) "
                 f"against the row's density (expected); agrees = within {DENSITY_TOL * 100:g} % or inside "
                 "the range. A row is kept when at least one check agrees."),
        "retrieved": manifest["retrieved"],
        "columns": ["row", "source", "subject", "printed", "value", "lo", "hi", "expected", "agrees"],
        "rows": b.verification,
    }
    out_p.write_text(_dump(dataset), encoding="utf-8")
    ver_p.write_text(_dump(verification), encoding="utf-8")
    fams = sum(1 for r in b.rows if r[1] == "family")
    disagree = [v for v in b.verification if not v[-1]]
    md = ["# materials extraction review", "",
          "Generated by `scripts/materials/generate.py`.", "",
          f"Kept: {len(b.rows)} rows ({fams} families, {len(b.rows) - fams} specs). "
          f"Second-source checks: {len(b.verification)}, of which {len(disagree)} disagree "
          f"(a row needs one agreeing check).", "",
          "## PRD text not turned into specs", "", *[f"- {n}" for n in b.notes], "",
          "## Left out, or kept with a note", "", "| item | outcome | detail |", "| --- | --- | --- |",
          *b.review, "",
          "## Checks that disagree (the row was kept on another source)", "",
          "| row | source | printed | expected |", "| --- | --- | --- | --- |",
          *[f"| {v[0]} | {v[1]} {v[2]} | {v[3]} | {v[7]} |" for v in disagree], ""]
    review_p.write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {len(b.rows)} rows ({fams} families) to {out_p}; {len(b.verification)} checks to {ver_p}; "
          f"{len(b.review)} review lines in {review_p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
