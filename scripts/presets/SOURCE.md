# presets and rules.supports — provenance

Ten datasets of approximate engineering defaults (`kind: "preset"`) for Tonnage builders, extracted by code
from public documents. Every value is editable per project and is labelled approximate in the dataset note.

| dataset | key | value column(s) | consumer |
| --- | --- | --- | --- |
| `preset.insulation` | material (`MINERAL WOOL WIRED MAT`, `CALCIUM SILICATE`, …) | `kgPerM3` | insulation layer density |
| `preset.cladding` | `ALUMINIUM <t> IN` | `kgPerM2`, `thicknessMm` | insulation layer `claddingKgPerM2` |
| `preset.fireproofing` | `CEMENTITIOUS`, `EPOXY INTUMESCENT` | `kgPerM3` | skirt fireproofing |
| `preset.packing` | `<PALL RING / RASCHIG RING / SADDLE> <mm> <METAL / PLASTIC / CERAMIC>` | `kgPerM3` | packing beds |
| `preset.demister` | `METAL MESH <kg/m3>` | `kgPerM3` | mesh pads (× pad thickness) |
| `preset.platform` | `BAR GRATING …` | `kgPerM2` | platform grating (framing not included) |
| `preset.handrail` | `PIPE RAILING 1-1/2 SCH 40` | `kgPerM` | platform handrail |
| `preset.trays` | `GENERIC` | `kgPerM2` | tray decks |
| `preset.otl-clearance` | `FIXED`, `U-TUBE` | `idBreakMm`, `clearanceSmallMm`, `clearanceLargeMm` | exchanger OTL |
| `rules.supports` | rule name (`SKIRT ANCHOR CHAIRS 1` …) | `odMaxMm`, `value`, `unit` | built-in skirt/saddle parts (M2 item 7) |

Aggregated presets also carry `<col>Lo`, `<col>Hi` (smallest/largest number any source printed), `nSources`,
`basis`, `sources` and `srcValue` (the matched source text). Ladder and cage kg/m are in `preset.ladder` (`scripts/preset.ladder/`). Not yet sourced: `preset.davit`,
`preset.dimple`, saddle/chair dimension tables, split-ring and pull-through OTL tables — see `REVIEW.md`.

## Pipeline

```
sources (snapshots, not committed)
  └─ extract.py   -> input/observations.csv    every captured number, its unit, bound and source text
  └─ generate.py  -> datasets/preset.*.json, datasets/rules.supports.json, REVIEW.md
                     (also reads scripts/pipe.b36/input/observations.csv for the handrail pipe mass)
```

```
python -I scripts/presets/extract.py <sources-dir> scripts/presets/input/observations.csv
python -I scripts/presets/generate.py scripts/presets/input/observations.csv datasets scripts/presets/REVIEW.md
PRESETS_SOURCES=<sources-dir> python -I scripts/run_tests.py     # without the variable the re-extract test is skipped
```

`generate.py` needs only committed files. `extract.py` needs the snapshots: download each URL below to the
listed file name; it refuses a file whose sha256 differs. Each source in `sources.json` lists its `extracts`:
a regular expression on the document text (PDF via pdfplumber, page numbers 1-based) and what each captured
number is. A pattern that stops matching fails loudly instead of silently dropping a value.

## Rules (generate.py)

- Value = median of the published nominal values for a key across all documents; a source that prints only a
  limit (`< 15 pcf`) counts as an upper limit, used only when no nominal value exists (conservative for
  weight). Unit conversions use exact definitions (lb, ft) and g = 9.80665 m/s².
- Derived presets show their arithmetic in `basis`: cladding = thickness × aluminium density; handrail =
  pipe kg/m × (2 rails + rail height / post spacing) with the minimum NPS and maximum post spacing of
  29 CFR 1910.23(e)(3)(ii) (2015) and schedule 40 assumed; OTL = 2 × (8 or 12 mm) by shell ID.
- `rules.supports` and `preset.otl-clearance` carry the maintainer-authored generic rules of Tonnage
  `docs/KERNEL.md` (§4, §6) at the pinned commit, so builders read them from one dataset with provenance.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| rockwool-prorox-wm960 | ROCKWOOL ProRox WM 960 wired mat, product data sheets (EN and ASTM editions) | `rockwool-prorox-wm960-en.pdf` | https://rti.rockwool.com/syssiteassets/tools--documentation/products-industrial/product-data-sheets/english/rw-ti-pds-prorox-wm-960-en-UM.pdf | `662ef4ffdae2008b0dce5c239244c64979d1bd7ce5f9db52cc036f7a23088f58` |
| rockwool-prorox-wm960 | ROCKWOOL ProRox WM 960 wired mat, product data sheets (EN and ASTM editions) | `rockwool-prorox-wm960-astm.pdf` | https://www.rti.ROCKWOOL.com/siteassets/tools--documentation/products-industrial/product-data-sheets/astm/rw-ti-pds-prorox-wm-960-astm.pdf | `d3bb78b74683a149b4aca395f36cd0c844c3a30d450e5d9758a504e9fd73deda` |
| rockwool-prorox-ps960 | ROCKWOOL ProRox PS 960 pipe sections, product data sheets (ASTM and EN editions) | `rockwool-prorox-ps960-astm.pdf` | https://rti.rockwool.com/siteassets/tools--documentation/products-industrial/product-data-sheets/astm/rw-ti-pds-prorox-ps-960-na-astm_en.pdf | `9ed7f1497ed076d3574be7e9b589b7bda2515696f03895e65c233e51e278c279` |
| rockwool-prorox-ps960 | ROCKWOOL ProRox PS 960 pipe sections, product data sheets (ASTM and EN editions) | `rockwool-prorox-ps960-en.pdf` | https://rti.rockwool.com/siteassets/tools--documentation/documentation/marine--offshore-global/datasheets/rw-ti-prorox-ps-960_wr-tech_en.pdf | `a4e96c88131fec1baa3235b7335ddefdfa5e64c1a2fb3a4c4186ccb21b0b940e` |
| jm-thermo-1200 | Johns Manville Thermo-1200 calcium silicate (ASTM C533 Type I), data sheet | `jm-thermo1200-ds.pdf` | https://JM.com/content/dam/jm/global/en/industrial-insulation/calcium-silicate/thermo-1200/JM_IND_Thermo-1200_DS.pdf | `07ab9f0ce012dbe24b6aa30e68ba4f3a6ea40bc88c80b9ee4b8ad1cd3ab65fe5` |
| jm-super-caltemp-1700 | Johns Manville Super Caltemp Gold 1700 calcium silicate (ASTM C533 Type II), technical data sheet (General Insulation copy) | `jm-super-caltemp-gold-1700.pdf` | https://www.generalinsulation.com/wp-content/uploads/2014/08/Super-Caltemp-Gold-1700-TDS.pdf | `5da8b2c7b757d749fd032c619c5523f298e826647793db913db763a12b27081b` |
| perlite-institute | Perlite Institute, 'Perlite Molded Insulation' data sheet (ASTM C610 properties) | `perlite-institute-molded.pdf` | https://www.perlite.org/wp-content/uploads/2023/12/Perlite-Molded-Insulation.pdf | `3ffdf52f1d3ee2d28d8c88db88f61500dfcccf8ac98cc4f43d03a2be9b334544` |
| foamglas-one | Owens Corning FOAMGLAS ONE cellular glass, product data sheet 10024264 | `foamglas-one-pds.pdf` | https://dcpd6wotaa0mb.cloudfront.net/mdms/dms/EIS/10024264/10024264-FOAMGLAS-ONE-PDS.pdf | `f3c98d55acca77d404faf68539c1ff6779b9c59158f3587981f1a091adeffef6` |
| jm-trymer | Johns Manville Trymer PIR 2000XP and 2500 polyisocyanurate, data sheets | `jm-trymer-2000xp.pdf` | https://www.jm.com/content/dam/jm/global/en/industrial-insulation/polyisocynurate/trymer-pir/JM_IND_TrymerPIR_2000XP_DS.pdf | `98c90d50c3d7f78893e4af98f1fa5684ddcd69f848e320a9dcf60d5544d29dbc` |
| jm-trymer | Johns Manville Trymer PIR 2000XP and 2500 polyisocyanurate, data sheets | `jm-trymer-2500.pdf` | https://www.jm.com/content/dam/jm/global/en/industrial-insulation/polyisocynurate/trymer-pir/JM_IND_TrymerPIR_2500_DS.pdf | `ae64ca25841bc63221260420b14124b2413f1411dfdc51d256c0218cc5ea298a` |
| jm-metal-jacketing | Johns Manville Metal Jacketing brochure (common aluminium jacketing thicknesses) | `jm-metal-jacketing.pdf` | https://www.jm.com/content/dam/jm/global/en/industrial-insulation/metal-jacketing/JM_IND_Metal_Jacketing_Brochure.pdf | `a94dc1afaad06dcca2c3ab590ecb7d93e316cfc6c70ebbcccff67f9cf25ff491` |
| wikipedia-aluminium | Wikipedia, 'Aluminium', revision 1388815225 (density of aluminium) | `wikipedia-aluminium.wikitext` | https://en.wikipedia.org/w/index.php?title=Aluminium&oldid=1388815225&action=raw | `7e980e7d0b384ef214344f40e88c6f489fa83c76482e2fe594da31662a6b7e47` |
| carboline-pyrocrete-241 | Carboline Pyrocrete 241 product page (cementitious fireproofing) | `carboline-pyrocrete-241.html` | https://www.carboline.com/products/product-details/Pyrocrete-241 | `1d6aee0d6a389768126c85851f808d8a07af8c6b28f1caef99e63e1d17cbeb41` |
| promat-fendolite-mii | Promat Cafco FENDOLITE MII technical data sheet (cementitious fireproofing) | `promat-fendolite-mii-tds.pdf` | https://media.promat.com/pd36219/original/560497577/promat_fendolite_mii_tds_en.pdf | `d3254c0cf009c0d5731e1ddde82791eb323da7f8780fd0c117bbe8ff150fe420` |
| akzonobel-chartek | International (AkzoNobel) Chartek 7 and Chartek 8E epoxy intumescent, product data sheets | `akzonobel-chartek-7.pdf` | https://international.brand.akzonobel.com/m/7c62ecdaa10cdf6b/original/Chartek_7_eng_usa | `31937567c59122b68facbea32663f278017df80c3994e33a51b1096b1033fb2d` |
| akzonobel-chartek | International (AkzoNobel) Chartek 7 and Chartek 8E epoxy intumescent, product data sheets | `akzonobel-chartek-8e.pdf` | https://international.brand.akzonobel.com/m/5f414cba52d0399/original/Chartek_8E_eng_A4_20230505.pdf | `1aba1ab9ca2839b6cb54157945b3051ab23cffb13cf8769e35b5321b0265c1b0` |
| koch-glitsch-random-packing | Koch-Glitsch Metal and Plastic Random Packing brochures (FLEXIRING Pall-type rings), Distillation & Absorption 2010 sponsor copies | `kg-metal-random-packing.pdf` | https://skoge.folk.ntnu.no/prost/proceedings/distillation10/DA2010%20Sponsor%20Information/Koch%20Glitsch/Packed_Tower/Random_Packing/Metal_RP.pdf | `41c33695e66ff4b01829e31f8bb6f1e0e7c35f4f491b71ce93b08ec531043f87` |
| koch-glitsch-random-packing | Koch-Glitsch Metal and Plastic Random Packing brochures (FLEXIRING Pall-type rings), Distillation & Absorption 2010 sponsor copies | `kg-plastic-random-packing.pdf` | https://skoge.folk.ntnu.no/prost/proceedings/distillation10/DA2010%20Sponsor%20Information/Koch%20Glitsch/Packed_Tower/Random_Packing/Plastic_RP.pdf | `4a8f52b9acbcc5b62a34eaec1e684de42a21960d3a97c3f4211fd3afceae1514` |
| raschig-mass-transfer | RASCHIG / Raschig-Jaeger 'Mass Transfer Products' catalogue (process data: weight kg/m3), Distillation & Absorption 2010 sponsor copy | `raschig-mass-transfer-products.pdf` | https://skoge.folk.ntnu.no/prost/proceedings/distillation10/DA2010%20Sponsor%20Information/RaschigJaeger/Info%20RASCHIG%20Mass%20Transfer%20Products-101.pdf | `e4301e68f9ba428dfed57067cb4d94112f037872499c2ac017fbaf8e79c1aace` |
| sulzer-knitmesh | Sulzer 'Gas/Liquid Separation Technology' brochure, Table B: standard KnitMesh mist eliminator types (metal designs) | `sulzer-gas-liquid-separation.pdf` | https://skoge.folk.ntnu.no/prost/proceedings/distillation10/DA2010%20Sponsor%20Information/Sulzer/Gas_Liquid_Separation_Technology_20090819.pdf | `283b41f5c563640e707ade31a02bca873611555364308dc193e2225dfbb5e81f` |
| mcnichols-gw | McNichols bar grating load table LT-SDW-GW-GW2-CS-GV (GW/GW-2 standard-duty welded, 19-W-4 and 19-W-2, carbon steel) | `mcnichols-gw-load-table.pdf` | https://assets.mcnichols.com/content/dam/mcnichols/resources/PDF/LT-SDW-GW-GW2-CS-GV.pdf | `80ba7f37bf8eb833fad743ef3a9f576d47b1679f2b45010032456a7d710a5d26` |
| preet-grating | Preet Grating, 'Steel Grating Theoretical Weight Chart' (metric welded bar grating, before galvanizing) | `preetgrating-weight-chart.html` | https://www.preetgrating.com/info/steel-grating-theoretical-weight-chart-intern-103412926.html | `5fae6436be59e33f3243ea58edfbd18c65b12d2c6fb64dd43bd01a833a9636c6` |
| cfr-1910-23-2015 | 29 CFR 1910.23 (2015 edition, govinfo): standard railing and pipe railing minimum sizes (US federal regulation, public domain) | `cfr-2015-29-1910-23.xml` | https://www.govinfo.gov/content/pkg/CFR-2015-title29-vol5/xml/CFR-2015-title29-vol5-sec1910-23.xml | `5357084ef289e5544399c83ee364855ebc04527ace957fab509e73cee48b7bba` |
| nptel-103103027 | NPTEL Chemical Engineering Design II (IIT, course 103103027), module 6 'Design of tall vessels', worked-example data | `nptel-103103027-mod6.pdf` | https://archive.nptel.ac.in/content/storage2/courses/103103027/pdf/mod6.pdf | `e1f7f08e18bd756cffae308bcc0af0093511f0542848e6703f340f34a6600747` |
| tonnage-kernel | Tonnage docs/KERNEL.md @ 7e1286d (maintainer-authored generic defaults: §4 supports, §6 OTL) | `tonnage-kernel.md` | https://github.com/shubhs650/oet-tonnage/blob/7e1286d3ac1be71693b51423b12e90e9e1483f16/docs/KERNEL.md | `8f1e706520977bb0dd543cd254e686b9d382961c3b0c5d51823f8b6f29d7a46c` |
