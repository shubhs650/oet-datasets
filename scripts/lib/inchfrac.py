"""Inch fractions as printed in public tables (standard library only).

Parses the many ways web tables print inch sizes into exact Fractions:
'2-1/4', '2 1/4', '1.1/16' (wermac), '4¼', '1¼', '½', '1/2”', '0.63', '3.50'.
Nothing in this module carries dimensional data.
"""
from __future__ import annotations

import re
from fractions import Fraction

_VULGAR = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8",
           "⅓": "1/3", "⅔": "2/3"}


def normalize(text: str) -> str:
    """Unicode fractions to ASCII, inch marks and 'in' dropped, whitespace collapsed."""
    t = text.strip()
    for ch, rep in _VULGAR.items():
        t = t.replace(ch, f" {rep}")
    t = t.replace("⁄", "/").replace("”", "").replace("″", "").replace('"', "").replace("“", "")
    t = re.sub(r"\s*(?:in\.?|inch|inches)$", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def parse_inch(text: str) -> Fraction | None:
    """Exact value of an inch size, or None. Decimals stay exact ('0.63' -> 63/100)."""
    t = normalize(text)
    if not t:
        return None
    m = re.fullmatch(r"(\d+)\.(\d+/\d+)", t)  # wermac '1.1/16' = 1 1/16
    if m:
        t = f"{m.group(1)} {m.group(2)}"
    m = re.fullmatch(r"(\d+)[ -](\d+)/(\d+)", t)
    if m:
        den = int(m.group(3))
        return Fraction(int(m.group(1))) + Fraction(int(m.group(2)), den) if den else None
    m = re.fullmatch(r"(\d+)/(\d+)", t)
    if m:
        return Fraction(int(m.group(1)), int(m.group(2))) if int(m.group(2)) else None
    m = re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", t)
    if m:
        return Fraction(t)
    return None


def snap(value: Fraction, step: Fraction, tol: float) -> Fraction | None:
    """Nearest multiple of `step` when within `tol` of it (a 2-decimal '0.63' is 5/8), else None."""
    k = round(value / step)
    near = step * k
    return near if k > 0 and abs(float(value - near)) <= tol else None


def label(v: Fraction) -> str:
    """'1/2', '1-1/8', '2', '4-5/8' (the dataset spelling of NPS and inch sizes)."""
    whole, rem = divmod(v.numerator, v.denominator)
    if rem == 0:
        return str(whole)
    frac = f"{rem}/{v.denominator}"
    return f"{whole}-{frac}" if whole else frac


def decimals(text: str) -> int:
    """Digits after the decimal point in the leading number as printed ('0.16' -> 2, '460' -> 0)."""
    m = re.match(r"\s*\d*(?:\.(\d+))?", text.replace(",", ""))
    return len(m.group(1)) if m and m.group(1) else 0
