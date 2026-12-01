# pipe.b36 — provenance

`datasets/pipe.b36.json` lists pipe outside diameter and wall thickness by NPS and schedule designation
(ASME B36.10M carbon/alloy and B36.19M stainless designations). It is a **computed** dataset: it stores
dimensions only and consumers compute mass.

The standards themselves are not freely redistributable, so the values are extracted by code from six
public tables that reproduce them, and a row is kept only where at least two of those tables agree.

## Pipeline

```
sources (HTML snapshots, not committed)
  └─ extract.py   -> input/observations.csv   every cell each source prints (committed)
                     input/rejected.csv       cells refused as typos (committed)
  └─ generate.py  -> datasets/pipe.b36.json   consensus rows
                     verification/pipe.b36.json  second-source value for every row
                     REVIEW.md                cells left out, dissents, mass exceptions
```

```
python -I scripts/pipe.b36/extract.py <sources-dir> scripts/pipe.b36/input/observations.csv
python -I scripts/pipe.b36/generate.py scripts/pipe.b36/input/observations.csv \
    datasets/pipe.b36.json verification/pipe.b36.json scripts/pipe.b36/REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only the committed `input/` files. `extract.py` needs the source snapshots: download each
URL below into one folder under the listed file name (for example `curl -L -o <file> <url>`); `extract.py`
refuses a file whose sha256 differs from `sources.json`. Web pages change, so a fresh download may not
match; in that case record the new hash and re-run, and review the diff of `observations.csv`.

## Consensus rules (generate.py)

- Wall: a (NPS, schedule) cell is kept when at least two sources print the same wall within 0.0015 in
  (0.187 and 0.188 agree) and agreeing sources outnumber dissenting ones. When agreeing sources round
  differently, the majority's printed text wins, then source precedence.
- OD: the NPS's OD must also agree across at least two sources (within 0.003 in, which admits
  metric-rounded ODs such as 10.3 mm for 0.405 in).
- mm = printed inch value x 25.4 exactly (rounded to 0.0001 mm). `srcValue` keeps the printed inch text
  and names the agreeing sources.
- Kept rows carry `verifiedBy: "script:pipe-b36-crosscheck"` and `verifiedOn` = retrieval date.
- Published plain-end masses (wermac kg/m, tubingchina lb/ft, Engineering ToolBox kg/m) are compared with
  0.02466 (OD - t) t; exceptions are listed in REVIEW.md, they do not change the dimensions.

## Known gaps

- NPS 52 to 60 (and larger): only Wikipedia gives STD/XS/XXS designations there; wermac's B36.10 listing
  gives those walls without a designation. Left out pending a second source or the standard.
- Single-source designations (for example Sch 5 above NPS 12 and Sch 160/XXS below NPS 1/2 from wermac)
  are left out; see REVIEW.md.
- Historic sizes 4-1/2, 7, 9 and 11 are kept where two sources agree.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| wikipedia | Wikipedia, 'Nominal Pipe Size', revision 1372991752 (tables citing ASME B36.10M / B36.19M) | `wikipedia-nps.html` | https://en.wikipedia.org/w/index.php?title=Nominal_Pipe_Size&oldid=1372991752 | `e18db1d34f60cc1f739ff3b919aeea2047b2da1ea661ee9edafafc6a1ddb1644` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-a.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-a.html | `9e6bd18563062eae4e957c8007a37a18859399746ddc74dea351287ec5f7914a` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-b.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-b.html | `63f08b0255e13428120496225a0b6d4d58c44921962b430d1bbb0b35a61481bc` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-c.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-c.html | `ecf0fa73878abbb8a5dbfd54aff37df4d23fd0fffdd140b6341ef518f32e0987` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-d.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-d.html | `471273147e895d32df52ef6c66a51259de4c96da0b6864fa251d861eda047af1` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-e.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-e.html | `70d84f13bf5137c459669cef62fa0d78980ec9f5abceba3df1d9af618870fcf4` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-f.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-f.html | `443d74484edb93c6ad0e16bbba5b6af2414b04c7c3a87fd0cde01f05a50b7bf7` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-g.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-g.html | `3f54ba62a9c2b871ce999b38d3d09eda881bb88646c5bc7a5771dea548badaa0` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-h.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-h.html | `11567a9851105ea138b887e680753a20532a19a7d305ce3889931c168456e70a` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-i.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-i.html | `c560dbbf71c8c5d966b7b644dfc15b4d6451ce949587f48a0e21ed564a23271a` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-j.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-j.html | `ec17415627e070a0a15f367f3ce60874f860327b88ecf57f870bdad721104d29` |
| wermac | Werner Sölken, wermac.org 'Dimensions of pipes according to ASME B36.10' parts a-k (NPS 1/8-80: identification, schedule, OD, wall, lb/ft and kg/m) | `wermac-b36.10-part-k.html` | https://www.wermac.org/pipes/dim_b36.10_pipes_part-k.html | `992a51217c2e813c4b0f47500b2e105bdc4c21ea30cc71996951327ba146103c` |
| engineersedge | Engineers Edge, 'Standard Pipe Schedules Pipe Sizes Chart Table Data' | `engineersedge.html` | https://engineersedge.com/pipe_schedules.htm | `c7995b1b1684905a761c249a054a5cd1e34c4aef8240079f6231023b35b3c16f` |
| engineeringtoolbox-wall | The Engineering ToolBox, 'Pipes - Nominal Wall Thickness' (inch, schedules 10-160, STD, XS, XXS) | `engineeringtoolbox-d1337.html` | https://www.engineeringtoolbox.com/nominal-wall-thickness-pipe-d_1337.html | `dec3d52fd7290b448615a09ae4095b8446c633877d064c79e7627f877d21f9a0` |
| tubingchina | Zhejiang Guanyu (tubingchina.com), 'ANSI Standard Steel Pipe Chart ASME B36.10 ASME B36.19' (OD, wall, lb/ft) | `tubingchina.html` | https://tubingchina.com/ansi-standard-pipe-chart-schdule.htm | `a246bd9c98cba2f382a31e4c9ccfc64a6b92e0cb2ffee015095030de349cb590` |
| engineeringtoolbox-metric | The Engineering ToolBox, 'ASME/ANSI B36.10/19 - Carbon, Alloy and Stainless Steel Pipes - Dimensions - Metric Units' (mm, kg/m) | `engineeringtoolbox-d42.html` | https://www.engineeringtoolbox.com/asme-steel-pipes-sizes-d_42.html | `d03a911d0507e5c7a39c3887d50ce93ea6196c57424365c3fe7bf7969a07fd6d` |
