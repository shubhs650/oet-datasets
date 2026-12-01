"""Text helpers for the Texas Flange catalogue (no data in here, only parsing rules)."""
from __future__ import annotations

import re
from collections import Counter
from fractions import Fraction

_GLYPHS = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4"}


def catalogue_nps(text: str) -> Fraction | None:
    """'½' -> 1/2, '1¼' -> 5/4, '1 1/4' -> 5/4, '24' -> 24; anything else (e.g. OCR 'S52') -> None."""
    t = text.strip()
    for g, s in _GLYPHS.items():
        t = t.replace(g, s)
    t = re.sub(r"\s+", " ", t).strip()
    m = re.fullmatch(r"(\d+)(?: (\d+)/(\d+))?|(\d+)/(\d+)", t)
    if not m:
        return None
    if m.group(4):
        return Fraction(int(m.group(4)), int(m.group(5)))
    v = Fraction(int(m.group(1)))
    if m.group(2):
        v += Fraction(int(m.group(2)), int(m.group(3)))
    return v


_WEIGHT = re.compile(r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?")


def weight_value(text: str) -> float | None:
    """A printed weight cell -> number, or None when the cell is not a clean number
    ('27i?', '=2040', '….', '5:75' are refused rather than repaired)."""
    t = text.strip()
    if not _WEIGHT.fullmatch(t):
        return None
    return float(t.replace(",", ""))


def assign_series_nps(anchors: list[int | None], start_step: int = 2) -> list[int]:
    """B16.47 tables list NPS 26, 28, ... one per row. Given each row's printed NPS (None when the
    cell is unreadable), return the NPS of every row. The offset NPS - 2*row must be the same for
    a clear majority of readable rows and no readable row may contradict it; otherwise raise."""
    offs = Counter(a - start_step * i for i, a in enumerate(anchors) if a is not None)
    if not offs:
        raise ValueError("no readable NPS")
    off, n = offs.most_common(1)[0]
    readable = sum(offs.values())
    if n != readable or n < max(2, len(anchors) // 2):
        raise ValueError(f"row NPS do not follow one sequence: {anchors}")
    return [off + start_step * i for i in range(len(anchors))]
