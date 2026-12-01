# fitting.b169 — provenance

`datasets/fitting.b169.json` lists approximate weights of ASME B16.9 butt-weld fittings by kind, NPS and
schedule designation, as vendors publish them. It is a **transcribed** dataset (weights, not dimensions):
every row carries `srcValue` and is cross-checked by script against a second source.

| kind | fitting |
| --- | --- |
| `elbow90` | 90 deg long-radius elbow |
| `elbow45` | 45 deg long-radius elbow |
| `tee` | straight (equal) tee |
| `cap` | cap |
| `returnBend` | 180 deg long-radius return |

The kinds are Tonnage's `FittingKind` names (docs/DATA-MODEL.md). Reducers and reducing tees are not
included: the Tonnage fitting key is `kind|nps|schedule`, which has no second size.

## Pipeline

```
sources (HTML snapshots, not committed)
  └─ extract.py   -> input/observations.csv        every weight cell each source prints (committed)
  └─ generate.py  -> datasets/fitting.b169.json     consensus rows
                     verification/fitting.b169.json second-source weight per row
                     REVIEW.md                      cells left out, sanity failures, dissents
```

```
python -I scripts/fitting.b169/extract.py <sources-dir> scripts/fitting.b169/input/observations.csv
python -I scripts/fitting.b169/generate.py scripts/fitting.b169/input/observations.csv \
    datasets/fitting.b169.json verification/fitting.b169.json scripts/fitting.b169/REVIEW.md
python -I scripts/run_tests.py
```

Both scripts also read `datasets/pipe.b36.json`: extract.py checks each printed NPS against the OD the
source prints (and repairs Project Materials' run-together '11/4' = 1-1/4 only where the OD confirms it);
generate.py uses its walls for designation aliasing (below).

## Consensus rules (generate.py)

- Weights in lb are converted exactly (x 0.45359237). Two weights agree when they differ by at most
  7.5 % of the larger plus half of each source's printed resolution (vendor weights are approximate and
  differ by a few %; Tonnage DATASETS.md notes +/- 5 % for catalogue weights).
- A weight is kept when the largest set of pairwise-agreeing sources has at least two members and
  outnumbers the dissenters. The kept value is the highest-precedence agreeing source's printed weight
  (Texas Flange first: the PRD's catalogue family and the finest printed resolution).
- Designations with the same pipe wall: where pipe.b36 gives two designations the same wall at an NPS
  (STD = Sch 40 up to NPS 10, XS = Sch 80 up to NPS 8), a source's weight for one counts for the other when
  that source prints none for it, marked `source(STD)` in srcValue. A row is never built from such evidence
  alone: at least one agreeing source prints the designation itself.
- Sanity: within a kind and schedule, mass must not fall as NPS grows; a 45 deg elbow must be lighter than
  the 90 deg; XS heavier than STD. Rows breaking this are left out and listed in REVIEW.md.
- Kept rows carry `verifiedBy: "script:fitting-b169-crosscheck"` and `verifiedOn` = retrieval date. The PR
  lists a 5 % sample for the maintainer to check against the sources (`needs-human`).

## Sources looked at and not used

- kalpatarupiping.com 'Steel Pipe Elbow': weight columns shift by one schedule for NPS 8 and above.
- adcoforgefittings.com 90 deg elbow table: a copy of the Project Materials table (same typos).
- piping-designer.com metric (mm) datasheets: weights inconsistent with the same site's inch datasheets.

## Known gaps

- Sch 160 (Texas Flange only) and most XXS rows; Sch 10S/20 (no usable second source); NPS above 24 except
  where Texas Flange and CNK agree. See REVIEW.md.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| texasflange | Texas Flange, butt-weld fitting pages (ASME B16.9): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; schedules STD, XS, 40, 80, 160, XXS; approximate weight lb | `tf-elbow-long-radius.html` | https://texasflange.com/butt-weld-fittings/elbow-long-radius/ | `fc51cce1770ffc9612424b9607e2ba002717daa9e1f42162242f224f5b589fe4` |
| texasflange | Texas Flange, butt-weld fitting pages (ASME B16.9): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; schedules STD, XS, 40, 80, 160, XXS; approximate weight lb | `tf-elbow-45-long-radius.html` | https://texasflange.com/butt-weld-fittings/elbow-45-long-radius/ | `4a409edba812ca83bd0cb2f577fc3137afc4e97382cec005de3231fa6ce10795` |
| texasflange | Texas Flange, butt-weld fitting pages (ASME B16.9): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; schedules STD, XS, 40, 80, 160, XXS; approximate weight lb | `tf-tee-straight.html` | https://texasflange.com/butt-weld-fittings/tee-straight/ | `f3e1d5a6c9cecccd5d22e978c2996a2e9d937cda9ce0e47071c2f804961cad67` |
| texasflange | Texas Flange, butt-weld fitting pages (ASME B16.9): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; schedules STD, XS, 40, 80, 160, XXS; approximate weight lb | `tf-cap.html` | https://texasflange.com/butt-weld-fittings/cap/ | `47b4e2e5c06ff4760274c1f9e8480af79d30db7b12568ce977f60dd56762b7c3` |
| texasflange | Texas Flange, butt-weld fitting pages (ASME B16.9): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; schedules STD, XS, 40, 80, 160, XXS; approximate weight lb | `tf-return-bend-180-long-radius.html` | https://texasflange.com/butt-weld-fittings/return-bend-180-long-radius/ | `53d67ceb625a234758fb153cbc38ba190945821c4d72913eabb8ce99810b199d` |
| cnk | CNK Pipe Fitting, 'ASME B16.9 90 Degree Elbow Dimension and Weight Chart' (LR elbows, STD and XS, lb and kg) | `cnk-elbow90.html` | https://cnkpipefitting.com/asme-b16-9-90-degree-elbow-weight-list-how-to-calculate-the-weight-for-a-90deg-eblow/ | `ff3e73e33003747ba2ea6afb0ffaccaaa862d7dffd49277654a842d6b2ae3662` |
| projectmaterials | Project Materials, 'BW Pipe Fittings Sizes (ASME B16.9)' (45/90 deg LR elbows, tee, cap; STD and XS; kg) | `pm-b169.html` | https://blog.projectmaterials.com/pipe-fittings/buttweld-fittings/asme-b16-9-bw-fittings-sizes/ | `bd09e4cb58889174d433205de81ff35e6cc32c11b38950ab7df8b0187bd4ae48` |
| pipingdesigner | Piping Designer, buttweld fitting datasheets, ANSI WCS (in): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; STD, XS, XXS; approximate weight lb | `pd-675-elbow-90-degree-long-radius-buttweld-ansi-wcs.html` | https://piping-designer.com/index.php/datasheets/fitting-datasheets/buttweld-fitting-datasheets/675-elbow-90-degree-long-radius-buttweld-ansi-wcs | `36e9b9a8b650559295c9b8d977f2e309a12ae2ad328f3e0b71cb6a43447dae60` |
| pipingdesigner | Piping Designer, buttweld fitting datasheets, ANSI WCS (in): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; STD, XS, XXS; approximate weight lb | `pd-672-elbow-45-degree-long-radius-buttweld-ansi-wcs.html` | https://piping-designer.com/index.php/datasheets/fitting-datasheets/buttweld-fitting-datasheets/672-elbow-45-degree-long-radius-buttweld-ansi-wcs | `2c5528e57e626739d149b021d1b0f9b34d24d3f6efc790eb734b06c3857036ec` |
| pipingdesigner | Piping Designer, buttweld fitting datasheets, ANSI WCS (in): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; STD, XS, XXS; approximate weight lb | `pd-709-tee-straight-buttweld-ansi-wcs-in-mm.html` | https://piping-designer.com/index.php/datasheets/fitting-datasheets/buttweld-fitting-datasheets/709-tee-straight-buttweld-ansi-wcs-in-mm | `ab3cedc7af6125619402ce8a7917cd8bbe330cef60c2118b1f82ec9c04009a6b` |
| pipingdesigner | Piping Designer, buttweld fitting datasheets, ANSI WCS (in): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; STD, XS, XXS; approximate weight lb | `pd-374-cap-buttweld-ansi-wcs-in.html` | https://piping-designer.com/index.php/datasheets/fitting-datasheets/buttweld-fitting-datasheets/374-cap-buttweld-ansi-wcs-in | `8c56060d77d874be0573fb2e2b29243b9522fb22684b10543abad89f84a25538` |
| pipingdesigner | Piping Designer, buttweld fitting datasheets, ANSI WCS (in): 90 deg LR elbow, 45 deg LR elbow, straight tee, cap, 180 deg LR return; STD, XS, XXS; approximate weight lb | `pd-701-return-180-degree-long-radius-buttweld-ansi-wcs-in.html` | https://piping-designer.com/index.php/datasheets/fitting-datasheets/buttweld-fitting-datasheets/701-return-180-degree-long-radius-buttweld-ansi-wcs-in | `f5384a8f383cf41d7a484236a1914852a40ab359137aaeae3ebf13087727c31e` |
