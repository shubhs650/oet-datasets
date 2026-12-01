# flange.texasflange — provenance

`datasets/flange.texasflange.json` lists approximate forged-flange weights from the **Texas Flange Product
Catalog ver 5.1** by NPS, pressure class and flange type. It is a **transcribed** dataset: every row keeps the
printed pound value in `srcValue` with its catalogue page, and `massKg` = lb x 0.45359237 (exact), rounded to
0.001 kg.

Covered: ASME B16.5 NPS 1/2-24, Class 150-2500, types WN, SO, TH, SW, LJ, BL (catalogue pp. 10-12);
B16.47 Series A (WN, BL) and Series B (WN-B, BL-B) NPS 26-60, Class 75-900 (pp. 17-27); long weld neck LWN
NPS 1/2-24, Class 150-2500 (pp. 56-62), with `lengthMm` = base length and `kgPerMm` = weight per extra mm.

## Pipeline

```
sources (PDF + HTML snapshots, not committed)
  └─ extract.py   -> input/observations.csv   every weight cell each reading prints (committed)
  └─ generate.py  -> datasets/flange.texasflange.json        rows kept by the consensus rule
                     verification/flange.texasflange.json    the agreeing second reading of every row
                     REVIEW.md                               cells left out, sanity flags, sections skipped
  └─ ../sample.py -> SAMPLE.md                               5 % spot-check list for the maintainer
```

```
python -I scripts/flange.texasflange/extract.py <sources-dir> scripts/flange.texasflange/input/observations.csv
python -I scripts/flange.texasflange/generate.py scripts/flange.texasflange/input/observations.csv \
    datasets/flange.texasflange.json verification/flange.texasflange.json scripts/flange.texasflange/REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only the committed `input/` file. `extract.py` needs the snapshots below (pdfplumber);
download each URL into one folder under the listed file name; `extract.py` refuses a file whose sha256 differs
from `sources.json`. Web pages change, so a fresh download may not match: record the new hash, re-run, and
review the diff of `observations.csv`.

## How each section is read

- **pp. 10-12 (B16.5 weight list)** are born-digital text: rows `<NPS> SO TH SW LJ BL WN` per class block;
  Class 2500 prints `….` for SO and SW (no rows).
- **pp. 17-27 (B16.47)** are scanned pages with the PDF's own OCR text layer. Columns are found from word
  positions; the two right-most are the weld neck and blind weights. A cell is used only when it is one clean
  number (`27i?`, `=2040` or a blank are refused, not repaired). Row NPS comes from the row order (26, 28, ...)
  checked against every readable NPS cell.
- **pp. 56-62 (long weld neck)**: the LWN base weight, its base length L and the weight per extra inch.

## Consensus rule (generate.py)

A cell is kept when the catalogue prints a clean number, at least one second reading agrees, and none disagrees:

- B16.47 and LWN: the publisher's website tables (same data, separately typeset HTML) must print the same
  number (and, for LWN, the same L and lb/in).
- B16.5: wermac.org's weight chart, which credits Texas Flange and prints kg converted at 0.45 kg/lb, rounded
  or truncated to 0.1 kg (and to the whole kg when the product ends in .95). Agreement: within max(0.1 kg, 1 %)
  of lb x 0.45359237, or equal to lb x 0.45 rounded/truncated to 0.1 kg or 1 kg.

Kept rows carry `verifiedBy: "script:flange-texasflange-crosscheck"` and `verifiedOn` = retrieval date.
**Both second readings reproduce the Texas Flange catalogue**, so the check proves the transcription, not the
catalogue: a catalogue typo printed identically everywhere would pass (wermac did catch the Class 600 NPS 8
threaded/socket-weld `15` lb, left out). Cross-checking against an independent vendor is ROADMAP M2 item 8.
Weights that fall with rising NPS or class are listed in REVIEW.md as sanity flags; rows are kept.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| tf-catalogue | Texas Flange & Fitting Supply, Product Catalog ver 5.1 (80 pages; PDF modified 2026-06-03). Same bytes as the older URL .../2019/06/catalog-c-v5.pdf | `tf-catalog-v5.1.pdf` | https://media.texasflange.com/wp-content/uploads/2026/06/catalog-v5.1.pdf?v=20260609 | `b928ea9a5337765fd11b513ff97664c2f7bbae86c3497a5419b56beb10db62e3` |
| tf-website | Texas Flange website, ANSI B16.47 Series A Class 150 (HTML table of the same catalogue data) | `tf-web-class-150-ser-a.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-a-flanges/class-150-ser-a/ | `df04156a58b273e35b7f591a231f67d6ab319a86ddd2f374600cbb59666f3761` |
| tf-website | Texas Flange website, ANSI B16.47 Series A Class 300 (HTML table of the same catalogue data) | `tf-web-class-300-ser-a.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-a-flanges/class-300-ser-a/ | `f279ca5f883e54cc79b8c1e6b89af357074a5141f853cc18f8817cbf83c8fded` |
| tf-website | Texas Flange website, ANSI B16.47 Series A Class 400 (HTML table of the same catalogue data) | `tf-web-class-400-ser-a.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-a-flanges/class-400-ser-a/ | `c11de710cf8c743374a30f449374dfc451aafeb7b2505982c6a921d9055996c3` |
| tf-website | Texas Flange website, ANSI B16.47 Series A Class 600 (HTML table of the same catalogue data) | `tf-web-class-600-ser-a.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-a-flanges/class-600-ser-a/ | `f14688ba0861008136e9a98586fe8a7e15dbc643b0b5edfd4c6fe9f3bf7aafcf` |
| tf-website | Texas Flange website, ANSI B16.47 Series A Class 900 (HTML table of the same catalogue data) | `tf-web-class-900-ser-a.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-a-flanges/class-900-ser-a/ | `9375b061b22ff41e19179e3d861288efef7c399e57b0494bca13bd5179cf4018` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 75 (HTML table of the same catalogue data) | `tf-web-class-75-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-75-ser-b/ | `dc549810492b756476adb91fd717969a503fc7251619384eb7c660dbe3801061` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 150 (HTML table of the same catalogue data) | `tf-web-class-150-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-150-ser-b/ | `a4343d20c4402eec84cdcb9b297e3bad79bbf52ae738f9a8c0dfe1b056a40dcd` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 300 (HTML table of the same catalogue data) | `tf-web-class-300-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-300-ser-b/ | `53bba984529baf07348fc6191a048b0067b3e809f48a21d2bb5a39573a48d9d0` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 400 (HTML table of the same catalogue data) | `tf-web-class-400-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-400-ser-b/ | `f86cd5d4fc8ec3722132e7c6a051d80a6976e0abf5b6bec7cfa3cf4b63fbfe58` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 600 (HTML table of the same catalogue data) | `tf-web-class-600-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-600-ser-b/ | `2e90f3b9eabd68cf23abf54fd632c707ffcecb729069181424dfe07ffa689b80` |
| tf-website | Texas Flange website, ANSI B16.47 Series B Class 900 (HTML table of the same catalogue data) | `tf-web-class-900-ser-b.html` | https://texasflange.com/products/flange-dims-weights/ansi-b16-47-series-b-flanges/class-900-ser-b/ | `8181fbff37393a841e5220721fca4f591776cad2cf5b4675fbc5bc6cf247a8ee` |
| tf-website | Texas Flange website, Class 150 Standard Connection (long weld neck) specifications | `tf-web-class-150-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-150-lwn/ | `f5dcd66987ae4267346ab47287a7086e225eb4afc0e5a2a38e2ed36841680ec3` |
| tf-website | Texas Flange website, Class 300 Standard Connection (long weld neck) specifications | `tf-web-class-300-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-300-lwn/ | `ed1b28f5462d103420d35b96f31e1424b2992bc78e1529d8db388a54219035af` |
| tf-website | Texas Flange website, Class 400 Standard Connection (long weld neck) specifications | `tf-web-class-400-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-400-lwn/ | `752d2801db37ab8a44f29f9803f943264ed9b674075b6f7d903a360cf4727453` |
| tf-website | Texas Flange website, Class 600 Standard Connection (long weld neck) specifications | `tf-web-class-600-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-600-lwn/ | `0043b854b35802f3bc8eef04b71139ced351b09ba1d4990d79e11a3c66dd043f` |
| tf-website | Texas Flange website, Class 900 Standard Connection (long weld neck) specifications | `tf-web-class-900-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-900-lwn/ | `49575354cfd1c5f50726049fd56a5568786fae6a5ad0053d1c2a0cc96c735aa4` |
| tf-website | Texas Flange website, Class 1500 Standard Connection (long weld neck) specifications | `tf-web-class-1500-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-1500-lwn/ | `198d30e0ccc6270c232e1b31c9de918f4b42a99e396ee00c7c5b4c3c3bb5f655` |
| tf-website | Texas Flange website, Class 2500 Standard Connection (long weld neck) specifications | `tf-web-class-2500-lwn.html` | https://texasflange.com/products/flange-dims-weights/long-weld-neck-standard-connection-flanges/class-2500-lwn/ | `8a305a964987523e7ebb4503f422dc5f7950f63d1c5f32e1eb604c60efd819a2` |
| wermac | Werner Soelken, wermac.org 'ASME B16.5 Forged Flanges Weight Chart' (kg; the page credits Texas Flange as its source) | `wermac-weightchart-b16.5.html` | https://www.wermac.org/flanges/weightchart_asme_b16-5.html | `3ba79b5faf5e879722b31c16d7133c5d38507ed13374b0dd21232ad9a25a11d3` |
