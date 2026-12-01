# flange.weldbend — provenance

`datasets/flange.weldbend.json` lists approximate forged-flange weights from the **Weldbend Corporation
Catalog, 63rd edition** ("calculated flange weights", pp. 99-104) by NPS, pressure class and flange type. It is
the second flange catalogue (Tonnage ROADMAP M2 item 8): Weldbend (Argo, Illinois) is a manufacturer that
publishes its own weight tables; nothing here is read from Texas Flange. It is a **transcribed** dataset: every
row keeps the printed pound value in `srcValue` with its catalogue page and column, and
`massKg` = lb x 0.45359237 (exact), rounded to 0.001 kg.

Covered: ASME B16.5 NPS 1/2-24, Class 150, 300, 600, 900, 1500, 2500 (Class 2500 to NPS 12), types WN, SO, TH,
LJ, BL (SO and TH share the catalogue's "threaded & slip-on" column; Class 2500 is threaded only); B16.47
Series A (WN, BL) and Series B (WN-B, BL-B) NPS 30, 36, 42, 48, Class 150-900 (Series B Class 600/900 to NPS 36).
Same key and type labels as `flange.texasflange`, so a project can switch catalogue.

## Pipeline

```
sources (two PDFs, not committed)
  └─ extract.py    -> input/observations.csv               every weight cell of both PDFs (committed)
  └─ generate.py   -> datasets/flange.weldbend.json        rows kept by the consensus rule
                      verification/flange.weldbend.json    the agreeing metric reading of every row
                      REVIEW.md                            conversion per section, cells left out, sanity flags
  └─ crosscheck.py -> CROSSCHECK.md                        row-by-row comparison with flange.texasflange
  └─ ../sample.py  -> SAMPLE.md                            5 % spot-check list for the maintainer
```

```
python -I scripts/flange.weldbend/extract.py <sources-dir> scripts/flange.weldbend/input/observations.csv
python -I scripts/flange.weldbend/generate.py scripts/flange.weldbend/input/observations.csv \
    datasets/flange.weldbend.json verification/flange.weldbend.json scripts/flange.weldbend/REVIEW.md
python -I scripts/flange.weldbend/crosscheck.py datasets/flange.texasflange.json datasets/flange.weldbend.json \
    scripts/flange.weldbend/CROSSCHECK.md
python -I scripts/run_tests.py
```

`generate.py` and `crosscheck.py` need only committed files. `extract.py` needs the two PDFs below (pdfplumber);
download each URL into one folder under the listed file name; it refuses a file whose sha256 differs from
`sources.json`.

## How the pages are read

pp. 99-104 are born-digital text, one page per class. Column positions come from the header words
("threaded & slip-on", "weld neck", "blind", "lap joint") on each page; every value must sit under exactly one
header and every row must fill all four columns, otherwise the page is refused. Section markers ("asme b16.5",
"asme b16.47 series a/b") set the standard. A "—" (B16.47 slip-on and lap joint) is not made, not a weight.
Class 2500: B16.5 has no Class 2500 slip-on and the catalogue's Class 2500 dimension page (p. 97) lists hub
lengths for threaded, lap joint and weld neck only, so p. 104's "threaded & slip-on" weights become TH rows
only; `extract.py` checks p. 97's header before applying this.

## Consensus rule (generate.py)

A cell is kept when the imperial catalogue prints a clean number and the **English metric edition** of the same
catalogue (separately published PDF, kilograms to 0.01 kg) prints the matching weight. The metric edition
converts at 0.45359 kg/lb, mostly rounding and sometimes truncating, so agreement is within 0.01 kg. Its
**Class 600 B16.5 section converts twice** (prints lb x 0.45359^2, e.g. 2 lb as 0.41 kg); the factor is decided
per section by majority and every cell of the section must fit it. Those metric cells are still a fixed
function of the same printed pounds, so they confirm the transcription. Kept rows carry
`verifiedBy: "script:flange-weldbend-crosscheck"`.

The metric edition is the same publisher's data, so it proves the transcription, not the catalogue. The
vendor-to-vendor check against `flange.texasflange` is `CROSSCHECK.md`: 596 shared rows, 582 printed
identically, 11 different within max(5 %, 1 lb), 3 flagged. The two lists share an origin, so agreement
shows consistency, not two independent weighings.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| wb-catalogue | Weldbend Corporation, Catalog, Sixty-Third Edition (imperial, 186 pages; PDF modified 2024-12-04) | `weldbend-catalog-63.pdf` | https://www.weldbend.com/catalog.pdf | `c92aba906c9a2693417a339ab9c3f0de854c907d310556477c0ddd68f58a7c6d` |
| wb-metric | Weldbend Corporation, Catalog, Sixty-Third Edition, English metric version (186 pages; PDF modified 2022-03-02) | `weldbend-catalog-63-metric.pdf` | https://www.weldbend.com/Catalog_63_English_Metric.pdf | `51960079f8495927fdc19209bbdc4e79dcec3a6fd0461d7d1f425cfd4c4a618a` |
