"""Parse the material-library table of Tonnage docs/PRD.md §14 (family | example specs (form) | density).

Pure functions, standard library only; used by extract.py and the tests. Nothing is typed by hand: the
families, spec designations, explicit forms and densities all come from the PRD text.
"""
from __future__ import annotations

import re

FORM_WORDS = {"plate": "plate", "forging": "forging", "pipe": "pipe", "tube": "tube", "tubes": "tube",
              "bolting": "bolting", "fitting": "fitting", "section": "section", "casting": "casting"}
_PREFIX = re.compile(r"^(?P<pre>S[AB]-\d+|IS \d+|[A-Z][a-z]+)\s+(?P<grades>\S.*)$")
_GRADE_ONLY = re.compile(r"^[A-Z]*\d+[A-Z]*$")  # 'S32750' continuing 'SA-240 S31803/...'
_DASH = "–"


def section_table(md: str, heading: str = "## 14. Material library") -> list[list[str]]:
    """Body rows (cells stripped) of the first markdown table after `heading`."""
    start = md.index(heading)
    rows = []
    for line in md[start:].splitlines()[1:]:
        if line.startswith("## "):
            break
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if rows or cells[0] != "Family":
                if not set("".join(cells)) <= set("-: "):
                    rows.append(cells)
        elif rows:
            break
    return rows


def parse_density(text: str) -> dict:
    """'7850' -> value; '8100–8900 per spec' / '8500–8900' -> range; '7850 / 7200' -> values."""
    t = text.replace(_DASH, "-")
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)(?:\s+per spec)?\s*", t)
    if m:
        return {"lo": int(m.group(1)), "hi": int(m.group(2)), "perSpec": "per spec" in t}
    nums = re.findall(r"\d+", t)
    if re.fullmatch(r"\s*\d+(\s*/\s*\d+)*\s*", t) and nums:
        return {"values": [int(n) for n in nums]}
    raise ValueError(f"unrecognised density cell {text!r}")


def _split_grades(grades: str) -> list[str]:
    """'Gr.11/22' -> ['Gr.11', 'Gr.22']; 'F11/F22' -> ['F11', 'F22']; '304/304L' stays dual."""
    parts = grades.split("/")
    if len(parts) == 1:
        return parts
    if len(parts) == 2 and parts[1] == parts[0] + "L":
        return [grades]
    lead = re.match(r"^\D*", parts[0]).group(0)
    out = [parts[0]]
    for p in parts[1:]:
        out.append(p if re.match(r"^\D", p) else lead + p)
    return out


def parse_specs(cell: str) -> tuple[list[dict], list[str]]:
    """Spec entries {name, forms, text} of one 'Example specs (form)' cell, and unparsed notes."""
    specs, notes = [], []
    for group in cell.split(";"):
        prev_pre = None
        for item in group.split(","):
            item = item.strip()
            if not item:
                continue
            m = re.search(r"\s+and matching\s+(.*)$", item)
            if m:
                notes.append(f"{item!r}: 'and matching {m.group(1)}' names no spec; left out")
                item = item[: m.start()].strip()
            forms = []
            m = re.search(r"\s*\(([^)]*)\)\s*$", item)
            if m:
                words = [w.strip() for w in m.group(1).split("/")]
                if all(w in FORM_WORDS for w in words):
                    forms = [FORM_WORDS[w] for w in words]
                else:
                    notes.append(f"{item!r}: parenthesis '({m.group(1)})' is not a form list; ignored")
                item = item[: m.start()].strip()
            else:
                last = item.rsplit(" ", 1)
                if len(last) == 2 and last[1] in FORM_WORDS:
                    forms = [FORM_WORDS[last[1]]]
                    item = last[0]
            for part in [p.strip() for p in re.split(r"\s+/\s+", item)]:
                pm = _PREFIX.match(part)
                if pm and re.match(r"^(S[AB]-|IS )", pm.group("pre")) or (pm and re.search(r"\d", pm.group("grades"))):
                    pre = pm.group("pre")
                    grades = _split_grades(pm.group("grades"))
                    prev_pre = pre
                elif _GRADE_ONLY.match(part) and prev_pre:
                    pre, grades = prev_pre, _split_grades(part)
                else:
                    pre, grades = None, [part]
                for g in grades:
                    name = f"{pre} {g}" if pre else g
                    specs.append({"name": name[0].upper() + name[1:], "forms": forms, "text": part})
    return specs, notes


def designation(name: str) -> str | None:
    """ASTM designation behind an ASME spec name: 'SA-516 Gr.70' -> 'A516'; 'SB-265 Gr.2' -> 'B265'."""
    m = re.match(r"^S([AB])-(\d+)\b", name)
    return f"{m.group(1)}{int(m.group(2))}" if m else None


def parse_prd(md: str) -> tuple[list[dict], list[dict], list[str]]:
    """Families [{label, density}], specs [{family, name, forms, text}], notes."""
    fams, specs, notes = [], [], []
    for cells in section_table(md):
        label, cell, dens = cells[0], cells[1], cells[2]
        fams.append({"label": label, "density": parse_density(dens), "text": dens})
        s, n = parse_specs(cell)
        specs += [{**x, "family": label} for x in s]
        notes += [f"{label}: {x}" for x in n]
    return fams, specs, notes
