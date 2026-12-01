# Contributing datasets

1. Open an issue naming the dataset and the source (public catalogue/standard excerpt with revision).
2. Write or reuse a script under `scripts/<dataset>/` that reads the source file (PDF/CSV) and emits `datasets/<name>.json`. Commit the script and its input (or a stable URL + sha256 in `SOURCE.md` when the file cannot be redistributed).
3. Add `verification/<name>.json` with ≥5 % of rows from a second source where one exists.
4. Run `python -I scripts/validate.py` (schema, uniqueness, sanity).
5. In the PR, paste the random spot-check sample (`python -I scripts/sample.py datasets/<name>.json`) as a checklist. A maintainer ticks verified rows; only then are they marked `verifiedBy`.
6. Bump the dataset `version`; the maintainer tags the repo.

Corrections: same flow with the source page attached; patch version bump.
Packs: see `packs/README.md`.
