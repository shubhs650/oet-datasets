# section.eu — provenance

`datasets/section.eu.json` lists the nominal mass per metre of European hot-rolled sections: IPE (with
the IPE A / IPE O variants and IPE 750 x m), HE AA / A / B / M and HE m x kg sizes (EN 10365:2017), UPN
channels (EN 10365:2017, formerly DIN 1026-1), and equal and unequal angles (EN 10056-1:2017). It is a
**transcribed** dataset: one `kgPerM` per designation, the key Tonnage's `datasets/` module reads for the
`section` group.

The standards are not freely available, so the masses are extracted by code from manufacturer
catalogues (ArcelorMittal, British Steel, Kocaer) and public tables (STAD, Engineering ToolBox,
Project Materials), and a row is kept only where at least two of them agree.

## Pipeline

```
python -I scripts/section.eu/extract.py <sources-dir> scripts/section.eu/input/observations.csv
python -I scripts/section.eu/generate.py scripts/section.eu/input/observations.csv \
    datasets/section.eu.json verification/section.eu.json scripts/section.eu/REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only the committed `input/observations.csv` (every mass cell each source prints, with
the page or table it came from). `extract.py` needs the source files: download each URL below into one
folder under the listed file name; it refuses a file whose sha256 differs. Web pages change; after a fresh
download record the new hash, re-run, and review the diff of `observations.csv`.

## Extraction notes (extract.py)

- ArcelorMittal: section tables on pages 55-117. The mass column can be preceded by a minimum-order
  footnote ('40'), so the mass is taken as the first or second number that 0.785 x the printed area
  (cm2, same row) confirms within 2 %. Property tables without an area are skipped.
- British Steel: designation, serial size, then mass (IPE, HE); angles print serial size, mass and area.
- Engineering ToolBox: HE tables label rows '340A'; angle rows give legs and thickness in separate columns.
  Its unequal-angle table prints the area again in the weight column; those cells dissent and are listed
  in REVIEW.md.
- STAD may reproduce manufacturer catalogue data; it counts as one source.

## Consensus rules (scripts/lib/sections.py)

- Every printed mass is an interval: the value plus or minus half its last printed digit (79,5 kg/m is
  79.45 to 79.55; 31 lb/ft is 30.5 to 31.5 lb/ft). lb/ft converts exactly (x 0.45359237 / 0.3048).
  Two sources agree when their intervals overlap, so 5,6 (one decimal) agrees with 5.59 but 5.59 and
  5.60 do not.
- A designation is kept when at least two sources agree and agreeing sources outnumber dissenting ones.
  A source that prints two different masses for one designation is ignored for it.
- The kept text is that of the highest-precedence agreeing source; `srcValue` keeps it with its unit and
  names every agreeing source. `verification/<name>.json` holds another agreeing source's text per row.
- Kept rows carry `verifiedBy: "script:<name>-crosscheck"` and `verifiedOn` = retrieval date; the PR
  lists a 5 % random sample for the maintainer to tick against the sources.
- REVIEW.md lists every designation left out (single source, disagreement), kept rows with a dissent,
  and printed masses that differ from 0.785 x printed area by more than rounding + 1 % (information).

## Labels

`IPE 200`, `IPE A 200`, `IPE O 200`, `IPE 750X137`, `HEAA 200`, `HEA 200`, `HEB 200`, `HEM 200`,
`HE 1000X584`, `UPN 200`, `L 100X100X10`, `L 200X100X10` (legs x thickness, mm). Upper case, single
spaces, as Tonnage's label normaliser produces. Keys do not collide with section.us (no space after `L`).

## Known gaps

- IPE AA, IPE V and many HE m x kg sizes come from ArcelorMittal only; HL/HD/UPE/UB/UC are out of scope.
- EN angles above 100 x 100 mm are listed by ArcelorMittal and STAD; where they round differently
  (61,2 vs 61.3) the row is left out rather than picking one.
- Flats are not included: Tonnage models a flat as a plate primitive (width x thickness x density).

## Sources (retrieved 2026-12-01)

| id | precedence | source | file | URL | sha256 |
| --- | --- | --- | --- | --- | --- |
| am | 1 | ArcelorMittal Europe - Long Products, 'Sections and Merchant Bars' sales programme, version 2026-3 (FR/EN/DE): IPE, HE, angles (EN 10365:2017, EN 10056-1:2017) | `am-sales-programme.pdf` | https://constructalia.arcelormittal.com/files/V2026_3_Sales%20programme_FR_EN_DE--123b7234b68e0b1b5576b03bb791a537.pdf | `95c65bce89084315f752aaa1b666c6109c0a7316a12297933725fd353c23c932` |
| bs | 2 | British Steel datasheets 'European sections - IPE', 'European sections - HE', 'Equal angles (EA)', 'Unequal angles (UA)' (2026-07) | `bs-ipe.pdf` | https://www.britishsteel.co.uk/wp-content/uploads/2026/07/IPE-datasheet-21.07.26.pdf | `a0a8f75b93a3d74d93b40d7dd43cd055a9e193fe521ca75ed5b5bc42bf612934` |
| bs | 2 | British Steel datasheets 'European sections - IPE', 'European sections - HE', 'Equal angles (EA)', 'Unequal angles (UA)' (2026-07) | `bs-he.pdf` | https://www.britishsteel.co.uk/wp-content/uploads/2026/07/HE-datasheet-21.07.26.pdf | `79c836554508061f0f37b59a10fbb053ae81ad84327e8c701bf9766d912ad6f1` |
| bs | 2 | British Steel datasheets 'European sections - IPE', 'European sections - HE', 'Equal angles (EA)', 'Unequal angles (UA)' (2026-07) | `bs-ea.pdf` | https://www.britishsteel.co.uk/wp-content/uploads/2026/07/EA-datasheet-21.07.26.pdf | `247e3599a50e6702867ddbed1639686009ee46e2c71a0613b597378bb02b4703` |
| bs | 2 | British Steel datasheets 'European sections - IPE', 'European sections - HE', 'Equal angles (EA)', 'Unequal angles (UA)' (2026-07) | `bs-ua.pdf` | https://www.britishsteel.co.uk/wp-content/uploads/2026/07/UA-datasheet-21.07.26.pdf | `f5810d854aa432c949a719cb856be9da467976c67437bfbf4aae96f62d0401bd` |
| kocaer | 3 | Kocaer Steel, 'UPN Channel' product sheet (DIN 1026-1 dimensions) | `kocaer-upn.pdf` | https://kocaersteel.com/uploads/2025/02/channels-upn.pdf | `ee1dd87b9ced6fde806d2305f6bf580063b3c66873b1ebb436c17fe8b3bf1048` |
| stad | 4 | STAD (steel distributor, France), 'Sections products ranges' technical data pages: IPE, HE, L, UPN | `stad-ipe.html` | https://www.stad.fr/en/sections-products-ranges-ipe | `67a8c14d9b218215cbbc730aed4afc50dd12e5a7dd350558d0b7d10654f6b8ed` |
| stad | 4 | STAD (steel distributor, France), 'Sections products ranges' technical data pages: IPE, HE, L, UPN | `stad-he.html` | https://www.stad.fr/en/sections-products-ranges-he | `f0af09f8e6c9df08cf9c18a42d602fe4c0cd677c85ffc4fe7f6d5bf388b361ce` |
| stad | 4 | STAD (steel distributor, France), 'Sections products ranges' technical data pages: IPE, HE, L, UPN | `stad-l.html` | https://www.stad.fr/en/sections-products-ranges-l | `e98ede64cdacbebb3e024f8c9ce352c1beee5ff0af07e2bc8f2b3b4782cc415d` |
| stad | 4 | STAD (steel distributor, France), 'Sections products ranges' technical data pages: IPE, HE, L, UPN | `stad-upn.html` | https://www.stad.fr/en/sections-products-ranges-upn | `3317abef924987c187ffa1e76b5cd9b3183f63bae8059e094d0777aa4143ff95` |
| etb | 5 | The Engineering ToolBox, 'HE-A / HE-B / HE-M Steel Beams' and 'Steel Angles - Equal Legs / Unequal Legs' (metric) | `etb-hea.html` | https://www.engineeringtoolbox.com/he-a-steel-beams-d_1313.html | `9cd285c9201eeed110a1a6cd25a1e7cb11bcf41aace3b420ebcefcbfa8397a67` |
| etb | 5 | The Engineering ToolBox, 'HE-A / HE-B / HE-M Steel Beams' and 'Steel Angles - Equal Legs / Unequal Legs' (metric) | `etb-heb.html` | https://www.engineeringtoolbox.com/he-b-steel-beams-d_1314.html | `b058fa56a600da5c96304f29951570270f2064f0cda94568e105444bbad76f7a` |
| etb | 5 | The Engineering ToolBox, 'HE-A / HE-B / HE-M Steel Beams' and 'Steel Angles - Equal Legs / Unequal Legs' (metric) | `etb-hem.html` | https://www.engineeringtoolbox.com/he-m-steel-beams-d_1315.html | `abf7da093b7654b7664e82281e0ee22f2dc113a928c0265f3b2e0d908871fa00` |
| etb | 5 | The Engineering ToolBox, 'HE-A / HE-B / HE-M Steel Beams' and 'Steel Angles - Equal Legs / Unequal Legs' (metric) | `etb-l-equal.html` | https://www.engineeringtoolbox.com/steel-angles-d_1324.html | `f55fd853b7728eecf730ea6882e0d4d0f7b03bd35c03fe3dba61321ad126ac51` |
| etb | 5 | The Engineering ToolBox, 'HE-A / HE-B / HE-M Steel Beams' and 'Steel Angles - Equal Legs / Unequal Legs' (metric) | `etb-l-unequal.html` | https://www.engineeringtoolbox.com/steel-angles-unequal-legs-d_1325.html | `985d3c24c276a059ec52320397f3ddbb0323ba0012e689381486ebf163d63fde` |
| pm | 6 | Project Materials (blog.projectmaterials.com), 'IPE & IPN Steel Beams: Sizes, Weights' and 'UPN Channel: Dimensions and Weight Chart' | `pm-ipe.html` | https://blog.projectmaterials.com/steel/steel-beams-sizes-ipe-inp | `fd7bfa48cb7cdb463eb6ff13a0a6f2e3a0966485d8fc2edd812089b7c8546123` |
| pm | 6 | Project Materials (blog.projectmaterials.com), 'IPE & IPN Steel Beams: Sizes, Weights' and 'UPN Channel: Dimensions and Weight Chart' | `pm-upn.html` | https://blog.projectmaterials.com/quick-answers/steel/upn-channel-dimensions-weight/ | `e3017b56fc8d764726d4ea58d3ad716f3caa2f9e4c19ec510bc09f31073be107` |
