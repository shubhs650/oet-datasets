# oet-datasets

Versioned engineering datasets and standard packs for [Tonnage](https://github.com/shubhs650/oet-tonnage) and other Open Engineering Tools apps. MIT; transcribed values are factual data from public sources with attribution recorded per dataset.

## Layout

```
datasets/<name>.json        one dataset per file (format: schemas/dataset.schema.json)
packs/<id>/pack.json        standard packs (company supports/clips/lugs as lookup tables + parts)
packs/<id>/*.csv
schemas/                    JSON schemas for datasets and packs
scripts/<name>/             extraction/generation scripts (python, run with -I); inputs committed
scripts/run_tests.py        runs every scripts/<name>/test_*.py
verification/<name>.json    second-source spot-check rows used by tests
```

## Datasets (see Tonnage docs/DATASETS.md)

Available: `pipe.b36` 1.0.0 and `tube.tema` 1.0.0 (computed), `flange.texasflange` 1.0.0 (transcribed), `materials` 1.0.0 (transcribed, every row script-cross-checked), `heads.blank` 1.0.0 (preset). Provenance in `scripts/<name>/SOURCE.md`, open items in `scripts/<name>/REVIEW.md`.

Planned:

`flange.<second>` · `bolting.b165` · `fitting.b169` · `section.is` · `section.eu` · `section.us` · `preset.*` · `rules.supports` · `stress.sec2d-small`

## Rules

- Values are extracted by code from the source document. Nothing is typed from memory.
- Transcribed rows carry `srcValue`, `verifiedBy`, `verifiedOn`. A PR lists a ≥5 % random sample; a human verifies it against the source and ticks it; CI fails on rows without `verifiedBy`.
- Computed datasets store inputs (dimensions) only; mass is computed by the consumer.
- Normalise to kg / mm; keep originals in `srcValue`.
- Semver per dataset; tag the repo (`vYYYY.MM.N`) for consumers to pin.

## Consumers

Tonnage vendors this repo with `pnpm sync:datasets` and records the commit in `datasets/VERSION`.
