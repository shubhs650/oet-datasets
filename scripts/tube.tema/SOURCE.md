# tube.tema — provenance

`datasets/tube.tema.json` lists heat-exchanger tube OD and average wall for OD 1/2 in to 2 in and
Birmingham Wire Gauge (BWG) 8 to 22, the scope set in Tonnage `docs/DATASETS.md`. It is a **computed**
dataset: dimensions only, consumers compute mass and bore.

## Pipeline

```
python -I scripts/tube.tema/extract.py <sources-dir> scripts/tube.tema/input/observations.csv
python -I scripts/tube.tema/generate.py scripts/tube.tema/input/observations.csv \
    datasets/tube.tema.json verification/tube.tema.json scripts/tube.tema/REVIEW.md
python -I scripts/run_tests.py
```

`extract.py` reads the snapshots below (sha256-checked) and writes every gauge wall, tube-size label and
tube-ID chart entry it finds to `input/observations.csv` (committed). `generate.py` needs only that file.

## Rules (generate.py)

- BWG wall: kept when at least two gauge tables print it within 0.0005 in and agreeing tables outnumber
  dissenting ones. (Wikipedia's 'Birmingham gauge' table is a needle/Stubs table and is not used: it prints
  0.050 in for 18 where tube gauge tables print 0.049 in.)
- Tube OD: kept when at least two independent tube-size lists name it (USA Industries chart, wermac
  tubing table, TPS-Technitube stock list). 1-1/8 in appears only in one list and is left out.
- Every OD x BWG combination with a positive bore is emitted; mm = inch x 25.4 exactly.
- Second-source check: the USA Industries chart prints tube ID for each OD x BWG; OD - 2t must match it
  within 0.0015 in. `verification/tube.tema.json` carries those IDs.

## Sources (retrieved 2026-12-01)

| id | source | file | URL | sha256 |
| --- | --- | --- | --- | --- |
| engineeringtoolbox | The Engineering ToolBox, 'BWG - Birmingham Wire Gauge' (inch, mm) | `engineeringtoolbox-d508.html` | https://www.engineeringtoolbox.com/BWG-wire-gage-d_508.html | `640a02e6550401fb2dff84829937f1b1adc430c2371eb3877aa610994238b475` |
| neutrium | Neutrium, 'Birmingham Wire Gauge' (inch, mm) | `neutrium-bwg.html` | https://neutrium.net/articles/piping/birmingham-wire-gauge/ | `e24d989d4a2b35c5d4683a491209a1a746b456ebf711ff3fc3e87341b1395017` |
| wermac-bwg | wermac.org, 'BWG Gauges' (inch, mm) | `wermac-bwg.html` | https://wermac.org/pipes/birmingham_wire_gauge.html | `ed277d6955a3001cec832b1bb64e4ec4cf41d4a9d9db86a870828338eddc194c` |
| projectmaterials | Project Materials, 'BWG to MM Chart (Gauges 0-36)' | `projectmaterials-bwg-mm.html` | https://blog.projectmaterials.com/charts/bwg-to-mm-chart/ | `a6e3b1c3b5799f4e0d7ca71d8e0b34f2fc706f463c2887fb60cef8c7ef409655` |
| usaindustries | USA Industries, 'Nominal Tube Dimensions Chart (BWG)' (gauge walls; tube ID by OD x BWG) | `usaindustries-bwg-tube.html` | https://usaindustries.com/tube-plugs/bwg-tube-size-chart/ | `326768ccf3ddcffadb79c3345ceaa82c90797e1c0fe33f7e5faf3359e6a09fff` |
| wermac-tubing | wermac.org, 'Dimensions and weights of tubing' (tube OD list) | `wermac-tubing.html` | https://www.wermac.org/pipes/tubing_dims_weights.html | `38c7b8068a8b5011f60193567dfa4ebc2d73e3003127e67a60292f91448daf2d` |
| tps-technitube | TPS-Technitube Röhrenwerke, 'Heat Exchanger & Condenser Tubes ex Stock' PDF (stock tube ODs) | `tps-technitube-heat-exchanger.pdf` | https://www.tps-technitube.com/download/pdfs/EN_PP_TPS_Heat-Exchanger.pdf | `491a00d752cb4751b4607ed8296b109511b5c169a0a626f583bab5b3e573d205` |
