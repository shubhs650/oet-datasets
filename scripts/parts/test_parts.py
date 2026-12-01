"""Tests for the built-in parts generator and the committed parts/*.json.

Run all dataset tests:  python -I scripts/run_tests.py
(or this file:          python -I scripts/parts/test_parts.py)

Weights are tested where they are computed, in Tonnage (packages/core/test/parts/builtin.test.ts, hand-derived).
Here: the committed parts are exactly what the generator makes, rule values come from rules.supports, and every
part obeys the kernel's save-time rules (Tonnage KERNEL §15.1) so it loads without diagnostics.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import generate  # noqa: E402

PARTS = sorted((ROOT / "parts").glob("*.json"))
TEMPLATES = sorted((HERE / "templates").glob("*.json"))
RULES = generate.load_rules(ROOT / "datasets/rules.supports.json")

# Tonnage expression language (KERNEL §10): functions, if, PI.
FUNCTIONS = {"sqrt", "abs", "floor", "ceil", "round", "min", "max", "if"}
RESERVED = FUNCTIONS | {"PI"}
LABEL_PARAMS = {"basis", "schedule", "designation"}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = re.compile(r"\d+(\.\d+)?([eE][+-]?\d+)?")


def identifiers(expr: str) -> set[str]:
    return set(IDENT.findall(NUMBER.sub(" ", expr)))


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text())


class Generated(unittest.TestCase):
    def test_committed_parts_match_the_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "parts"
            review = pathlib.Path(tmp) / "REVIEW.md"
            generate.main([str(HERE / "templates"), str(ROOT / "datasets/rules.supports.json"), str(out), str(review)])
            made = {p.name: p.read_text() for p in out.glob("*.json")}
            self.assertEqual(sorted(made), [p.name for p in PARTS])
            for p in PARTS:
                self.assertEqual(made[p.name], p.read_text(), f"{p.name}: re-run scripts/parts/generate.py")
            self.assertEqual(review.read_text(), (HERE / "REVIEW.md").read_text(), "REVIEW.md is stale")

    def test_one_template_per_part(self):
        self.assertEqual([t.name for t in TEMPLATES], [p.name for p in PARTS])
        self.assertEqual(len(PARTS), 18)

    def test_every_default_has_a_stated_source(self):
        for t in TEMPLATES:
            for inp in load(t)["inputs"]:
                placeholder = isinstance(inp["default"], dict)
                self.assertTrue(placeholder or inp.get("$source"), f"{t.name} {inp['name']}: no $source")


class RuleValues(unittest.TestCase):
    """KERNEL §4 rules are read from rules.supports, never typed."""

    def defaults(self, name: str) -> dict:
        return {i["name"]: i["default"] for i in load(ROOT / "parts" / name)["inputs"]}

    def test_saddle_rules(self):
        d = self.defaults("saddle-set.json")
        r = RULES["rows"]
        self.assertEqual(d["n_saddles"], r["SADDLE COUNT"]["value"])
        self.assertEqual(d["arc"], r["SADDLE WEAR PLATE ARC"]["value"])
        self.assertEqual(d["k_wear"], r["SADDLE WEAR PLATE WIDTH PER OD"]["value"])
        self.assertEqual(d["k_web"], r["SADDLE WEB WIDTH PER OD"]["value"])
        self.assertEqual(d["t_min"], r["SADDLE MIN PLATE THICKNESS"]["value"])
        # chord of a 120° arc per diameter = sin 60° = 0.866025 (6 decimals)
        self.assertEqual(d["k_chord"], round(math.sin(math.radians(d["arc"] / 2)), 6))

    def test_saddle_chord_table_is_sin_half_arc(self):
        table = load(ROOT / "parts/saddle-set.json")["tables"][0]
        self.assertEqual([r["key"] for r in table["rows"]], list(range(90, 181, 5)))
        for row in table["rows"]:
            self.assertEqual(row["values"]["k_chord"], round(math.sin(math.radians(row["key"] / 2)), 6))
        # 180° arc: the chord is the whole diameter
        self.assertEqual(table["rows"][-1]["values"]["k_chord"], 1.0)

    def test_base_ring_rules(self):
        d = self.defaults("base-ring.json")
        self.assertEqual(d["k_w"], RULES["rows"]["SKIRT BASE RING WIDTH PER OD"]["value"])
        self.assertEqual(d["k_t"], RULES["rows"]["SKIRT BASE RING THICKNESS PER SKIRT T"]["value"])

    def test_anchor_chair_table_from_od_classes(self):
        # rules: OD ≤ 1000 → 4, ≤ 2000 → 8, ≤ 3000 → 12, else 16. Step keys are lower bounds just above each
        # upper bound, so OD 1000 still gets 4 and OD 1000.5 gets 8.
        part = load(ROOT / "parts/anchor-chairs.json")
        rows = part["tables"][0]["rows"]
        steps = [RULES["rows"][f"SKIRT ANCHOR CHAIRS {i}"] for i in range(1, 5)]
        self.assertEqual([r["values"]["n_chairs"] for r in rows], [s["value"] for s in steps])
        self.assertEqual([r["key"] for r in rows], [0] + [s["odMaxMm"] + generate.STEP_EPS for s in steps[:-1]])
        self.assertEqual(self.defaults("anchor-chairs.json")["n_chairs"], steps[0]["value"])


class KernelRules(unittest.TestCase):
    """Tonnage KERNEL §15.1 save-time checks, so each part loads with no diagnostics."""

    def test_parts(self):
        for path in PARTS:
            with self.subTest(part=path.name):
                part = load(path)
                self.assertTrue(part["id"].startswith("builtin."))
                self.assertEqual(part["scope"], "builtin")
                names = [i["name"] for i in part["inputs"]]
                self.assertEqual(len(names), len(set(names)), "input names unique")
                self.assertFalse(set(names) & RESERVED, "input names not reserved")
                ids = [p["id"] for p in part["primitives"]]
                self.assertEqual(len(ids), len(set(ids)), "primitive ids unique")
                for p in part["primitives"]:
                    exprs = [(k, v) for k, v in p["params"].items() if isinstance(v, str) and k not in LABEL_PARAMS]
                    if isinstance(p["qty"], str):
                        exprs.append(("qty", p["qty"]))
                    for k, v in exprs:
                        unknown = identifiers(v) - set(names) - RESERVED
                        self.assertFalse(unknown, f"{p['id']}.{k} = {v!r}: unknown {unknown}")
                    for k in LABEL_PARAMS & set(p["params"]):
                        self.assertIsInstance(p["params"][k], str)
                tables = part.get("tables", [])
                self.assertEqual(len({t["name"] for t in tables}), len(tables))
                for t in tables:
                    self.assertIn(t["keyInput"], names)
                    keys = [r["key"] for r in t["rows"]]
                    self.assertEqual(keys, sorted(set(keys)), f"table {t['name']} strictly ascending")
                    for r in t["rows"]:
                        self.assertLessEqual(set(r["values"]), set(names) - {t["keyInput"]})


class Generator(unittest.TestCase):
    FAKE = {"version": "0", "rows": {
        "A": {"key": "A", "odMaxMm": None, "value": 7},
        "S 1": {"key": "S 1", "odMaxMm": 500, "value": 2},
        "S 2": {"key": "S 2", "odMaxMm": None, "value": 3},
    }}

    def test_placeholders(self):
        src: list[str] = []
        self.assertEqual(generate.resolve({"$rule": "A"}, self.FAKE, src), 7)
        self.assertEqual(generate.resolve({"$ruleFirst": "S"}, self.FAKE, src), 2)
        self.assertEqual(
            generate.resolve({"$ruleSteps": {"prefix": "S", "value": "n"}}, self.FAKE, src),
            [{"key": 0, "values": {"n": 2}}, {"key": 500.001, "values": {"n": 3}}],
        )
        self.assertEqual(generate.resolve({"$sinHalf": 60}, self.FAKE, src), 0.5)  # sin 30° = 0.5
        self.assertEqual(src, ["rules.supports A", "rules.supports S 1", "rules.supports S 1..2"])

    def test_missing_rule_fails_loudly(self):
        with self.assertRaises(KeyError):
            generate.resolve({"$rule": "NOPE"}, self.FAKE, [])
        with self.assertRaises(KeyError):
            generate.step_rows(self.FAKE, "NOPE")

    def test_strips_source_and_orders_keys(self):
        part, review = generate.build({
            "tags": [], "category": "support", "primitives": [], "inputs": [
                {"name": "x", "unit": "mm", "default": {"$rule": "A"}},
                {"name": "y", "unit": "mm", "default": 3, "$source": "here"}],
            "scope": "builtin", "version": "1.0.0", "name": "N", "id": "builtin.n"}, self.FAKE)
        self.assertEqual(list(part), ["id", "name", "version", "scope", "inputs", "primitives", "category", "tags"])
        self.assertEqual(part["inputs"][1], {"name": "y", "unit": "mm", "default": 3})
        self.assertEqual(review, [("x", 7, "rules.supports A"), ("y", 3, "here")])


if __name__ == "__main__":
    unittest.main()
