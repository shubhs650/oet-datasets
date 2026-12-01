# oet-datasets — instructions for Claude Code

Datasets and standard packs consumed by Tonnage. Read `README.md`, `CONTRIBUTING.md`, `schemas/`. Format and inventory: the Tonnage repo's `docs/DATASETS.md`.

Non-negotiables:
- Never type a value from memory. Write a script under `scripts/<dataset>/` that reads the source document (PDF via pdfplumber/pypdf, CSV, or a committed input table) and emits the JSON. Commit script + input (or `SOURCE.md` with URL + sha256).
- Computed datasets (pipe, tube, bolting mass) store dimensions only.
- Transcribed rows need `srcValue`; leave `verifiedBy` empty for rows you did not cross-check by a second source. Rows cross-checked by script against a second source may carry `verifiedBy: "script:<name>"`. Human-verified sample rows are ticked by the maintainer in the PR (`needs-human`).
- Run `python -I scripts/validate.py` before opening a PR; paste `python -I scripts/sample.py` output in the PR.
- Bump `version`; never rewrite history of a tagged release.
