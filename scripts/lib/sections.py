"""Shared rules for the structural section datasets (section.eu, section.us, section.is).

- Designation labels: one spelling per section so that every source meets on the same key
  (Tonnage's datasets/ module upper-cases and collapses whitespace; these labels are already in
  that form).
- Printed numbers: '79,5', '1 077', '13.3' -> exact Decimal plus half of the last printed digit.
- Masses: kg/m or lb/ft, compared as intervals (printed value +- half its last digit), so a value
  printed to 3 significant figures agrees with the same value printed more precisely.
- Consensus: a designation is kept when at least two sources agree and agreeing sources
  outnumber dissenting ones; the text of the highest-precedence agreeing source is kept.

Standard library only. Nothing here holds a dataset value.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# Exact unit definitions: 1 lb = 0.45359237 kg, 1 ft = 0.3048 m.
KG_PER_M_PER_LB_PER_FT = Decimal("0.45359237") / Decimal("0.3048")

OBS_FIELDS = ["source", "designation", "series", "massText", "unit", "kgPerM", "halfKg", "areaText", "where"]

_NUM = re.compile(r"^\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?$|^\d+(?:[.,]\d+)?$")


@dataclass(frozen=True)
class Number:
    value: Decimal
    half: Decimal  # half of one unit in the last printed digit


@dataclass(frozen=True)
class Mass:
    kg: Decimal    # kg/m
    half: Decimal  # kg/m


def parse_number(text: str) -> Number | None:
    """A number as printed in a table: decimal comma or point, thin-space thousands. None if not one."""
    t = (text or "").strip()
    if not _NUM.match(t):
        return None
    t = re.sub(r"[   ]", "", t).replace(",", ".")
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    decimals = len(t.split(".")[1]) if "." in t else 0
    return Number(v, Decimal(5) / Decimal(10) ** (decimals + 1))


def mass(text: str, unit: str) -> Mass | None:
    n = parse_number(text)
    if n is None:
        return None
    if unit == "kg/m":
        return Mass(n.value, n.half)
    if unit == "lb/ft":
        return Mass(n.value * KG_PER_M_PER_LB_PER_FT, n.half * KG_PER_M_PER_LB_PER_FT)
    raise ValueError(f"unknown unit {unit!r}")


def agree(a: Mass, b: Mass) -> bool:
    """True when the printed intervals overlap (strictly: values that only touch disagree)."""
    return abs(a.kg - b.kg) < a.half + b.half


def obs_mass(o: dict) -> Mass:
    return Mass(Decimal(o["kgPerM"]), Decimal(o["halfKg"]))


def observation(source: str, designation: str, series: str, mass_text: str, unit: str, where: str,
                area_text: str = "") -> dict | None:
    m = mass(mass_text, unit)
    if m is None or m.kg <= 0:
        return None
    return {"source": source, "designation": designation, "series": series, "massText": mass_text.strip(),
            "unit": unit, "kgPerM": f"{m.kg:.6f}", "halfKg": f"{m.half:.6f}", "areaText": area_text, "where": where}


def kg_per_m_value(o: dict) -> float:
    """Dataset value: kg/m text as printed; lb/ft converted exactly and rounded to 0.001 kg/m."""
    m = mass(o["massText"], o["unit"])
    if o["unit"] == "kg/m":
        return float(m.kg)
    return float(m.kg.quantize(Decimal("0.001")))


# ---------------------------------------------------------------- designations

_X = r"\s*[xX×*]\s*"
_DIM = r"\d+(?:[.,]\d+)?"
_FOOT = r"[\s)#▵*†]*$"


def _dim(t: str) -> str:
    return t.replace(",", ".")


def eu_designation(text: str, series_hint: str | None = None) -> tuple[str, str] | None:
    """European label and series: IPE 200, IPE A 400, IPE 750X137, HEA 300, HEAA 300, HEB, HEM,
    HE 1000X584, UPN 200, L 50X50X5 (equal) / L 200X100X10 (unequal)."""
    t = re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip()
    t = re.sub(_FOOT, "", t).strip()
    if series_hint == "HE":
        m = re.fullmatch(r"(\d+)\s*(AA|A|B|M)", t)
        if m:
            return f"HE{m.group(2)} {m.group(1)}", f"HE{m.group(2)}"
    m = re.fullmatch(r"IPE\s*-?\s*(AA|A|O|V)?\s*(\d+)", t)
    if m:
        series = "IPE" + (f" {m.group(1)}" if m.group(1) else "")
        return f"{series} {m.group(2)}", series
    m = re.fullmatch(r"IPE\s*(\d+)" + _X + r"(\d+)", t)
    if m:
        return f"IPE {m.group(1)}X{m.group(2)}", "IPE"
    m = re.fullmatch(r"HE\s*-?\s*(\d+)\s*(AA|A|B|M)", t) or re.fullmatch(r"HE\s*-?\s*(AA|A|B|M)\s*(\d+)", t)
    if m:
        size, kind = (m.group(1), m.group(2)) if m.group(1).isdigit() else (m.group(2), m.group(1))
        return f"HE{kind} {size}", f"HE{kind}"
    m = re.fullmatch(r"HE\s*(\d+)" + _X + r"(\d+)", t)
    if m:
        return f"HE {m.group(1)}X{m.group(2)}", "HE"
    m = re.fullmatch(r"UPN\s*(\d+)", t)
    if m:
        return f"UPN {m.group(1)}", "UPN"
    m = re.fullmatch(r"(?:L\s*)?(" + _DIM + ")" + _X + "(" + _DIM + ")" + _X + "(" + _DIM + ")", t)
    if m:
        a, b, th = (_dim(g) for g in m.groups())
        return f"L {a}X{b}X{th}", "L equal" if a == b else "L unequal"
    return None


_FRAC = r"\d+(?:[- ]\d+/\d+)?|\d+/\d+|\d+(?:\.\d+)?"


def _frac(t: str) -> str:
    return re.sub(r"\s+", "-", t.strip())


def us_designation(text: str) -> tuple[str, str] | None:
    """AISC label and series: W8X31, S24X121, C3X4.1, MC18X51.9, HP14X73, M12.5X12.4,
    L4X4X1/2 (equal), L3-1/2X3X1/4 (unequal)."""
    t = re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip()
    t = re.sub(_FOOT, "", t).strip()
    m = re.fullmatch(r"(W|S|C|MC|HP|M)\s*(\d+(?:\.\d+)?)" + _X + r"(\d+(?:\.\d+)?)", t)
    if m:
        return f"{m.group(1)}{m.group(2)}X{m.group(3)}", m.group(1)
    m = re.fullmatch(r"L\s*(" + _FRAC + ")" + _X + "(" + _FRAC + ")" + _X + "(" + _FRAC + ")", t)
    if m:
        a, b, th = (_frac(g) for g in m.groups())
        return f"L{a}X{b}X{th}", "L equal" if a == b else "L unequal"
    return None


_IS_SERIES = ("MCP", "MB", "MC", "JB", "LB", "WB", "SC", "HB", "JC", "LC")


def is_designation(text: str) -> tuple[str, str] | None:
    """Indian Standard label and series: ISMB 200, ISMC 75, ISMCP 200, ISJB/ISLB/ISWB/ISSC/ISHB,
    ISJC/ISLC, ISA 50X50X6 (equal) / ISA 200X100X10 (unequal). IS 808 rolls some sizes heavier from the
    same rolls (marked *, 'mass should be mentioned while ordering'): labelled by mass, ISHB 150 @ 30.6."""
    t = re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip().upper()
    m = re.fullmatch(r"(?:IS)?(" + "|".join(_IS_SERIES) + r")\s*(\d+)(?:\s*@\s*(\d+(?:\.\d+)?))?", t)
    if m:
        heavier = f" @ {m.group(3)}" if m.group(3) else ""  # heavier rolling of the same size, by mass
        return f"IS{m.group(1)} {m.group(2)}{heavier}", f"IS{m.group(1)}"
    m = re.fullmatch(r"(?:ISA|L)\s*(" + _DIM + ")" + _X + "(" + _DIM + ")" + _X + "(" + _DIM + ")", t)
    if m:
        a, b, th = (_dim(g) for g in m.groups())
        return f"ISA {a}X{b}X{th}", "ISA equal" if a == b else "ISA unequal"
    return None


# ---------------------------------------------------------------- consensus

def consensus(obs: list[dict], precedence: dict[str, int]):
    """Return (accepted, review). Pure function over observation dicts (OBS_FIELDS).

    accepted: dicts with designation, series, source (kept text's source), massText, unit, agree
              (sorted by precedence), dissent {source: text}, selfConflict {source: [texts]}, obs (kept).
    review:   dicts with designation, series, reason, values {source: text}.
    """
    groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for o in obs:
        groups[o["designation"]][o["source"]].append(o)
    acc, rev = [], []
    for des in sorted(groups):
        per = groups[des]
        series = next(iter(per.values()))[0]["series"]
        self_conflict, one = {}, {}
        for src, os_ in per.items():
            texts = sorted({o["massText"] for o in os_})
            masses = [obs_mass(o) for o in os_]
            if any(not agree(masses[0], m) for m in masses[1:]):
                self_conflict[src] = texts
                continue
            one[src] = os_[0]
        srcs = sorted(one, key=lambda s: (precedence.get(s, 99), s))
        values = {s: " / ".join(dict.fromkeys(o["massText"] for o in per[s]))
                  for s in sorted(per, key=lambda s: (precedence.get(s, 99), s))}
        if len(srcs) < 2:
            rev.append({"designation": des, "series": series, "values": values,
                        "reason": "single source" if len(per) == 1 else "source contradicts itself"})
            continue
        best = None
        for cand in srcs:
            sup = [s for s in srcs if agree(obs_mass(one[cand]), obs_mass(one[s]))]
            if best is None or len(sup) > len(best[1]):
                best = (cand, sup)
        cand, sup = best
        dissent = {s: one[s]["massText"] for s in srcs if s not in sup}
        if len(sup) < 2 or len(sup) <= len(dissent):
            rev.append({"designation": des, "series": series, "values": values, "reason": "sources disagree"})
            continue
        kept = one[sup[0]]
        acc.append({"designation": des, "series": series, "source": kept["source"], "massText": kept["massText"],
                    "unit": kept["unit"], "agree": sup, "dissent": dissent, "selfConflict": self_conflict,
                    "obs": kept, "agreeObs": [one[s] for s in sup]})
    return acc, rev
