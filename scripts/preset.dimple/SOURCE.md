# preset.dimple — provenance

`datasets/preset.dimple.json` 1.0.0 (`kind: "preset"`): dimple and inflated vessel jacket sheet thickness by
gauge, for Tonnage's vessel jackets (`VesselBody.jackets`, kind `dimple`).

No jacket maker found publishes a dimple jacket mass per m². They do publish the sheet gauge they make
jackets from, so this preset stores **dimensions only** (the sheet thickness) and Tonnage weighs the jacket as
covered area × thickness × the jacket material density.

| key | process | feeds |
| --- | --- | --- |
| `DIMPLE JACKET 16 GA`, `14 GA`, `12 GA` | stamped / plug-welded dimple sheet | jacket sheet thickness |
| `INFLATED JACKET 20 GA`, `18 GA` | laser / resistance welded, inflated | jacket sheet thickness |

Columns: key, process, gauge, tMm (median reading), tMmLo, tMmHi, offeredBy (jacket makers offering the
gauge), standardBy (makers calling it their standard), nSources (publishers with a thickness reading), basis
(every reading), sources, srcValue (the printed text), verifiedBy (`script:preset.dimple` when the readings of
at least two publishers lie within 8 % of the median; nobody has checked these rows by hand).

## Sources (retrieved 2026-12-02)

| id | document | url | sha256 |
| --- | --- | --- | --- |
| `mueller` | Paul Mueller Company, Temp-Plate brochure: p. 13 materials, metal thicknesses (gauge and mm) for double embossed, single embossed and dimpled type; p. 5 double-embossed weight chart (14 gauge) | https://www.paulmueller.com/hubfs/Textiles/Downloads/Paul-Mueller-Company-Temp-Plate-Brochure.pdf | `e2987d62e408bee7b7c375175b620767e21e42ac1edb3124d9960e8ad27f44ed` |
| `mueller` | Paul Mueller Company, 'Stamped Dimple Jacket Heat Transfer Surface' page: 'Material Thickness: 14 gauge or 12 gauge' | https://en.paulmueller.com/tank-components/heat-transfer-surfaces/stamped-dimple-jacket-heat-transfer-surface/ | `9eab1ccbe59898ee19bced2917cdc96df3f8828b5e0e768e41a991d433718f11` |
| `dci` | DCI, Inc. technical data sheet X-7258-0 'Heat Transfer Surface Designs': plug welded dimple 16 ga (standard) or 14 ga; laser welded inflated 18 or 20 ga (standard) | https://www.dciinc.com/wp-content/uploads/2018/12/X-7258-0_DCI_Heat_Transfer_Design_TDS.pdf | `d68600bdd7b564cc69a58040acedd898acb56d5467ee8bca8eb6f9e8c6390228` |
| `holloway` | Holloway America, 'Dimple Heat Transfer Shells': 14 and 12 gauge | https://www.hollowayamerica.com/tank-components/dimple-heat-transfer-surfaces/ | `71c353f6f02fe2338bbc91177486909b71bee8cf35b99a7247abbbc3a726fa5b` |
| `deltat` | Delta T Thermal Solutions, PLATECOIL Advantages Guide: standard gauge 16/14/12 in inches | https://deltatthermal.com/wp-content/uploads/2023/05/PLATECOIL-Advantages-Guide-3.pdf | `c5ccf17317b72525f49b86d845f566edc9e26e063c48e8fb8050de1bf7a9fc17` |
| `wikipedia` | Wikipedia 'Sheet metal', 'Standard sheet metal gauges' table: Manufacturers' Standard Gauge for sheet steel and stainless steel, gauges 10–20 (CC BY-SA 4.0) | https://en.wikipedia.org/wiki/Sheet_metal | `7cc5ac66e009ac781f4b32aa6848c17155dff79d967a4909494cad378c6dea50` |

Snapshots are not redistributed. Web pages change, so a fresh download may not match the sha256: keep the
snapshot set, or refresh `sources.json` and `input/observations.csv` together.

## Pipeline

```
python -I scripts/preset.dimple/extract.py <sources-dir> scripts/preset.dimple/input/observations.csv
python -I scripts/preset.dimple/generate.py scripts/preset.dimple/input/observations.csv datasets scripts/preset.dimple/REVIEW.md
DIMPLE_SOURCES=<sources-dir> python -I scripts/run_tests.py   # without the variable the re-extract test is skipped
```

`extract.py` captures every gauge offer, every printed gauge thickness and the Mueller panel weight chart;
`generate.py` keeps a (process, gauge) that at least two of the three jacket makers offer, takes the median of
the gauge's thickness readings, and cross-checks the flat-sheet assumption against Mueller's embossed panel
weights (REVIEW.md; the embossing adds 0–13 % there, which Tonnage does not add).

## Searched and not used

- Mueller Temp-Plate clamp-on sections flier: no gauge or weight table.
- Pillow-plate makers' pages (made-in-china listings, HTT, ZCS): no mass per m² or gauge table for jackets.
- Scribd / docslide copies of 'Jacketed vessel design': third-party uploads of copyrighted material.
