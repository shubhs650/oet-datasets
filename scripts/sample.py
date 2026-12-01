#!/usr/bin/env python3
"""Print a deterministic ≥5 % random sample of a dataset as a markdown checklist for human spot-check.
Run with: python -I scripts/sample.py datasets/<name>.json [seed]"""
import json, sys, random
d = json.load(open(sys.argv[1]))
rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 42)
n = max(5, (len(d["rows"]) + 19) // 20)
idx = sorted(rng.sample(range(len(d["rows"])), min(n, len(d["rows"]))))
cols = d["columns"]
print(f"Spot-check sample for {d['name']} v{d['version']} ({n} of {len(d['rows'])} rows, seed {sys.argv[2] if len(sys.argv)>2 else 42}). Source: {d['source']}\n")
for i in idx:
    print(f"- [ ] row {i}: " + ", ".join(f"{c}={v}" for c, v in zip(cols, d["rows"][i]) if c not in ("verifiedBy", "verifiedOn")))
