# heads.blank — provenance

`datasets/heads.blank.json` carries the head blank-diameter and forming-thinning factors that Tonnage's
`geometry/heads` uses for **ordered** (blank) weight (KERNEL §2.1, ADR-0020): one row per head type with the
`HeadBlankFactors` its rule uses. It is a **preset** dataset: approximate forming practice, reviewed by the
maintainer (oet-tonnage issue #27), never part of the five weights.

## Pipeline

```
python -I scripts/heads.blank/extract.py <sources-dir> scripts/heads.blank/input/observations.csv
python -I scripts/heads.blank/generate.py scripts/heads.blank/input/observations.csv \
    datasets/heads.blank.json scripts/heads.blank/REVIEW.md
python -I scripts/run_tests.py
```

`extract.py` reads the factors from the KERNEL.md bullet 'Blank and ordered thickness' and from
`DEFAULT_HEAD_BLANK` in `geometry/heads.ts`; `generate.py` keeps a factor only where both print the same value
(a disagreement leaves it null and is listed in REVIEW.md).

## Citation

The rules are the ones KERNEL §2 states: 2:1 ellipsoidal Db ≈ 1.24·D + 2·sf; torispherical
Db ≈ D + D/42 + 2·sf + (2/3)·rk (the flanged-and-dished approximation printed in head-makers' tables);
hemispherical blank area = finished area × (1 + thinning); flat D + 2·sf; ordered t = t / (1 − thinning)
for dished heads, default thinning 10 %. No public head-maker table that prints these factors in a form a
script can read was found; the values are therefore the kernel specification's, and published variants
(OD-based, + t, fixed trim, 2:1 factors 1.16–1.25) are recorded in the dataset note for the reviewer.

## Sources (oet-tonnage commit 0edcd63, retrieved 2026-12-01)

| id | file | URL | sha256 |
| --- | --- | --- | --- |
| kernel-md | `oet-tonnage-KERNEL-0edcd63.md` | https://raw.githubusercontent.com/shubhs650/oet-tonnage/0edcd63d9aeb361a618182f26180f0ff4237a15a/docs/KERNEL.md | `8f1e706520977bb0dd543cd254e686b9d382961c3b0c5d51823f8b6f29d7a46c` |
| kernel-code | `oet-tonnage-heads-0edcd63.ts` | https://raw.githubusercontent.com/shubhs650/oet-tonnage/0edcd63d9aeb361a618182f26180f0ff4237a15a/packages/core/src/geometry/heads.ts | `e69d936d75e950fe0f0ff6116ce3d7b234721f96b719923da39edbc809af3e15` |
