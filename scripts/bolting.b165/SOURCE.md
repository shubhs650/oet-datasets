# bolting.b165 — provenance

`datasets/bolting.b165.json` lists, per flange NPS and pressure class, the stud count, stud diameter and
raised-face stud length for ASME B16.5 flanges, together with the ASME B18.2.2 heavy hex nut dimensions
for that stud size. It is a **computed** dataset: it stores dimensions only and consumers compute mass
(oet-datasets CLAUDE.md; Tonnage PRD section 13, "computed from stud/nut dimensions x density").

The standards are not freely redistributable, so the values are extracted by code from public tables that
reproduce them, and a value is kept only where at least two of those sources agree.

## Pipeline

```
sources (HTML snapshots, not committed)
  └─ extract.py   -> input/observations.csv        every cell each source prints (committed)
  └─ generate.py  -> datasets/bolting.b165.json     consensus rows
                     verification/bolting.b165.json second-source value per row + nut weight check
                     REVIEW.md                      cells left out, dissents, length spreads
```

```
python -I scripts/bolting.b165/extract.py <sources-dir> scripts/bolting.b165/input/observations.csv
python -I scripts/bolting.b165/generate.py scripts/bolting.b165/input/observations.csv \
    datasets/bolting.b165.json verification/bolting.b165.json scripts/bolting.b165/REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only the committed `input/` file. `extract.py` needs the snapshots: download each URL
below into one folder under the listed file name (for example `curl -L -o <file> <url>`, with a browser
User-Agent); it refuses a file whose sha256 differs from `sources.json`.

## Columns

| column | meaning |
| --- | --- |
| `nps`, `cls` | key: flange NPS label (`1/2`, `1-1/4`, `24`) and class (150 ... 1500) |
| `count` | studs per flange joint |
| `boltDia` | stud diameter, inch label (`7/8`, `1-1/8`) |
| `boltDiaMm` | stud diameter, mm (inch x 25.4) |
| `studLenMm` | stud length for raised-face flanges, mm |
| `nutAfMm`, `nutHMm` | heavy hex nut width across flats F and thickness H (B18.2.2 basic), mm |

Consumer formulas (rho = bolting material density, kg/m3; lengths mm):

- stud kg = rho x pi/4 x boltDiaMm^2 x studLenMm x 1e-9 (full-diameter rod; threads ignored)
- nut kg = rho x (sqrt(3)/2 x nutAfMm^2 - pi/4 x boltDiaMm^2) x nutHMm x 1e-9
- a joint has `count` studs and `2 x count` nuts.

The nut formula is checked against Engineers Edge's printed approximate nut weights: within 2.5 % from
5/8 in to 4 in, -8 % at 1/2 in (see REVIEW.md and `verification/bolting.b165.json`).

## Consensus rules (generate.py)

- One vote per source and cell. A source's pages are pooled (Engineering ToolBox d_464 + d_1015; the three
  Project Materials pages); a source whose pages contradict each other has no vote on that cell.
- Count and diameter: exact agreement of at least two sources, and agreeing sources outnumber dissenters.
  Texas Flange prints diameters to two decimals (0.63, 1.13); they are snapped to the nearest 1/8 in
  when within 0.005 in.
- Stud length: the sources print lengths on different bases (Texas Flange runs 1/4 in shorter than
  Engineering ToolBox almost everywhere; Project Materials' spiral-wound-gasket table is longer). Lengths
  within 1/4 in of each other agree, and the **longest** agreeing length is kept, so the stud fits every
  agreeing basis and the weight errs slightly heavy. srcValue lists the printed lengths.
- Project Materials' 'Stud Bolt Length Chart' prints lengths about 1 in longer than every other source on
  an unstated basis; its lengths are extracted but do not vote (`votes` in sources.json).
- Nut F and H: exact agreement of at least two of wermac, Engineers Edge and AMES Web.
- Kept rows carry `verifiedBy: "script:bolting-b165-crosscheck"` and `verifiedOn` = retrieval date.

## Known gaps

- Class 400 (only Engineering ToolBox prints it) and class 2500 stud lengths (only Texas Flange prints them
  on a raised-face basis) are left out. Class 1500 NPS 14 and 16 lengths disagree by 1/2 in. See REVIEW.md.
- B16.47 (NPS 26 and above) is not covered.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| texasflange | Texas Flange, 'Bolt and Stud Dimensions for ASME B16.5 Flanges' (count, diameter, stud length RF and RTJ, classes 150-2500) | `texasflange-bolt.html` | https://texasflange.com/products/flange-dims-weights/bolt-and-stud-dimensions-asme-b16-5-flanges/ | `97a3bb4b248c9b51247f86d3133d879215791ff6cb8fcb8d3ffd34275317bba7` |
| engineeringtoolbox | The Engineering ToolBox, 'ASME/ANSI B16.5 Flanges and Bolt Dimensions - Class 150 to 2500' (d_464) and 'Forged Steel Flanges - Stud Charts' (d_1015, classes 150-1500) | `etb-d464.html` | https://www.engineeringtoolbox.com/flanges-bolts-dimensions-d_464.html | `93aa1d97aa0f7f58bdf05771ac53fee0a441cb1b9270cbb6776f0dd9b6f9fbab` |
| engineeringtoolbox | The Engineering ToolBox, 'ASME/ANSI B16.5 Flanges and Bolt Dimensions - Class 150 to 2500' (d_464) and 'Forged Steel Flanges - Stud Charts' (d_1015, classes 150-1500) | `etb-d1015.html` | https://www.engineeringtoolbox.com/forged-flanges-studs-d_1015.html | `10f6043facd16cc766a55d5224d7e58e4e854a4600650bf4af5ec04ce037b99b` |
| projectmaterials | Project Materials (blog.projectmaterials.com): 'Flange Bolt Chart' (classes 150-600 count, diameter, RF stud length; 900-2500 count x diameter for selected sizes), 'Stud Bolt Lengths for ASME B16.5 Flanges' (classes 150-600 RF, spiral wound gasket) and 'Stud Bolt Length Chart (B16.5)' (classes 150-2500) | `pm-boltchart.html` | https://blog.projectmaterials.com/quick-answers/gaskets-bolts/flange-bolt-chart/ | `b8cac5db34ad89b1d8be20d2903f6b4751908f9302d0046c71b31029f510166b` |
| projectmaterials | Project Materials (blog.projectmaterials.com): 'Flange Bolt Chart' (classes 150-600 count, diameter, RF stud length; 900-2500 count x diameter for selected sizes), 'Stud Bolt Lengths for ASME B16.5 Flanges' (classes 150-600 RF, spiral wound gasket) and 'Stud Bolt Length Chart (B16.5)' (classes 150-2500) | `pm-studlen.html` | https://blog.projectmaterials.com/quick-answers/flanges/stud-bolt-lengths-asme-b16-5/ | `d52482ad563c518143f8ede5dc307901ed59e6ecb2adc5e974e2a6ac71f818bf` |
| projectmaterials | Project Materials (blog.projectmaterials.com): 'Flange Bolt Chart' (classes 150-600 count, diameter, RF stud length; 900-2500 count x diameter for selected sizes), 'Stud Bolt Lengths for ASME B16.5 Flanges' (classes 150-600 RF, spiral wound gasket) and 'Stud Bolt Length Chart (B16.5)' (classes 150-2500) | `pm-studlenchart.html` | https://blog.projectmaterials.com/charts/stud-bolt-length-chart/ | `2b3c0001b8ce10b7642207cb14d6e8e74c50f4f82499793f2fa63eff8539ecef` |
| wermac | Werner Sölken, wermac.org 'Dimensions of Heavy Hex Nuts ASME B18.2.2 used with Stud Bolts ASME B16.5' | `wermac-nuts.html` | https://wermac.org/bolts/dimensions_heavy-hex-nuts_asme-B18-2-2_used-with-stud-bolts-asme-B16-5.html | `1631717e96654b429390a71a0df2d958ef4bd8596de9d157aded2f2c6d0259b9` |
| engineersedge | Engineers Edge, 'Heavy Hex Nut Size Table Chart per ASME B18.2.2' (with approximate weight per nut) | `ee-heavynut.html` | https://www.engineersedge.com/heavy_nut.htm | `a5aec1a5593aee2c9f980166895a0b3f103f1e416d2fb6a5ec5949c8d67efcd5` |
| amesweb | AMES Web, 'Heavy Hex Nut Dimensions Table' (ASME B18.2.2) | `ames-heavynut.html` | https://amesweb.info/Fasteners/Nut/Heavy-Hex-Nut-Sizes-Dimensions-Table.aspx | `97e1e59f6580f5ad5876df59eabdff0953fb9d416d42bb71a7983cd38b4addf7` |
