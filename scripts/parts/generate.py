#!/usr/bin/env python3
"""Generate the built-in parametric parts (Tonnage DATA-MODEL §6 Part JSON) from templates.

Usage: python -I scripts/parts/generate.py <templates dir> <rules.supports.json> <out parts dir> <REVIEW.md>
       (no arguments: the repository defaults)

The templates under scripts/parts/templates/ are the authored source. Every value that Tonnage's KERNEL §4
states as a rule is not typed in a template but read here from datasets/rules.supports.json:

  {"$rule": "<KEY>"}                     → the rule row's value
  {"$ruleFirst": "<PREFIX>"}             → the value of the first OD step row "<PREFIX> 1"
  {"$ruleSteps": {"prefix", "value"}}    → a step LookupTable's rows from the "<PREFIX> 1..n" rows
  {"$sinHalf": <number or $rule>}        → sin(x/2 degrees), 6 decimals (chord of an arc per diameter)
  {"$sinHalfSteps": {"from", "to", "step", "value"}} → step rows key a → sin(a/2), 6 decimals

`$source` on an input says where its default comes from; it is stripped from the part and listed in REVIEW.md.
Deterministic; prints one line per part written.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULTS = (ROOT / "scripts/parts/templates", ROOT / "datasets/rules.supports.json", ROOT / "parts",
            ROOT / "scripts/parts/REVIEW.md")

# Step keys are lower bounds ("largest key ≤ OD"); the rules give upper bounds ("OD ≤ odMaxMm"). A class
# starts just above the previous bound, so a step key is the previous bound + STEP_EPS mm.
STEP_EPS = 0.001


def load_rules(path: pathlib.Path) -> dict:
    d = json.loads(path.read_text())
    cols = d["columns"]
    rows = {r[cols.index("key")]: dict(zip(cols, r)) for r in d["rows"]}
    return {"version": d["version"], "rows": rows}


def rule(rules: dict, key: str):
    if key not in rules["rows"]:
        raise KeyError(f"rules.supports has no row {key!r}")
    return rules["rows"][key]["value"]


def step_rows(rules: dict, prefix: str) -> list[dict]:
    rows, i = [], 1
    while f"{prefix} {i}" in rules["rows"]:
        rows.append(rules["rows"][f"{prefix} {i}"])
        i += 1
    if not rows:
        raise KeyError(f"rules.supports has no rows {prefix!r} 1..n")
    for r in rows[:-1]:
        if r["odMaxMm"] is None:
            raise ValueError(f"{r['key']}: only the last step may be open-ended")
    return rows


def sin_half(deg: float) -> float:
    return round(math.sin(math.radians(deg / 2)), 6)


def resolve(value, rules: dict, sources: list[str]):
    """Replace placeholders in a template value; records the rule keys used in `sources`."""
    if isinstance(value, dict):
        if "$rule" in value:
            sources.append(f"rules.supports {value['$rule']}")
            return rule(rules, value["$rule"])
        if "$ruleFirst" in value:
            sources.append(f"rules.supports {value['$ruleFirst']} 1")
            return step_rows(rules, value["$ruleFirst"])[0]["value"]
        if "$ruleSteps" in value:
            spec = value["$ruleSteps"]
            rows = step_rows(rules, spec["prefix"])
            sources.append(f"rules.supports {spec['prefix']} 1..{len(rows)}")
            out, key = [], 0
            for r in rows:
                out.append({"key": key, "values": {spec["value"]: r["value"]}})
                if r["odMaxMm"] is not None:
                    key = round(r["odMaxMm"] + STEP_EPS, 6)
            return out
        if "$sinHalf" in value:
            return sin_half(resolve(value["$sinHalf"], rules, sources))
        if "$sinHalfSteps" in value:
            s = value["$sinHalfSteps"]
            return [{"key": a, "values": {s["value"]: sin_half(a)}} for a in range(s["from"], s["to"] + 1, s["step"])]
        return {k: resolve(v, rules, sources) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, rules, sources) for v in value]
    return value


PART_KEYS = ["id", "name", "version", "scope", "inputs", "tables", "primitives", "category", "tags", "note"]


def build(template: dict, rules: dict) -> tuple[dict, list[tuple[str, object, str]]]:
    """One part from one template, plus (input, default, source) rows for REVIEW.md."""
    review = []
    inputs = []
    for inp in template["inputs"]:
        sources: list[str] = []
        clean = {k: resolve(v, rules, sources) for k, v in inp.items() if k != "$source"}
        inputs.append(clean)
        review.append((clean["name"], clean["default"], inp.get("$source") or "; ".join(sources)))
    part = dict(template)
    part["inputs"] = inputs
    if "tables" in part:
        part["tables"] = resolve(part["tables"], rules, [])
    part = {k: part[k] for k in PART_KEYS if k in part}
    return part, review


def main(argv: list[str]) -> int:
    tdir, rules_path, out_dir, review_path = (pathlib.Path(a) for a in argv) if argv else DEFAULTS
    rules = load_rules(rules_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Built-in parts: defaults to review",
        "",
        f"Generated by `scripts/parts/generate.py` from `scripts/parts/templates/` and `rules.supports` "
        f"{rules['version']}. Every input default and where it comes from. Defaults marked \"no public source\" "
        "are Tonnage's own estimating choices: the maintainer reviews them (needs-human issue), and users replace "
        "them by entering values or installing a pack.",
        "",
    ]
    written = 0
    for t in sorted(tdir.glob("*.json")):
        part, review = build(json.loads(t.read_text()), rules)
        name = part["id"].removeprefix("builtin.")
        if name != t.stem:
            raise ValueError(f"{t.name}: id {part['id']!r} does not match the file name")
        (out_dir / f"{name}.json").write_text(json.dumps(part, indent=2, ensure_ascii=False) + "\n")
        lines += [f"## {part['name']} (`{part['id']}` {part['version']})", "",
                  "| Input | Default | Source |", "| --- | --- | --- |"]
        lines += [f"| `{n}` | {json.dumps(v)} | {s} |" for n, v, s in review]
        lines.append("")
        print(f"{name}.json: {len(part['inputs'])} inputs, {len(part['primitives'])} primitives")
        written += 1
    review_path.write_text("\n".join(lines))
    print(f"{written} parts written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
