# stress.sec2d-small — provenance

`datasets/stress.sec2d-small.json` is the small built-in table of ASME Section VIII Division 1 maximum allowable
stress S (Section II Part D) for Tonnage's preliminary thickness helper (PRD §15, M7). It is **transcribed** and
**single-source**: each row comes from one vendor table and no second public source prints the same spec at the
same temperature (see oet-datasets #9). The maintainer chose this on 2026-12-01; each source table was then
checked by the maintainer (`SAMPLE.md`, recorded in `input/verified.csv`, PR #17), which gives its rows `verifiedBy`.

## Pipeline

```
python -I scripts/stress.sec2d-small/extract.py <sources-dir> scripts/stress.sec2d-small/input/observations.csv
python -I scripts/stress.sec2d-small/generate.py scripts/stress.sec2d-small/input/observations.csv \
    datasets/stress.sec2d-small.json scripts/stress.sec2d-small/REVIEW.md scripts/stress.sec2d-small/SAMPLE.md
python -I scripts/run_tests.py
```

## Sources (retrieved 2026-12-01)

- Outokumpu Table 9 'Max. design stress for pressure equipment, MPa', column 'ASME VIII-1 (II D)' at RT, 100,
  200 and 400 °C, for hot-rolled plate; grades selected by UNS (304, 304L, 316, 316L, 321, 347, S31803, S32750);
  the spec name uses the ASTM type from the brochure's grade table.
- metalspiping.com per-spec pages, first table only (Section VIII-1; the titanium page's second table is
  Section VIII-2), ksi at metal temperature not exceeding the printed °F.
- Not used: Engineers Edge (pre-1999 values, design factor 4), Alleima (ASME B31.3 table), Scribd/pdfcoffee
  copies of Table 1A (pirated).

| id | spec | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| outokumpu | SA-240 | `outokumpu-steel-grades-properties-global-standards.pdf` | https://www.outokumpu.com/-/media/from-sharepoint/documents/product/outokumpu-steel-grades-properties-global-standards.pdf | `d01a1b7d4b92eb29da4d49e22631bafce77aacedcbe50d6c3978842c74043f31` |
| metalspiping | SA-516 Gr.55 | `metalspiping-applicability-allowable-stress-of-astm-a516-gr-55.html` | http://www.metalspiping.com/applicability-allowable-stress-of-astm-a516-gr-55.html | `f1f61b33f290da6dd2ad667cd4b0f540df3bf9b888cd85fb5f1146b04ed02bdc` |
| metalspiping | SA-516 Gr.60 | `metalspiping-applicability-allowable-stress-of-astm-a516-gr-60.html` | http://www.metalspiping.com/applicability-allowable-stress-of-astm-a516-gr-60.html | `c047033e9075bc6c718d3e131ce55498faa15a5133f1d710e1e6841c34c4bf1d` |
| metalspiping | SA-516 Gr.65 | `metalspiping-applicability-allowable-stress-of-astm-a516-gr-65.html` | http://www.metalspiping.com/applicability-allowable-stress-of-astm-a516-gr-65.html | `70619aca0628e0a06e377d04e12d82ceef7efe2ec26b0b83820c8bcf5b98ba3d` |
| metalspiping | SA-516 Gr.70 | `metalspiping-applicability-allowable-stress-of-astm-a516-gr-70.html` | http://www.metalspiping.com/applicability-allowable-stress-of-astm-a516-gr-70.html | `10eae201800f962b5cce12e244ff7b6b1360dc837b705bd9ecf358f76725237e` |
| metalspiping | SB-265 Gr.2 | `metalspiping-applicability-allowable-stress-of-titanium-gr-2-plates.html` | http://www.metalspiping.com/applicability-allowable-stress-of-titanium-gr-2-plates.html | `c59a4cb957bd4c6cfa0223d64123c1c1c44ff778cac6c1b445f2004e9c3b8b1a` |
