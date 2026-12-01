---
paths: ["scripts/**"]
---
Scripts are Python 3.12, standard library + pdfplumber/pypdf/jsonschema only; deterministic; take input path and output path as arguments; print a summary of rows written; never fetch from the network at run time (download once, commit or record sha256).
