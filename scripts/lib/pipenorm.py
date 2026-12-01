"""Normalisation helpers shared by the pipe/tube extraction scripts.

Nothing in this module carries dimensional data; it only parses text found in
source documents (NPS labels, schedule designations, numbers).
"""
from __future__ import annotations

import re
from fractions import Fraction

_FRAC_SLASH = "⁄"  # Unicode fraction slash used by Wikipedia (1⁄8)


def parse_nps(text: str) -> Fraction | None:
    """'1/8', '1⁄8', '1 1/4', '1-1/4', '1+1⁄4', '1.1/4', '4', '1/8 (6)' -> Fraction; else None."""
    t = text.strip().replace(_FRAC_SLASH, "/").replace("″", "").replace('"', "")
    t = re.sub(r"\s*\(\d+\)$", "", t)              # '1/8 (6)' -> '1/8' (DN in brackets)
    t = re.sub(r"^(\d+)\.(\d+/\d+)$", r"\1 \2", t)  # '1.1/4' -> '1 1/4'
    t = t.replace("+", " ").replace("-", " ")
    t = re.sub(r"\s+", " ", t).strip()
    m = re.fullmatch(r"(\d+)(?: (\d+)/(\d+))?|(\d+)/(\d+)", t)
    if not m:
        return None
    if m.group(4):
        return Fraction(int(m.group(4)), int(m.group(5)))
    whole = Fraction(int(m.group(1)))
    if m.group(2):
        whole += Fraction(int(m.group(2)), int(m.group(3)))
    return whole


def nps_label(v: Fraction) -> str:
    """Canonical label used in datasets: '1/8', '1-1/4', '2', '24'."""
    whole, rem = divmod(v.numerator, v.denominator)
    if rem == 0:
        return str(whole)
    frac = f"{rem}/{v.denominator}"
    return f"{whole}-{frac}" if whole else frac


# Schedule designation tokens as they appear in published tables.
_ALIASES = {
    "STD": "STD", "STD.": "STD", "STD.WT.": "STD", "STD WT": "STD", "STD. WT.": "STD",
    "STANDARD": "STD",
    "XS": "XS", "E.H.": "XS", "EH": "XS", "X-STG.": "XS", "XH": "XS",
    "XXS": "XXS", "XX": "XXS", "XXH": "XXS", "DBL. E.H.": "XXS", "DBL.E.H.": "XXS",
}


def parse_schedules(text: str) -> list[str]:
    """Split a schedule header/designation cell into canonical designations.

    'Sch. 40s/40 /STD' -> ['40S', '40', 'STD'];  '80s & E.H.' -> ['80S', 'XS'];
    'Dbl. E.H. (XXH)' -> ['XXS'];  'Std./40/40S' -> ['STD', '40', '40S'].
    Returns [] when the text is not a schedule designation.
    """
    t = text.strip()
    t = re.sub(r"^(Sch\.?|Schedule)\s*", "", t, flags=re.I)
    t = re.sub(r"\(XXH\)", "", t, flags=re.I).strip()
    out: list[str] = []
    for part in re.split(r"\s*(?:/|&|,)\s*", t):
        p = re.sub(r"^(Sch\.?)\s*", "", part.strip(), flags=re.I).strip()
        if not p:
            continue
        up = p.upper()
        if up in _ALIASES:
            out.append(_ALIASES[up])
        elif re.fullmatch(r"\d{1,3}S?", up):
            out.append(up)
        else:
            return []
    # de-duplicate, keep order
    seen: list[str] = []
    for s in out:
        if s not in seen:
            seen.append(s)
    return seen


def parse_number(text: str) -> float | None:
    """'0.065 (1.65)' -> 0.065; '.035' -> 0.035; '1,016.00' -> 1016.0; '—', '?', '' -> None."""
    t = text.strip().replace(",", "")
    m = re.match(r"^(\d*\.\d+|\d+)", t)
    return float(m.group(1)) if m else None


def first_number_text(text: str) -> str:
    """The leading number exactly as printed ('0.065 (1.65)' -> '0.065')."""
    m = re.match(r"^\s*(\d*\.\d+|\d+)", text.replace(",", ""))
    return m.group(1) if m else ""


def standard_for(schedule: str) -> str:
    """Stainless 'S' schedules belong to ASME B36.19M; all others to B36.10M."""
    return "B36.19M" if re.fullmatch(r"\d+S", schedule) else "B36.10M"
