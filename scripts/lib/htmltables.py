"""Minimal HTML table reader (standard library only).

Parses every <table> in an HTML document into a rectangular grid of cell texts,
expanding rowspan/colspan so each logical cell appears in every grid position it
covers. Footnote markers (<sup>) are dropped. Nested tables are parsed separately.
"""
from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

_WS = re.compile(r"\s+")


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[tuple[str, int, int]]]] = []
        self._stack: list[list[list[tuple[str, int, int]]]] = []
        self._row: list[tuple[str, int, int]] | None = None
        self._cell: list | None = None
        self._skip = 0  # depth inside <sup>, <style>, <script>

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("sup", "style", "script"):
            self._skip += 1
        elif tag == "table":
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = ["", _int(a.get("colspan")), _int(a.get("rowspan"))]
        elif tag == "br" and self._cell is not None:
            self._cell[0] += " "

    def handle_endtag(self, tag):
        if tag in ("sup", "style", "script"):
            self._skip = max(0, self._skip - 1)
        elif tag == "table" and self._stack:
            self.tables.append(self._stack.pop())
        elif tag == "tr" and self._row is not None and self._stack:
            self._stack[-1].append(self._row)
            self._row = None
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = _WS.sub(" ", self._cell[0]).strip()
            self._row.append((text, self._cell[1], self._cell[2]))
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None and not self._skip:
            self._cell[0] += data


def _int(v) -> int:
    try:
        return max(1, int(str(v).strip().rstrip(";")))
    except (TypeError, ValueError):
        return 1


def _grid(rows: list[list[tuple[str, int, int]]]) -> list[list[str]]:
    grid: dict[tuple[int, int], str] = {}
    for r, row in enumerate(rows):
        c = 0
        for text, cs, rs in row:
            while (r, c) in grid:
                c += 1
            for dr in range(rs):
                for dc in range(cs):
                    grid.setdefault((r + dr, c + dc), text)
            c += cs
    if not grid:
        return []
    nrows = max(r for r, _ in grid) + 1
    ncols = max(c for _, c in grid) + 1
    return [[grid.get((r, c), "") for c in range(ncols)] for r in range(nrows)]


def read_tables(html: str) -> list[list[list[str]]]:
    """Return every table in document order of closing tag, as a grid of strings."""
    p = _TableParser()
    p.feed(html)
    p.close()
    return [_grid(t) for t in p.tables]


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()
