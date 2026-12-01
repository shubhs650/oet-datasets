# materials — provenance

`datasets/materials.json` is the built-in material library Tonnage needs (PRD §14, ADR-0014): the families with
their default density and the specs of each family with product form, and a density where the family has
none. It is a **transcribed** dataset; every row carries `srcValue` and is cross-checked by script
(`verifiedBy: script:materials-crosscheck`).

## Pipeline

```
python -I scripts/materials/extract.py <sources-dir> scripts/materials/input/observations.csv
python -I scripts/materials/generate.py scripts/materials/input/observations.csv \
    scripts/materials/input/naming.csv scripts/materials/input/checks.csv \
    datasets/materials.json verification/materials.json scripts/materials/REVIEW.md
python -I scripts/run_tests.py
```

`extract.py` reads the snapshots below (sha256-checked; needs `pdfplumber` for the PDFs) and writes every
family, spec, ASTM title and density it finds to `input/observations.csv` (committed). `generate.py` needs only
the three committed input tables.

## What comes from where

| Field | Source | Check |
| --- | --- | --- |
| families, spec designations, default family density | Tonnage `docs/PRD.md` §14 table, parsed by `prd.py` | family density must agree with a second source: within 1.5 % of a printed value, or inside a printed range |
| spec product form | the form the PRD prints; else the first product word of the ASTM title (`Plate`, `Forgings`/`Forged`, `Pipe`, `Tubes`/`Tubing`, `Bolting`/`Nuts`, `Fittings`, `Castings`) | where both exist they must agree (all 45 ASTM-titled spec rows agree) |
| density of nickel and copper alloys (PRD gives only a range) | the maker's datasheet with the highest precedence (Special Metals, then CDA) | another maker or table within 1.5 % |
| cast iron 7200 | PRD's second value in '7850 / 7200' | Engineering ToolBox cast iron range |

`input/naming.csv` holds Tonnage's own choices and no physical value: family ids and datasheet aliases, the
two ids of IS 2062 (section keeps the bare id of the reference catalogue), which PRD value a row takes, how
the ambiguous cell 'Admiralty brass, 90/10 Cu-Ni tubes' is read, and that nickel alloys get one spec per vessel
form (plate, forging, pipe, tube) because the PRD says 'SB specs by form' without naming them.
`input/checks.csv` says which printed density checks which row (Engineering ToolBox 'Steel' checks the carbon,
LTCS, Cr-Mo and cast-steel families; Outokumpu grades by ASTM type and UNS; maker datasheets by alloy).
Outokumpu's grade table prints 316Ti with UNS S32100 (a typo for S31635), so its rows are keyed by ASTM type
and UNS together.

ASME SA/SB specifications adopt the ASTM A/B specification of the same number; the ASTM title is used for the
form. `REVIEW.md` lists what the PRD names but the parser leaves out, and densities outside the PRD's family
range (Incoloy 800 7940 and 90/10 Cu-Ni 8940 are outside the PRD's 8100–8900 and 8500–8900; both makers agree).

## Sources (retrieved 2026-12-01)

| id | subject | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| tonnage-prd |  | `oet-tonnage-PRD-0edcd63.md` | https://raw.githubusercontent.com/shubhs650/oet-tonnage/0edcd63d9aeb361a618182f26180f0ff4237a15a/docs/PRD.md | `bb63c55c5e4f05cf7e620e30fd6042e0e344cfaa756981177d2980d23e3216ee` |
| astm | A105 | `astm-search-A105.html` | https://store.astm.org/catalogsearch/result/?q=A105 | `55d9d882f33306646e8c8e3964fd975598a593c46c257c327cb1c8109a8df7b6` |
| astm | A106 | `astm-search-A106.html` | https://store.astm.org/catalogsearch/result/?q=A106%2FA106M | `f2056df955b60103ead49062c9e6732c5e8e558d72fd4fa550ff93d5a3b92728` |
| astm | A179 | `astm-search-A179.html` | https://store.astm.org/catalogsearch/result/?q=A179 | `9351a5210157a403aba8a9fe48fd03dc4dd724bd8c63da0347835c84dedf0863` |
| astm | A182 | `astm-search-A182.html` | https://store.astm.org/catalogsearch/result/?q=A182 | `1e32497ac6a4e98bc9ea1ab50f0e5e32acdf2669e9cb04b2635fe8075aba3387` |
| astm | A193 | `astm-search-A193.html` | https://store.astm.org/catalogsearch/result/?q=A193 | `2c103cf43fa54bf7a60c2def54afbcf42a55ff1f61c0ded9b3a26dbaa0cdbf41` |
| astm | A194 | `astm-search-A194.html` | https://store.astm.org/catalogsearch/result/?q=A194 | `347474f5ae7d52e0dcb9a32f0808d5c7ca54bbe9b910b5307af08b5d31580d8f` |
| astm | A213 | `astm-search-A213.html` | https://store.astm.org/catalogsearch/result/?q=A213 | `48169a71f12d7e69bc4982f256a194bdbc6fd1221033d43b49334286f0279965` |
| astm | A216 | `astm-search-A216.html` | https://store.astm.org/catalogsearch/result/?q=A216 | `4d7ef44165a42b0ccc371553511341e93a7c1cdc5a4a45cb3657242a62ca9f78` |
| astm | A234 | `astm-search-A234.html` | https://store.astm.org/catalogsearch/result/?q=A234 | `c7a041e38a390a08f11cb520a9a481f13f486083596c5e41e9f832ca153707ea` |
| astm | A240 | `astm-search-A240.html` | https://store.astm.org/catalogsearch/result/?q=A240 | `8a0b2f6645b87bfb9d85f1576a7f14dea38482307e123fe86e2752de0748cbe1` |
| astm | A312 | `astm-search-A312.html` | https://store.astm.org/catalogsearch/result/?q=A312 | `008200310c52855eb788524fe88ee053b58ea827bbf85d9b98067903167c0a8d` |
| astm | A320 | `astm-search-A320.html` | https://store.astm.org/catalogsearch/result/?q=A320 | `a40d6545e4100899ee3fe9946f99c125d6c43284b9c5a6a0a13a2ee707ad23a3` |
| astm | A333 | `astm-search-A333.html` | https://store.astm.org/catalogsearch/result/?q=A333 | `a63487457fa9d2af7ea23a198f3ff0364bf8c15b546dfe43d03a0c1fd48f3a0d` |
| astm | A334 | `astm-search-A334.html` | https://store.astm.org/catalogsearch/result/?q=A334 | `7a277a4f3f297224b85ba8e094f9f003e4064dcdd02b598814177dfbee20527a` |
| astm | A335 | `astm-search-A335.html` | https://store.astm.org/catalogsearch/result/?q=A335 | `8a59bdbfbdfa5b0462c30f0e4aed2f0777bf9bdd81bef330cf57ed70fc84b826` |
| astm | A350 | `astm-search-A350.html` | https://store.astm.org/catalogsearch/result/?q=A350 | `c5fa79b1d6eb50aa55fa5f04897e5d9f7e9f89d892eacdb3cf88f3fc7116f98e` |
| astm | A387 | `astm-search-A387.html` | https://store.astm.org/catalogsearch/result/?q=A387 | `fc818e5f267554301fbb5eea3c96c8d558e6f491ffe2ed5748721ff3a1e0141a` |
| astm | A516 | `astm-search-A516.html` | https://store.astm.org/catalogsearch/result/?q=A516 | `a4791031d130d79eef1045803eb95f9222786da3377098469041e299d4b823ba` |
| astm | A789 | `astm-search-A789.html` | https://store.astm.org/catalogsearch/result/?q=A789 | `e575f7129eb478be2fd70035fd9b33ca0363038b14dab644cb9aa1626ec452ad` |
| astm | A790 | `astm-search-A790.html` | https://store.astm.org/catalogsearch/result/?q=A790 | `6b03a8b3d274da63ee34bc4cdcba69f99680edb7aecf66de16da856e607f7664` |
| astm | B209 | `astm-search-B209.html` | https://store.astm.org/catalogsearch/result/?q=B209 | `8043bf012756422347bec311ba2affdb1ecb0e422286aeb20d0d1693d4e51f9c` |
| astm | B265 | `astm-search-B265.html` | https://store.astm.org/catalogsearch/result/?q=B265 | `65e453f213ab41641ccc57310bb5bcd740f0651353b482c925d4969dc8183448` |
| astm | B338 | `astm-search-B338.html` | https://store.astm.org/catalogsearch/result/?q=B338 | `d20e487e1d3c55d72feabd9755e2b5e56804e3f0c4639cccc1624d75f6f79182` |
| specialmetals | Monel 400 | `specialmetals-monel-alloy-400.pdf` | https://www.specialmetals.com/documents/technical-bulletins/monel-alloy-400.pdf | `9a45cb0fac627d7d242bd8222cbcd8f0ed4abfcc53fe2c211c39da95580350d8` |
| specialmetals | Inconel 600 | `specialmetals-inconel-alloy-600.pdf` | https://www.specialmetals.com/documents/technical-bulletins/inconel/inconel-alloy-600.pdf | `89a3ba65b26b817dfc8a92875a4848af73ccecc31b98c0ca15140cea7fe8fde8` |
| specialmetals | Inconel 625 | `specialmetals-inconel-alloy-625.pdf` | https://www.specialmetals.com/documents/technical-bulletins/inconel/inconel-alloy-625.pdf | `f5379cccfe1fe760ebdc20e3f590e709e5acd1c0063d212d4ae5fd6568496d98` |
| specialmetals | Incoloy 800 | `specialmetals-incoloy-alloy-800.pdf` | https://www.specialmetals.com/documents/technical-bulletins/incoloy/incoloy-alloy-800.pdf | `a98e5340f4ed84f359e7c475589f25f39e01d04ea7c99fa17b9f7a243cc0e702` |
| specialmetals | Incoloy 825 | `specialmetals-incoloy-alloy-825.pdf` | https://www.specialmetals.com/documents/technical-bulletins/incoloy/incoloy-alloy-825.pdf | `5e6a4554c68580b6b25ae4a34130cb3f51a8b546b84568fb058c6eb9157e3470` |
| specialmetals | Hastelloy C-276 | `specialmetals-inconel-alloy-c-276.pdf` | https://www.specialmetals.com/documents/technical-bulletins/inconel/inconel-alloy-c-276.pdf | `c6a6188917eda1a1991e109e4983544e2f11f19c284a74a4ae9a53a859cc7060` |
| copper-org | Admiralty brass C44300 | `copper-org-C44300.html` | https://alloys.copper.org/alloy/C44300 | `eab6abd884da08c163b8b205d1e611d58dda1ced0637685d3cc1ef93749869c5` |
| copper-org | 90/10 Cu-Ni C70600 | `copper-org-C70600.html` | https://alloys.copper.org/alloy/C70600 | `e6bb880a117e300fe8bf13cecda6ac8eab2a0521eb17531c58a65e318791e465` |
| vdm | Monel 400 | `vdm-alloy-400.pdf` | https://www.vdm-metals.com/fileadmin/user_upload/Downloads/Data_Sheets/Data_Sheet_VDM_Alloy_400.pdf | `e1562929a73d69b5b8c43f17ec1fb6979685a4e5a1a7321b4f66163213cd2bbc` |
| vdm | Inconel 625 | `vdm-alloy-625.pdf` | https://www.vdm-metals.com/fileadmin/user_upload/Downloads/Data_Sheets/Data_Sheet_VDM_Alloy_625.pdf | `b31725ba042d31435ceefea782e541213abb00d260a0d4f14d8331e93967ecb4` |
| vdm | Incoloy 800 | `vdm-alloy-800.pdf` | https://www.vdm-metals.com/fileadmin/user_upload/Downloads/Data_Sheets/Data_Sheet_VDM_Alloy_800.pdf | `539f92cab7dc3f2fd722eebb16c0216ac3ea66ffea69fcbc1f19afd32707e361` |
| vdm | Incoloy 825 | `vdm-alloy-825.pdf` | https://www.vdm-metals.com/fileadmin/user_upload/Downloads/Data_Sheets/Data_Sheet_VDM_Alloy_825.pdf | `f01985be425696fef46df1939540091437c0ffee862db83b4261ee09b594e466` |
| vdm | Hastelloy C-276 | `vdm-alloy-C-276.pdf` | https://www.vdm-metals.com/fileadmin/user_upload/Downloads/Data_Sheets/Data_Sheet_VDM_Alloy_C-276.pdf | `c18e335129d59c6c9ece4e09f0d7fa5e5c12831611ef1928c82cff6577baee1a` |
| rolledalloys | Inconel 600 | `rolledalloys-600-datasheet.pdf` | https://www.rolledalloys.com/wp-content/uploads/2022/07/600_nickel-datasheet-rolled-alloys.pdf | `88a1816258536ac9206bf4a5057860fea50792115cb126268db91d2ea666dc8c` |
| rolledalloys | 2205 S32205 | `rolledalloys-2205-databook.pdf` | https://www.rolledalloys.com/wp-content/uploads/2205-Duplex-Stainless-Steel-DataBook-Rolled-Alloys-US.pdf | `b630bba121a03d9ddcdfe52dc5c95430055f2df6fe5d18bfcf670b9f03a9cece` |
| outokumpu |  | `outokumpu-steel-grades-properties-global-standards.pdf` | https://www.outokumpu.com/-/media/from-sharepoint/documents/product/outokumpu-steel-grades-properties-global-standards.pdf | `d01a1b7d4b92eb29da4d49e22631bafce77aacedcbe50d6c3978842c74043f31` |
| engineeringtoolbox |  | `engineeringtoolbox-d50.html` | https://www.engineeringtoolbox.com/metal-alloys-densities-d_50.html | `6bd68fd0eb1a492627d34fd868d2619638d7c7a1d91454ea921ed976579ae091` |
