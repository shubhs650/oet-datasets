# section.us — provenance

`datasets/section.us.json` lists the nominal weight of American hot-rolled shapes (ASTM A6/A6M) in kg/m,
keyed by AISC Shapes Database labels: W, S, HP, C, MC and equal / unequal L. It is a **transcribed**
dataset (one `kgPerM` per designation, Tonnage `section` group).

Sources: the AISC Shapes Database v15.0 (read from the BSD-licensed `xsect` 1.1.2 wheel on PyPI, which
packages it as SQLite; aisc.org itself refuses automated downloads), ArcelorMittal's American sections
tables and Engineering ToolBox. A row is kept only where at least two agree.

## Pipeline

```
python -I scripts/section.us/extract.py <sources-dir> scripts/section.us/input/observations.csv
python -I scripts/section.us/generate.py scripts/section.us/input/observations.csv \
    datasets/section.us.json verification/section.us.json scripts/section.us/REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only the committed `input/observations.csv`. `extract.py` needs the files below.

## Extraction notes (extract.py)

- AISC: rows of type W, S, HP, C, MC, L from `aisc_imperial_15_0`; the float weight is printed back as
  published (335.0 -> '335').
- ArcelorMittal: the summary pages list imperial footweights per nominal depth (W 36 x 16 1/2 x 925 853
  ...); the metric list beside them is skipped. Angles are printed only in metric (L 102 x 102 x 12.7,
  kg/m); they are mapped to AISC labels through the AISC metric table, which shares row order with the
  imperial one (L102X102X12.7 -> L4X4X1/2). Their kg/m is compared with the lb/ft of the others.
- Engineering ToolBox: imperial tables; the equal-angle table's spanning header cell is dropped.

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

## Labels and value

AISC labels without spaces: `W8X31`, `S24X121`, `HP14X73`, `C15X50`, `MC18X58`, `L4X4X1/2`,
`L3-1/2X3X1/4`. `kgPerM` = kept lb/ft x 0.45359237 / 0.3048, rounded to 0.001 kg/m. For W/S/HP/C/MC the
label carries the weight, so the value checks against the label (tested).

## Known gaps

- AISC v16.0 (2023) shapes not in v15.0 and ArcelorMittal-only jumbo sizes (W14X1000, W36X925 ...) are
  left out as single-source. M shapes, WT/MT/ST, HSS and pipe are out of scope.

## Sources (retrieved 2026-12-01)

| id | precedence | source | file | URL | sha256 |
| --- | --- | --- | --- | --- | --- |
| aisc | 1 | AISC Shapes Database v15.0 (imperial and metric tables), as packaged in the xsect 1.1.2 wheel (BSD-3-Clause, xsect/data/xsect.sqlite tables aisc_imperial_15_0 / aisc_metric_15_0) | `xsect-1.1.2-py2.py3-none-any.whl` | https://files.pythonhosted.org/packages/3b/b5/27e4860db3ed29506764342c43fc8652554b7cf42a415f471b2b8a9e98f3/xsect-1.1.2-py2.py3-none-any.whl | `b4da8df9c43dbf08cb0254d7b47e8a120f84735d2fbf7bf9f934138a404cd506` |
| am | 2 | ArcelorMittal Europe - Long Products, 'Sections and Merchant Bars' sales programme, version 2026-3: American sections (ASTM A6/A6M) summary tables (imperial footweights) and angle tables (kg/m) | `am-sales-programme.pdf` | https://constructalia.arcelormittal.com/files/V2026_3_Sales%20programme_FR_EN_DE--123b7234b68e0b1b5576b03bb791a537.pdf | `95c65bce89084315f752aaa1b666c6109c0a7316a12297933725fd353c23c932` |
| etb | 3 | The Engineering ToolBox, 'American Wide Flange Steel Beams (imperial)', 'American Standard Beams', 'American Standard Steel Channels', 'Steel Angles - Equal Legs / Unequal Legs' (imperial) | `etb-w.html` | https://www.engineeringtoolbox.com/american-wide-flange-steel-beams-d_1319.html | `0ce6866ec128a209c52ca3b704f4081ff8495ab42ac465e69ca667e35e65b3e8` |
| etb | 3 | The Engineering ToolBox, 'American Wide Flange Steel Beams (imperial)', 'American Standard Beams', 'American Standard Steel Channels', 'Steel Angles - Equal Legs / Unequal Legs' (imperial) | `etb-s.html` | https://www.engineeringtoolbox.com/american-standard-beams-d_1320.html | `dfeda2236f58c5d2eb8e0b478851cae1b3b8d754e17609d64798e1dc5e844a52` |
| etb | 3 | The Engineering ToolBox, 'American Wide Flange Steel Beams (imperial)', 'American Standard Beams', 'American Standard Steel Channels', 'Steel Angles - Equal Legs / Unequal Legs' (imperial) | `etb-c.html` | https://www.engineeringtoolbox.com/american-standard-steel-channels-d_1321.html | `4c2645321b43baac1f450e5cd1501bfa9ddae96b43f542aeed5d31e27ee6bdfc` |
| etb | 3 | The Engineering ToolBox, 'American Wide Flange Steel Beams (imperial)', 'American Standard Beams', 'American Standard Steel Channels', 'Steel Angles - Equal Legs / Unequal Legs' (imperial) | `etb-l-equal.html` | https://www.engineeringtoolbox.com/steel-angles-d_1322.html | `0246636be1ed517874d85695eb20508a0a6a338f3903ade039a20d519ff3f8fa` |
| etb | 3 | The Engineering ToolBox, 'American Wide Flange Steel Beams (imperial)', 'American Standard Beams', 'American Standard Steel Channels', 'Steel Angles - Equal Legs / Unequal Legs' (imperial) | `etb-l-unequal.html` | https://www.engineeringtoolbox.com/steel-angles-unequal-legs-d_1323.html | `b85290857e4e2305295f3e23cb88d236c3486ec635692e30923f9accf3b7dc8b` |
