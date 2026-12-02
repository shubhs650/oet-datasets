# preset.ladder — provenance

`datasets/preset.ladder.json` 1.0.0 (`kind: "preset"`): steel fixed ladder and safety cage mass per metre of
height, for Tonnage's platform ladders (`Ladder.kgPerM`, `cageKgPerM`) and the tank access builder (M6).

| key | kgPerM | feeds |
| --- | --- | --- |
| `STEEL FIXED LADDER` | two side rails + rungs | `kgPerM` |
| `STEEL LADDER CAGE` | cage per metre of caged height | `cageKgPerM` |

Columns: key, kgPerM, kgPerMLo, kgPerMHi, nSources, basis (every estimate and its arithmetic), sources,
srcValue.

## Sources (retrieved 2026-12-01)

| id | document | url | sha256 |
| --- | --- | --- | --- |
| `cotterman` | Cotterman fixed steel ladders, Series F and M, and Series C welded steel cages, flier FL-223 (1/23): model numbers and shipping weights, 3–49 ft ladders with and without cage, 7'6"–27'6" cages | https://cdn.shopify.com/s/files/1/0276/2529/1862/files/Steel_Fixed_Ladder_Flier.pdf | `1551ad5cbda7420b81515c32cc751e2dbd818cc996a2067b3656ac73d8d1aeb6` |
| `triarc` | Tri-Arc (Ballymore) fixed steel ladders specification sheet: side rail 2-1/2 × 3/8 in flat bar, 3/4 in rungs at 12 in, 18 in width | https://www.webstaurantstore.com/documents/specsheets/fixed-steel-ladders.pdf | `9f77e8c5db320fb561aef84e4151bac755ff58a7daaa99f69166319e1564fa87` |
| `triarc` | WebstaurantStore product pages for Tri-Arc WLFS0104-Y … WLFS0120-Y (no cage) and WLFC1111-Y … WLFC1130-Y (with cage): shipping weight and top step height (37 pages; URL and sha256 of each in `sources.json`) | https://www.webstaurantstore.com/ | see `sources.json` |
| `ufgs-05-51-33` | UFGS 05 51 33 Metal Ladders (US DoD Unified Facilities Guide Specifications): 65 × 10 mm (2-1/2 × 3/8 in) flat stringers, 20 mm (3/4 in) rod rungs, rungs at most 14 in apart; US government work | https://www.wbdg.org/FFC/DOD/UFGS/UFGS%2005%2051%2033.pdf | `945d062e31018413baa08b50c635621d4331bf78eeaaca322b56dfe08f230a37` |

Snapshots are not redistributed. Product pages change (price, stock), so a fresh download will not match
the sha256: keep the snapshot set, or refresh `sources.json` and `input/observations.csv` together.

## Pipeline

```
python -I scripts/preset.ladder/extract.py <sources-dir> scripts/preset.ladder/input/observations.csv
python -I scripts/preset.ladder/generate.py scripts/preset.ladder/input/observations.csv datasets scripts/preset.ladder/REVIEW.md
LADDER_SOURCES=<sources-dir> python -I scripts/run_tests.py   # without the variable the re-extract test is skipped
```

`extract.py` captures every catalogue row (length, shipping weight) and member size; `generate.py` does
the arithmetic (see its docstring): least-squares slopes of shipping weight against length per catalogue
series, cage = slope with cage − slope without, and a member-size calculation (Tri-Arc sizes, which
UFGS 05 51 33 must match) with carbon steel density from `datasets/materials.json`. Value = median of the
estimates; the spread is in `kgPerMLo`/`kgPerMHi` and REVIEW.md.

## Searched and not used

- 29 CFR 1910.27 (2015) and 1910.23 (2016): rung size and spacing only; rail and cage sizes are in figures.
- IS 803:1976 §7.7: stair and platform geometry, no member sizes (used in `rules.tank` instead).
- LA County Waterworks standard plan W-24 (tank spiral stairway): a material list without quantities or
  which item is the stringer, so no stair kg/m can be computed from its text.
- Heartland Engineered Products stairways: straight IBC stairs by tread count (not a tank spiral stair).

**Spiral stair kg/m has no public source.** No catalogue or standard found prints a tank spiral stair mass
per metre. `rules.tank` gives its geometry (800 mm width, 250 mm grating treads, 200 mm rise, 50° max,
750–850 mm rail height) so a builder can weigh treads from `preset.platform` and rails from
`preset.handrail`; the stringer section is the user's.
