#!/usr/bin/env python3
"""Run every scripts/<dataset>/test_*.py in its own interpreter (dataset folders are not packages,
and each holds its own generate.py). Run with: python -I scripts/run_tests.py"""
import pathlib
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parent
failed = 0
for t in sorted(root.glob("*/test_*.py")):
    print(f"== {t.relative_to(root.parent)}", flush=True)
    failed += subprocess.run([sys.executable, "-I", str(t)]).returncode != 0
sys.exit(1 if failed else 0)
