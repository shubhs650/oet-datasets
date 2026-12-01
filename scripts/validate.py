#!/usr/bin/env python3
"""Validate every datasets/*.json against schemas/dataset.schema.json plus uniqueness/provenance checks.
Run with: python -I scripts/validate.py   (requires: pip install jsonschema)"""
import json, sys, pathlib
from jsonschema import validate
root = pathlib.Path(__file__).resolve().parents[1]
schema = json.loads((root / "schemas/dataset.schema.json").read_text())
bad = 0
for f in sorted((root / "datasets").glob("*.json")):
    d = json.loads(f.read_text())
    validate(d, schema)
    cols = d["columns"]
    keycols = [c for c in cols if c in ("kind", "nps", "cls", "type", "schedule", "od", "wall", "odIn", "bwg", "designation", "key", "spec", "form", "id", "temp")]
    seen = set()
    for i, r in enumerate(d["rows"]):
        if len(r) != len(cols):
            print(f"{f.name}: row {i} has {len(r)} values, expected {len(cols)}"); bad += 1
        k = tuple(r[cols.index(c)] for c in keycols)
        if keycols and k in seen:
            print(f"{f.name}: duplicate key {k} at row {i}"); bad += 1
        seen.add(k)
        if d["kind"] == "transcribed" and not r[cols.index("verifiedBy")]:
            print(f"{f.name}: row {i} lacks verifiedBy"); bad += 1
    print(f"{f.name}: {len(d['rows'])} rows OK" if not bad else f"{f.name}: problems")
sys.exit(1 if bad else 0)
