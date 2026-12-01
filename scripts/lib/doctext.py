"""Plain text of a source document, page by page (standard library + pdfplumber for PDFs).

- PDF: one string per page (pdfplumber `extract_text`), lines kept.
- HTML: one page; tags removed, block ends become newlines, entities decoded, scripts/styles dropped.
- XML (e.g. govinfo CFR sections), Markdown, MediaWiki text, plain text: one page; XML tags removed.

`collapse` turns any text into single-spaced words for whole-phrase matching; `dedouble` undoes the
doubled characters some PDFs print for bold text ('WWeeiigghhtt' -> 'Weight').
"""
from __future__ import annotations

import html
import pathlib
import re

_WS = re.compile(r"[ \t\r\f\v ]+")


def page_texts(path: str | pathlib.Path) -> list[str]:
    p = pathlib.Path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        import pdfplumber  # only needed to re-extract PDFs

        with pdfplumber.open(str(p)) as pdf:
            return [_clean_lines(pg.extract_text() or "") for pg in pdf.pages]
    raw = p.read_text(encoding="utf-8", errors="replace")
    if suffix in (".html", ".htm"):
        return [_clean_lines(html_to_text(raw))]
    if suffix == ".xml":
        return [_clean_lines(html.unescape(re.sub(r"<[^>]+>", " ", raw)))]
    return [_clean_lines(raw)]


def html_to_text(raw: str) -> str:
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</(p|div|tr|li|h\d|table|section|article|dd|dt)>", "\n", t)
    t = re.sub(r"(?i)</t[dh]>", " | ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(t)


def _clean_lines(t: str) -> str:
    lines = (_WS.sub(" ", ln).strip() for ln in t.replace("\r\n", "\n").split("\n"))
    return "\n".join(ln for ln in lines if ln)


def collapse(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def dedouble(line: str) -> str:
    """'2255xx00,,55 338855' -> '25x0,5 385': undo a token only when every character is doubled."""
    out = []
    for tok in line.split(" "):
        if len(tok) >= 2 and len(tok) % 2 == 0 and all(tok[i] == tok[i + 1] for i in range(0, len(tok), 2)):
            tok = tok[::2]
        out.append(tok)
    return " ".join(out)
