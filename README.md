This is a personal desk study on public information and a hypothetical site, not a real project or design.

# datacenter-build-pm

A reproducible walk through the owner-side lifecycle of a hypothetical 20 MW (IT) AI computing data centre in China: needs and feasibility, design review, schedule and investment control, acceptance and post-evaluation. Inputs are real public data wherever such data exists; the weekly construction ledger is synthetic because real ledgers are confidential, and it is labelled as such everywhere.

| Lifecycle step | What the repo does | Where |
|---|---|---|
| Needs and feasibility | energy model tested against published PUE, city comparison on real weather, policy check, NPV / IRR / payback, tornado, Monte Carlo, breakevens | `scripts/validate_google.py`, `scripts/run_feasibility.py` |
| Design review record | checklist encoded as rules, single-point-of-failure search on a one-line topology, base and deliberately flawed design | `scripts/run_review.py` |
| Ledger, schedule, investment control | WBS, CPM, resource histogram, schedule risk, earned value, CSV ledger, bilingual weekly report | `scripts/run_control.py` |
| Change control | change matrix of simulated events, days added to the finish date, two ways to win days back, plan export for project software | `scripts/run_change_impact.py`, `change_control/` |
| Acceptance and post-evaluation | commissioning checklist, integrated-systems-test desk check, post-evaluation report | `scripts/run_review.py`, `scripts/run_posteval.py` |

## Headline results

| Result | Value | Source file |
|---|---|---|
| Energy model error on held-out Google campuses (mean absolute error of quarterly PUE) | 0.024 on 53 campus-quarters at campuses never used for fitting; 0.013 on 32 later quarters of the fitted campuses. Predicting one constant gives 0.029 and 0.017 | `results/validation.json` |
| Design PUE at the selected site (Zhongwei (Ningxia), 2024 weather) | 1.132 against the national hub-node limit of 1.2 | `results/feasibility.json` |
| Chiller-free hours of the chilled-water loop at the selected site | 5,629 of 8,784 hours | `results/feasibility.json` |
| Feasibility at benchmark inputs | NPV -12.2 RMB million, IRR 6.7 %, breakeven utilisation 76.8 %, probability of negative NPV 34.8 % | `results/feasibility.json` |
| Schedule | 82 activities; baseline 479 days, P50 499, P80 507 | `results/schedule.json` |
| Change matrix (simulated events) | 12 events: 6 absorbed, 6 move the finish date; the three largest add 14.8 to 34.3 days | `results/change_impact.json` |
| Design review | 14 rules; base design fails 0, flawed design fails 14 | `results/review.json` |
| Earned value at week 42 (synthetic ledger) | SPI 0.95, CPI 0.98, EAC 617.0 against BAC 605.9 RMB million | `results/control.json` |
| Post-evaluation | cost 2.1 % and 39 days over plan (synthetic); modelled first-year PUE 1.223 at the planned move-in and 1.327 in a slow move-in stress case, both above the 1.2 limit that the full-load design value 1.132 meets | `results/posteval.json` |

The feasibility result is not flattering and is reported as computed: at the benchmark rent and the median benchmark capex the project earns slightly less than the assumed discount rate.

Main limits: the energy model beats a constant only narrowly. Electricity tariffs are assumed, one rent is used for every city, and with one tariff everywhere the same rule picks Horinger / Hohhot (Inner Mongolia) instead, by a very small margin (section A3). 12 of the 14 review rules are my own assumptions, because the national design code could not be opened from an official source. The single-point-of-failure rules test connection only: losing a generator bus in a utility outage would leave too little capacity (section B). The construction ledger is synthetic.

## What is real, what is calibrated, what is synthetic

| Input | Status | Source |
|---|---|---|
| Hourly weather for the candidate cities and the validation campuses | **Real** - NOAA GHCNh station observations, 40 station-years, 91.3 % of hours observed, the rest gap-filled and flagged | `data/raw_manifest.json` (hash of every raw file), `scripts/fetch_weather.py` |
| Per-campus quarterly PUE used for validation | **Real** - 117 campus-quarters of PUE published by Google | `data/derived/google_pue_quarterly.csv` (figures only) |
| Policy PUE limits and utilisation floor | **Real** - quoted from the official text | benchmark rows P1 to P3 (P4 to P6 are context from news reports on government sites) |
| Capex per MW, rent, utilisation, move-in period, construction period | **Real or derived from real** - operator filings, government approvals, public tenders | `config/benchmarks.csv` (31 sourced rows, 4 derived rows) |
| Plant behaviour of the validation archetype (approach offset, chiller efficiency, proportional overhead) | **Calibrated** to the published PUE of the calibration campuses | `results/validation.json` |
| Activity durations | **Calibrated** - one scale factor so the CPM finish equals the median public construction period | `results/schedule.json` |
| Rack mix, redundancy, temperatures, loss coefficients, capex split by system, tariffs, discount rate, draw factor, review limits, IST pass criteria | **Assumption** - labelled one by one | `config/assumptions.json` |
| Weekly progress, cost, inspection lots, issue log | **Synthetic** - seeded generator, because real construction ledgers are confidential | `src/dcpm/progress.py`, `ledger/` |
| Change and delay events, added days, recovery rates | **Synthetic and assumption** - written by the author | `config/change_events.json` |
| Utilisation in the post-evaluation | **Stress case built from real benchmarks**, not observed | `results/posteval.json` |

## A. Needs and feasibility

### A1. Does the energy model reproduce real PUE?

Before using the model on Chinese cities it was run on 15 Google campuses with real hourly weather from the nearest GHCNh station, quarter by quarter for 2024Q1-2025Q4. Three plant parameters were fitted on 8 campuses using only their first year (32 points); the second year of those campuses and all quarters of 7 other campuses were held out. The split and the objective were written down in `scripts/validate_google.py` before the hold-out sets were scored; the script and the scores entered the repository in the same commit, so its history cannot prove that order.

| Split | Points | Model MAE | Mean error | Worst point | Uncalibrated model MAE | Constant baseline MAE | Same-quarter-last-year MAE |
|---|---|---|---|---|---|---|---|
| Calibration | 32 | 0.0121 | 0.0000 | 0.030 (Council Bluffs, Iowa 2024Q3) | 0.0438 | 0.0172 | n/a |
| Temporal hold-out | 32 | 0.0126 | 0.0030 | 0.031 (Council Bluffs, Iowa 2025Q3) | 0.0460 | 0.0167 | 0.0056 |
| Spatial hold-out | 53 | 0.0236 | -0.0148 | 0.138 (Lenoir, North Carolina 2024Q3) | 0.0413 | 0.0287 | n/a |

![Model against published PUE](figures/validation_scatter.png)

Where the model fails, stated plainly:

- **It barely beats a constant.** On the spatial hold-out the model's error is 0.0236 against 0.0287 for predicting one fleet-wide number. Published PUE is rounded to 0.01, and campus-specific design differences that the model cannot see are larger than the weather signal.
- **It is worse than last year's value for a known campus.** On the temporal hold-out, repeating the same quarter of the previous year gives 0.0056; the model gives 0.0126.
- **It under-predicts the summer rise.** Mean seasonal swing across campuses is 0.041 in the published data and 0.011 in the model; the spatial hold-out error by quarter is 0.001, -0.022, -0.038, -0.001.
- **Worst held-out campus:** Storey County, Nevada (mean absolute error 0.057, mean error -0.057). Campuses flagged by the failure rule (mean absolute error above 0.02 or absolute mean error above 0.015): Inzai, Japan; Lenoir, North Carolina; Mayes County, Oklahoma; St. Ghislain, Belgium; Storey County, Nevada. One of them published a single quarter far above its other quarters, which no weather model can follow.
- **The chiller efficiency is weakly identified.** Any value between 0.375 and 0.8 is within five percent of the best fit, and the upper value is the edge of the search grid.
- **One expected failure did not happen.** Hamina is cooled with sea water, which the model does not represent, yet its error is small. In a cold climate the model simply predicts a flat PUE near the fitted constant, so that agreement is not evidence of skill.

What is carried over to the Chinese design is therefore modest: the fitted chiller efficiency (0.575) and, more importantly, an error band - the spatial hold-out mean absolute error of 0.024 is added to the design PUE before it is compared with a policy limit, and the hold-out root-mean-square error is one bar of the tornado. The fitted approach offset describes Google's plants, not the hypothetical design, and is not applied to it.

Supporting checks: the wet-bulb solver agrees with NOAA's own derived wet bulb to a mean absolute difference of 0.15 K over 214,397 observed hours, and the bin method differs from an hour-by-hour run by at most 0.0002 PUE (`results/weather.json`).

### A2. Hypothetical design (all assumptions)

300 direct-liquid-cooled racks at 40 kW and 1,000 air-cooled racks at 8 kW (12 MW and 8 MW, 8,000 standard racks at the conversion used in the public approvals). Power: two utility feeders, two independent UPS systems each sized for the IT load, generators and chillers with one spare unit. Chilled water 18.0 / 26.0 deg C for the air-cooled halls with tower free cooling; facility water 32.0 / 40.0 deg C for the liquid loop with dry coolers, evaporative assist and trim chillers. The air-rack density follows the public approvals (benchmark rows C1, C2, C4, C5 and C7); the liquid-rack density is my assumption.

### A3. Candidate cities on real weather

| City | Hub-node cluster | Weather station | Hours observed | Chiller-free h | Chiller-only h | Liquid-loop trim-chiller h | Design PUE | Operating PUE | Policy limit | Tariff RMB/kWh (assumed) | NPV RMB m | Breakeven rent RMB/kW-month |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Zhongwei (Ningxia) | yes | ZHONGNING | 28 % | 5,629 | 244 | 0 | 1.132 | 1.144 | 1.2 (pass) | 0.36 | -12.2 | 781 |
| Horinger / Hohhot (Inner Mongolia) | yes | BAITA (Hohhot airport) | 99 % | 6,212 | 122 | 0 | 1.129 | 1.142 | 1.2 (pass) | 0.38 | -29.2 | 794 |
| Gui'an / Guiyang (Guizhou) | yes | LONGDONGBAO (Guiyang airport) | 99 % | 3,490 | 2,018 | 0 | 1.145 | 1.158 | 1.2 (pass) | 0.45 | -97.4 | 845 |
| Shaoguan (Guangdong) | yes | SHAOGUAN | 32 % | 2,067 | 4,441 | 247 | 1.165 | 1.178 | 1.2 (pass) | 0.62 | -260.3 | 967 |
| Guangzhou (Guangdong) | no | BAIYUN INTL (Guangzhou airport) | 99 % | 1,469 | 5,225 | 736 | 1.172 | 1.185 | 1.25 (pass) | 0.68 | -319.3 | 1,012 |

Economiser thresholds follow from the design temperatures: the chilled-water loop needs no chiller below a wet bulb of 12.5 deg C and no free cooling is possible above 20.5 deg C; the liquid loop runs on dry coolers below a dry bulb of 24.0 deg C and needs trim chillers above a wet bulb of 27.0 deg C. Stations with a low share of observed hours report every three hours; the hours in between are interpolated.

![City comparison](figures/city_pue.png)

Policy check. The limits are quoted from 《数据中心绿色低碳发展专项行动计划》 (发改环资〔2024〕970号, 国家发展改革委 工业和信息化部 国家能源局 国家数据局, dated 2024-07-03, [official attachment](https://www.gov.cn/zhengce/zhengceku/202407/P020240724272072479001.pdf), retrieved 2026-11-15): new large and hyperscale data centre PUE (by end-2025): 1.25; national hub-node data centre project PUE (not above): 1.2. Every candidate passes at its full-load design PUE including the error band; part load in the first years is worse (section D). For context, approved design PUE ceilings in the benchmark table range from 1.147 to 1.248, and two operators report fleet operating PUE of 1.23 and 1.24; the modelled design values sit below the operator averages, as a new liquid-cooled design in a cool dry climate should, but they are model outputs, not measurements.

Selection rule (fixed in the script): hub-node cluster (P2), PUE verdict pass incl. hold-out MAE band, lowest breakeven rent. Result: **Zhongwei (Ningxia)**. The ranking is driven by the assumed tariffs and by one rent for all cities; neither is verified per city. With the selected city's tariff of 0.36 RMB/kWh applied to every hub city, the breakeven rent is 780.9 here and 780.3 RMB per kW-month in Horinger / Hohhot (Inner Mongolia), so the rule would pick the latter.

### A4. Investment, returns and risk at the selected site

- Capex 30.3 RMB million per MW of IT (low 20.4, high 36.0): three values derived from public disclosures (rows V4, C8, G6), total 605.9 RMB million.
- Rent 772 RMB per kW-month with power bundled, derived from a listed operator's colocation revenue and utilised capacity (row G7).
- Steady utilisation 75.5 % (low 70.1 %, high 90 %), move-in over 18 months (rows G1, V2, R1, G2).

| System | Share (assumed) | Low | Base | High |
|---|---|---|---|---|
| civil structure | 20 % | 81.8 | 121.2 | 144.1 |
| power | 36 % | 147.2 | 218.1 | 259.4 |
| cooling | 24 % | 98.1 | 145.4 | 172.9 |
| fire | 4 % | 16.4 | 24.2 | 28.8 |
| bms low voltage | 5 % | 20.4 | 30.3 | 36.0 |
| fit out | 6 % | 24.5 | 36.4 | 43.2 |
| owner and contingency | 5 % | 20.4 | 30.3 | 36.0 |

Result: NPV -12.2 RMB million, IRR 6.7 %, static payback 11.0 years from the start of construction. NPV is zero at a steady utilisation of 76.8 % or a rent of 781 RMB per kW-month (1.2 % above the benchmark). Seeded Monte Carlo (10,000 trials, seed 20261115): P10 -91.4, P50 41.9, P90 186.6 RMB million, probability of a negative NPV 34.8 %. The median is above the base case because two benchmark ranges are skewed in the project's favour, capex towards low values and utilisation towards high ones (first and third rows of the tornado table).

| Tornado input (first / second value) | NPV at first value | NPV at second value | Swing |
|---|---|---|---|
| Capex per MW (benchmarks V4 / G6) | 195.5 | -133.0 | 328.4 |
| Rent (G7 x 0.85 / 1.15) | -166.3 | 141.9 | 308.2 |
| Steady utilisation (V2 / R1) | -63.5 | 125.5 | 189.0 |
| Tariff (x 0.8 / 1.2) | 52.1 | -76.4 | 128.5 |
| Draw factor (0.7 / 0.9) | 26.5 | -51.0 | 77.6 |
| Discount rate (8 % / 6 %) | -48.2 | 28.8 | 77.0 |
| Fixed opex (x 1.2 / 0.8) | -45.4 | 21.1 | 66.5 |
| Move-in months (G2: 24 / 12) | -31.3 | 7.3 | 38.6 |
| PUE error (+/- hold-out RMSE) | -23.1 | -1.3 | 21.8 |

![Tornado](figures/tornado.png)

### A5. Benchmark table

Every row was opened and the figure read from the source; derived rows give their formula. Retrieval date for all rows: 2026-11-15. Full detail with page references: `config/benchmarks.csv`.

| Id | Project or entity | Metric | Value | Source | Used for |
|---|---|---|---|---|---|
| P1 | national target | new large and hyperscale data centre PUE (by end-2025) | 1.25 ratio | [国家发展改革委 工业和信息化部 国家能源局 国家数据局](https://www.gov.cn/zhengce/zhengceku/202407/P020240724272072479001.pdf), 2024-07-03 | PUE limit for non-hub sites |
| P2 | national target | national hub-node data centre project PUE (not above) | 1.2 ratio | [国家发展改革委 工业和信息化部 国家能源局 国家数据局](https://www.gov.cn/zhengce/zhengceku/202407/P020240724272072479001.pdf), 2024-07-03 | PUE limit for hub-node sites |
| P3 | national target | overall rack utilisation (上架率) not below (by end-2025) | 60 % | [国家发展改革委 工业和信息化部 国家能源局 国家数据局](https://www.gov.cn/zhengce/zhengceku/202407/P020240724272072479001.pdf), 2024-07-03 | utilisation floor check |
| P4 | hub clusters | 10 national data-centre clusters incl. 韶关/中卫/和林格尔/贵安 | 10 clusters | [中国政府网](https://www.gov.cn/zhengce/2022-02/17/content_5674406.htm), 2022-02-17 | hub-node status of candidate cities |
| P5 | 韶关集群 (2022 reply) | cluster PUE within | 1.25 ratio | [国家发展改革委网站](https://www.ndrc.gov.cn/xwdt/ztzl/ygadwqjs1/202203/t20220319_1319604.html), 2022-03-19 | context (superseded by P2 for new projects) |
| P6 | 韶关集群 (2022 reply) | average rack utilisation not below | 65 % | [国家发展改革委网站](https://www.ndrc.gov.cn/xwdt/ztzl/ygadwqjs1/202203/t20220319_1319604.html), 2022-03-19 | context (not used in a check) |
| G1 | GDS Holdings | utilisation of area in service 2023/2024/2025 | 73.9/73.8/75.5 % | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | steady-state utilisation (base 75.5 %) |
| G2 | GDS Holdings | typical committed move-in period | 12-24 months | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | utilisation ramp (base 18 months) |
| G3 | GDS Holdings | net floor area in service end-2024 / end-2025 | 613583/668283 sqm | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | input to derived G6 and G7 |
| G4 | GDS Holdings | capital expenditure 2025 (continuing operations) | 4610.6 RMB million | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | input to derived G6 |
| G5 | GDS Holdings | average power density (in service and under construction) | 2.34 kW/sqm | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | input to derived G6 and G7 |
| G6 | GDS Holdings | capex per MW of IT added in 2025 | 36.0 RMB million per MW | derived: G4 / ((G3 2025 - G3 2024) x G5) | capex high end |
| G7 | GDS Holdings | colocation revenue per utilised kW per month 2025 | 772 RMB per kW-month | derived: G8 / (mean utilised area 2024-2025 x G5 x 12) | benchmark rent (bundled power) |
| G8 | GDS Holdings | colocation net revenue 2025 | 10373.4 RMB million | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | input to derived G7 |
| G9 | GDS Holdings | average PUE of post-2020 self-developed DCs at >=30 % IT utilisation | 1.23 ratio | [GDS Holdings](https://www.sec.gov/Archives/edgar/data/1526125/000110465926051006/gds-20251231x20f.htm), 2026-04-29 | PUE plausibility |
| V1 | VNET Group | capacity in service / utilisation end-2024 | 486 / 72.6 MW / % | [VNET Group](https://www.sec.gov/Archives/edgar/data/1508475/000141057825000905/vnet-20241231x20f.htm), 2025-04-25 | utilisation range; input to V4 |
| V2 | VNET Group | capacity in service / utilisation end-2025 | 889 / 70.1 MW / % | [VNET Group](https://www.sec.gov/Archives/edgar/data/1508475/000110465926044361/vnet-20251231x20f.htm), 2026-04-16 | utilisation low end (70.1 %); input to V4 |
| V3 | VNET Group | capital expenditure 2025 (broad definition) | 8240.0 RMB million | [VNET Group](https://www.sec.gov/Archives/edgar/data/1508475/000110465926044361/vnet-20251231x20f.htm), 2026-04-16 | input to V4 |
| V4 | VNET Group | capex per MW of wholesale capacity added in 2025 | 20.4 RMB million per MW | derived: V3 / (V2 MW - V1 MW) | capex low end |
| V5 | VNET Group | typical time to build a data centre with cabinets and equipment | 9-18 months | [VNET Group](https://www.sec.gov/Archives/edgar/data/1508475/000110465926044361/vnet-20251231x20f.htm), 2026-04-16 | schedule calibration (midpoint 13.5 months) |
| V6 | VNET Group | annual average PUE of stabilised data centres 2025 | 1.24 ratio | [VNET Group](https://www.sec.gov/Archives/edgar/data/1508475/000110465926044361/vnet-20251231x20f.htm), 2026-04-16 | PUE plausibility |
| R1 | 润泽科技 Runze | mature data-centre rack utilisation (上架率) end-2024 | >90 % | [润泽科技](http://static.cninfo.com.cn/finalpage/2025-04-24/1223249829.PDF), 2025-04-24 | utilisation high end (90 %) |
| R2 | 润泽科技 Runze | liquid-cooled building PUE about / delivered DCs actual PUE below | 1.15 / 1.3 ratio | [润泽科技](http://static.cninfo.com.cn/finalpage/2025-04-24/1223249829.PDF), 2025-04-24 | PUE plausibility |
| C1 | 中国移动粤港澳（韶关）数据中心项目 | racks (7 kW air + 25 kW liquid) / PUE not above | 5551 x 7 kW + 32 x 25 kW / 1.248 racks / ratio | [广东省能源局](https://drc.gd.gov.cn/gdsnyj/gkmlpt/content/4/4223/post_4223106.html), 2023-07-21 | rack density and design-PUE plausibility |
| C2 | 中国电信粤港澳大湾区一体化数据中心项目 | racks / PUE not above | 5132 x 6 kW + 1723 x 8 kW / 1.2472 racks / ratio | [广东省能源局](https://drc.gd.gov.cn/gdsnyj/gkmlpt/content/4/4139/post_4139410.html), 2023-03-23 | rack density and design-PUE plausibility |
| C3 | 中国联通粤港澳大湾区枢纽数据中心集群项目（II） | PUE not above | 1.237 ratio | [广东省能源局](https://drc.gd.gov.cn/gdsnyj/gkmlpt/content/4/4661/post_4661483.html), 2025-01-26 | design-PUE plausibility |
| C4 | 深圳电信松岗云数据中心迁建项目 | racks / PUE not above | 1250 x 10 kW / 1.24 racks / ratio | [广东省能源局](https://drc.gd.gov.cn/gdsnyj/gkmlpt/content/4/4067/post_4067448.html), 2022-12-16 | rack density and design-PUE plausibility |
| C5 | 上海临港国际云数据中心园区新建工程 (and other 2023 list rows) | standard racks / rack design total power | 3000 / 18 racks / MW | [上海市经济和信息化委员会](https://www.sheitc.sh.gov.cn/cmsres/2b/2b32f9304d1e4d84bdeeccc464dfe6e9/b9a9951b18d2d67615f6b7ce2ca5ea2b.pdf), 2023-05-15 | air-cooled rack density (6 kW per rack) |
| C6 | 2021 batch of new data centres | start within / in operation within | 6 / 24 months from notice | [上海市经济和信息化委员会](https://www.sheitc.sh.gov.cn/cmsres/d1/d1366be1116a4d29bcfe5d1d61c5c9c1/1fbe77feff4d6b3933226929625e8896.pdf), 2021-07-22 | schedule calibration (24 - 6 = 18 months) |
| C7 | 中交（中卫）云数据中心项目 | total investment (3 phases) / cabinets / calculated PUE | 38 / 15680 x 8 kW / <1.2 RMB 100 million / racks / ratio | [中卫市人民政府](https://www.nxzw.gov.cn/zwgk/zfxxgkml/zdxmjs/zdxm/202412/t20241209_4753323.html), 2024-12-09 | capex per MW (derived C8); rack density |
| C8 | 中交（中卫）云数据中心项目 | investment per MW of rack power | 30.3 RMB million per MW | derived: C7 3800 / (15680 x 8 kW / 1000) | capex base (median of V4/C8/G6) |
| T1 | 中国移动京津冀（北京）国际信息港6号地数据中心项目 | contract estimate / planned construction period | 58028.71 / 691 RMB 10k / calendar days | [北京市公共资源交易服务平台](https://ggzyfw.beijing.gov.cn/cmsbj/u/cms/cn.gov.bjggzyfw.www/202607/9813975616858.pdf), 2026-07-09 | schedule calibration |
| T2 | 中国农业银行北京数据中心二期 | investment estimate / planned construction period | 100000 / 365 RMB 10k / calendar days | [北京市公共资源交易服务平台](https://ggzyfw.beijing.gov.cn/jyxxggjtbyqs/20230323/3983505.html), 2023-03-23 | schedule calibration |
| T3 | 中国建筑林河数据中心建设项目 (retrofit) | contract estimate / construction period | 13000 / 238 RMB 10k / calendar days | [北京市公共资源交易服务平台](https://ggzyfw.beijing.gov.cn/cmsbj/u/cms/cn.gov.bjggzyfw.www/202504/1886665081999.pdf), 2025-04-23 | not used (retrofit of an existing building) |
| B1 | 中恩云计算数据中心项目（四期） | PUE not above | 1.147 ratio | [北京市发展和改革委员会](https://fgw.beijing.gov.cn/fzggzl/yfxz/xzxk_sgs/202312/t20231204_3489853.htm), 2023-12-04 | design-PUE plausibility (lowest in sample) |

## B. Design review record

14 rules; 2 rest on verified official text, 12 on the project's own design basis and are labelled as assumptions (the clause text of the national design code could not be opened from an official source, see `docs/sources.md`). The base design passes all rules; the flawed design fails 14. Each rule is also failed on its own by a single-fault variant of the base design (`results/review.json`, tested in `tests/test_review_commissioning.py`). The utilisation floor in the last rule is a national aggregate target that I apply to one project as a planning check; the policy text does not set it per project.

The two single-point-of-failure rules test whether a load is still connected, not whether enough capacity is left. The base design has a capacity gap they do not see: if one generator bus is lost during a utility outage, 7 sets with 14,000 kW remain, less than the 20,000 kW IT load and the 23,687 kW facility peak.

| Rule | Check | Requirement | Base design finding | Base | Flawed design finding | Flawed | Basis |
|---|---|---|---|---|---|---|---|
| R01 | Utility supply | >= 2 independent 10 kV feeders | 2 feeder(s) | pass | 1 feeder(s) | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R02 | UPS redundancy | 2N: two UPS systems, each >= IT design load | 2 side(s) x 20000 kW vs IT 20000 kW | pass | 1 side(s) x 20000 kW vs IT 20000 kW | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R03 | UPS autonomy | >= 15 min and >= 2 x generator start | 15 min vs 15.0 min required | pass | 5 min vs 15.0 min required | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R04 | Generator redundancy | N+1: capacity with one set lost >= facility peak | (14 - 1) x 2000 kW = 26000 kW vs peak 23687 kW | pass | (11 - 1) x 2000 kW = 20000 kW vs peak 24652 kW | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R05 | Fuel storage | >= 12 h at peak | 12 h | pass | 6 h | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R06 | Chiller redundancy | N+1: capacity with one chiller lost >= peak air-side heat | (5 - 1) x 3000 kW = 12000 kW vs 11494 kW | pass | (4 - 1) x 3000 kW = 9000 kW vs 13914 kW | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R07 | CDU redundancy | N+1: capacity with one CDU lost >= liquid heat | (10 - 1) x 1200 kW = 10800 kW vs 9600 kW | pass | (6 - 1) x 1200 kW = 6000 kW vs 7200 kW | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R08 | PUE vs policy | design PUE + model error band (0.024) <= 1.2 | design PUE 1.132 (+0.024 = 1.155) | pass | design PUE 1.220 (+0.024 = 1.243) | fail | verified: P2 |
| R09 | Air-cooled rack density | <= 25 kW per air-cooled rack | 8 kW | pass | 30 kW | fail | assumption (limit); benchmark C1-C5 for typical densities |
| R10 | Liquid rack residual air heat | <= 10 kW per liquid rack | (1 - 0.8) x 40 kW = 8.0 kW | pass | (1 - 0.6) x 40 kW = 16.0 kW | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R11 | Power path SPOF | every IT load stays connected after any single component loss (connection only, capacity not checked) | SPOF: none | pass | SPOF: LV_COMMON | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R12 | Cooling path SPOF | every hall stays connected to cooling after any single component loss (connection only, capacity not checked) | SPOF: none | pass | SPOF: CHW_HDR, FW, TCS | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R13 | Thermal ride-through | >= 1.2 x (generator start + chiller restart) | 875 s vs 374 s | pass | 90 s vs 374 s | fail | assumption (project design basis; GB 50174-2017 clause text not verified) |
| R14 | Planned utilisation | >= national floor 60% | 75.5% | pass | 50.0% | fail | verified: P3 |

## C. Schedule, ledger and investment control

- **WBS and CPM.** 82 activities and 124 logic links (finish-to-start, start-to-start, lags) across civil, steel, electrical, mechanical, fire, low-voltage, rack installation and five commissioning levels (`config/wbs.csv`). The forward and backward pass is cross-checked against exhaustive path enumeration on random small networks and against an edge-relaxation algorithm on the real network (the test caught a free-float error for start-to-start links, now fixed).
- **Durations calibrated to public data.** My first-pass durations gave 475 days. The public construction periods are 365 and 691 days in two tenders, 411 days as the midpoint of an operator's stated range and 548 days implied by a municipal notice; their median is 479.4 days, reached with a scale factor of 1.011 on all non-fixed durations. The target is not robust: leaving out any one of the four moves the median to between 411 and 548 days, and the shortest one is a supervision tender for machine-room modules plus unbuilt earlier-phase work, not clearly a whole new building.
- **Critical path** (21 activities have zero float; driving chain): M00 > C01 > C02 > C03 > C04 > C05 > S03 > S04 > S05 > C11 > C12 > M12 > M13 > M14 > M15 > X11 > X21 > X31 > X40 > X51.
- **Schedule risk.** 5,000 seeded trials with three-point durations: P50 499 days, P80 507 days, 28 days of P80 contingency over the baseline. Peak labour 312 workers.

![Schedule](figures/schedule.png)

- **Ledger (synthetic).** `ledger/` holds five CSV files at week 42: schedule, inspection lots, investment by cost account, issue log and weekly earned value. The generator and all its parameters are documented in `src/dcpm/progress.py`.
- **Earned value at week 42:** PV 470.2, EV 447.3, AC 455.6; SV -22.9, CV -8.3; SPI 0.95, CPI 0.98; EAC 617.0, ETC 161.5, VAC -11.2 (RMB million). Flags turn amber below 0.95 and red below 0.90.
- **Weekly report** in English and Chinese (`reports/`), rendered from templates that contain no digits; 34 facts are computed twice from the ledger by two code paths and the rendered text is rejected if any number in it is not one of them.

![S-curves](figures/s_curve.png)

### Change matrix and schedule impact (simulated events)

What does one change do to the finish date? I wrote 12 simulated change and delay events, added each one to the 82-activity plan and recalculated the critical path. 6 events are absorbed (no change to the finish date) and 6 move the finish date. Float means the days a task can slip before the finish date moves.

| Event | Day | What happened | Type | Responsible | Float before | Float used | Days added to completion |
|---|---|---|---|---|---|---|---|
| CE-01 | 30 | Generator yard handed over late | site delay | Owner | 217 | 39 | 0.0 |
| CE-02 | 60 | Heavy rain floods the piling platform | site delay | Neither party (weather) | 0 | 0 | 9.0 |
| CE-03 | 85 | Steel connection plates rejected at inspection | supply delay | Contractor (steel supplier) | 0 | 0 | 0.0 |
| CE-04 | 113 | Pile caps clash with a duct bank | design change | Owner (design team) | 0 | 0 | 10.0 |
| CE-05 | 150 | Owner adds cameras and access doors | owner change | Owner | 182 | 0 | 0.0 |
| CE-06 | 170 | Cable route permit for the grid connection is late | site delay | Utility company | 208 | 60 | 0.0 |
| CE-07 | 205 | Owner adds liquid-cooled racks | owner change | Owner | 0 | 0 | 34.3 |
| CE-08 | 246 | Openings in fire walls are the wrong size | design change | Owner (design team) | 0 | 0 | 14.8 |
| CE-09 | 250 | Cable trays rerouted | design change | Contractor (services coordination) | 86 | 15 | 0.0 |
| CE-10 | 273 | Pipe fittings for the main cooling pipes are late | supply delay | Contractor (pipe supplier) | 15 | 15 | 10.4 |
| CE-11 | 283 | Cooling units damaged in transit | supply delay | Contractor (equipment supplier) | 0 | 0 | 18.6 |
| CE-12 | 320 | Owner raises the busway rating | owner change | Owner | 25 | 15 | 0.0 |

The days must not be summed: all events together add 45.0 days, not 97.1, because they share the same path. An event with zero float before can still add nothing, when its extra work ends before the held activity was due to start. The cause and the affected activities of each event are in the workbook.

The three largest events in full, with two ways to win days back, each on its own:

| Event | Finish before | Finish after | Days added | Overtime wins back, days | Labour cost, RMB | Overlapping work wins back, days | Labour cost, RMB |
|---|---|---|---|---|---|---|---|
| CE-07 | 2028-06-22 | 2028-07-26 | 34.3 | 11.7 | 202,472 | 20.2 | 64,677 |
| CE-11 | 2028-06-22 | 2028-07-10 | 18.6 | 15.4 | 243,755 | 18.6 | 64,677 |
| CE-08 | 2028-06-22 | 2028-07-07 | 14.8 | 14.8 | 243,755 | 14.8 | 52,550 |

- **CE-07 is not fully recovered by either measure.** The longest added step is 105 days in a factory, which neither measure touches. Only the held activity and the work after it can still win days back.
- **Overlap wins back at least as much here, on assumed rates.** With twice the overlap loss it wins back 14.3 instead of 20.2 days for CE-07; with more efficient overtime, overtime wins back 14.7. Each change alone keeps the order for CE-07; both together put overtime slightly ahead.
- **The labour cost is an estimate, not the lowest possible.** It leaves out site overheads and rework material. The program adds one measure at a time; trying all 64 sets of overlaps for CE-08 finds the same days for RMB 40,423 instead of 52,550.
- **The rule of thumb is not enough.** "Extra days minus float" gives the network's answer for 5 of 12 events and too many days for the other 7, by up to 113. It ignores work that runs in parallel.

![Plan before and after the largest event](figures/change_gantt.png)

**Checks.** With no event the plan is still 82 activities and 479 days. A small network worked by hand (finish day 20, then 22) gives the same answer. WPS Spreadsheets recalculated all 5,886 formulas of the workbook; 0 differ from Python, also after a step length or the notice period was changed. A script loaded the exported plan with the scheduling code of ProjectLibre 1.9.8 (free planning software), without opening its window: 82 activities, 21 critical, every finish time equal to the minute. 26 of 26 faults planted in the new code are caught by the tests; the first run caught 23 of 24, and tests were added for the gaps (`results/mutation_change.json`).

**Method.** Impacted as-planned analysis ([Society of Construction Law, Delay and Disruption Protocol, 2nd edition, part B, paragraph 11.6(a)](https://www.scl.org.uk/resources/delay-disruption-protocol)). The plan is assumed to run to plan until the event; a full time impact analysis would first update it with real progress. Rules and pass criteria were written before the code: [docs/design-change-impact.md](docs/design-change-impact.md).

**Files.** `change_control/change_impact.xlsx` (live formulas, yellow cells can be changed), `change_control/change_impact.pdf` (one page), `change_control/baseline.xml` (Microsoft Project XML). Saving a baseline and entering progress by hand in ProjectLibre is a separate exercise that is not done yet: [docs/projectlibre-steps.md](docs/projectlibre-steps.md).

## D. Acceptance and post-evaluation

- **Commissioning checklist:** 30 items over five levels (factory witness, installation verification, start-up, functional performance, integrated systems test) in `config/commissioning.json`. Level names follow common industry usage; items and pass criteria are my own.
- **Integrated-systems-test desk check:** 5 scenarios (loss of both utility feeds, generator fails to start, chiller trip, UPS system failure, CDU failure) evaluated on the topology graph and on simple energy balances; the base design passes 5, the flawed design 0. This predicts whether the design can pass; it is not a test record.
- **Post-evaluation report** in English and Chinese (`reports/`). Its seven headings follow Article fourteen of the National Development and Reform Commission's major-project post-evaluation measures (发改评督规〔2024〕1103号), which was opened and read; the content is my own. Findings: cost 2.1 % over plan and ready for service 39 days late (both synthetic); the same design on 2025 weather gives a full-load PUE of 1.131, so the weather year matters little, while a slow move-in (14.0 % average utilisation in the first year) gives a first-year PUE of 1.327, and even the planned move-in gives 1.223, both above the 1.2 limit; steady state returns to 1.147; re-forecast NPV -102.1 RMB million.

## Reproduce

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt    # Linux or macOS: .venv/bin/python
.venv/Scripts/python scripts/run_all.py --from-derived     # rebuilds results, reports, figures, README offline
.venv/Scripts/python -m pytest
```

To start from the raw data instead, run `scripts/fetch_weather.py` and `scripts/fetch_google_pue.py` first (network needed). Weather files are checked against the hashes in `data/raw_manifest.json`; the Google page changes its bytes without changing its figures, so its figures are compared with the committed table. A mismatch stops the script and leaves the committed files alone. Then run `scripts/run_all.py`. Raw files are kept in `data/raw/`, are never executed and are not committed.

Tests: 158 offline tests in 13 files (network access is blocked by a fixture), including hand-calculated cases, a regeneration check of this README and a check that every number in it is present in `results/`. Mutation testing (`scripts/mutation_test.py`): a seeded sample of AST mutants from 14 modules, scored only after a control mutant was killed. First run: 133 of 190 killed with 107 tests. Final run after adding tests aimed at the survivors: 182 of 190 killed with 127 tests; of the 8 remaining survivors, 8 are judged equivalent with a written reason and 0 are unexplained (all listed in `results/mutation.json`).

## Limitations

- The site, the design and the project are hypothetical. Nothing here is a design, a cost estimate or advice.
- The energy model is a bin-method screening model. On held-out campuses it is only slightly better than a constant and it under-predicts summer peaks; absolute PUE values carry at least the stated error band.
- Validation data come from one operator whose plants differ from the hypothetical design (no liquid-cooled halls are identified in the published figures), so the validation says little about the liquid loop.
- Electricity tariffs, the capex split by system, the discount rate, the draw factor and all redundancy requirements are assumptions. One rent, taken from a portfolio weighted towards first-tier cities, is applied to every city; western hub rents are probably lower, which would worsen the result.
- Capex per MW is derived from annual cash capex divided by capacity added in the same year, or from a press-level total investment; scope differs between sources (land, IT equipment, acquisitions).
- Two of the five Chinese stations report every three hours; intermediate hours are interpolated.
- The design-review requirements are a project design basis written by me. The clause text of the national data-centre design code was not available from an official source and is not quoted.
- The ledger, the earned-value figures and the construction outcome in the post-evaluation are synthetic.
- The change and delay events are invented and were written by someone who knew the float of the plan, so the share of events that move the finish date says nothing about real projects. The plan is not updated with progress before an event is added, and the recovery comparison rests on assumed rates.
- The cash-flow model starts operation after two full years, later than the calibrated schedule finishes; the two are not linked, and the post-evaluation adds the construction delay to the later date.
- Financials are pre-tax, in constant prices, with no financing structure and no residual value.

## 中文摘要

本仓库是基于公开信息与假设场址的个人桌面研究，不是真实项目或设计。以一座假设的 20 MW（IT 负荷）智算数据中心为对象，按建设单位视角走完全流程：需求与可行性、方案审查、进度与投资管控、验收与后评价。

- **真实数据**：NOAA GHCNh 逐时气象（40 个站年）、Google 公布的分园区季度 PUE（117 个园区季度）、国家政策原文（发改环资〔2024〕970号：新建大型及超大型不高于 1.25、枢纽节点不高于 1.2）、上市公司年报与政府节能审查、招标公告共 31 条基准。
- **模型验证**：能耗模型先在 8 个园区的首年数据上标定，再对留出集评分——同园区次年平均绝对误差 0.013，未参与标定的 7 个园区 0.024；模型仅略优于常数基线、低估夏季峰值，这些失效之处在正文如实列出。
- **可行性**：五个候选城市中按规则选出中卫，设计 PUE 1.132（限值 1.2）；基准参数下净现值 -12.2 百万元、内部收益率 6.7 %，盈亏平衡上架率 76.8 %。
- **方案审查**：14 条规则（含供电与制冷拓扑单点故障搜索），基准方案全部通过，缺陷方案 14 条不通过，每条规则均被证明可以判不合格。
- **进度与投资**：82 项作业的 WBS 与 CPM，工期按公开工期中位数标定为 479 天，蒙特卡洛 P80 为 507 天；台账为**合成数据**，第 42 周 SPI 0.95、CPI 0.98；中英文周报中的每个数字都由代码对照台账核验。
- **变更与工期影响**（**事件全部为模拟**）：12 条变更和延误，6 条被浮时或等待时间吸收，6 条推迟完工，最大三条推迟 14.8 至 34.3 天；加班可追回 11.7 至 15.4 天，搭接可追回 14.8 至 20.2 天（效率、返工、工价均为假设）。
- **验收与后评价**：30 项调试清单与 5 个联调场景桌面校核；后评价报告章节结构依据发改评督规〔2024〕1103号第十四条。
- **主要局限**：能耗模型仅略优于常数。电价为假设值，各城市共用同一租金；若各城市电价相同，同一规则会以极小差距改选和林格尔（呼和浩特）。14 条审查规则中 12 条是本人假设，国家标准条文未能从官方渠道取得。单点故障规则只检验连通性，不检验剩余容量：市电中断时若再失去一段发电机母线，剩余 14,000 kW，低于 20,000 kW 的 IT 负荷。运营首年 PUE 模型值为 1.223（计划入驻）和 1.327（入驻较慢的压力情景），均高于限值 1.2。
- **工程质量**：158 个离线测试；变异测试结果见正文。各项假设逐条登记在 `config/assumptions.json`。

## Sources and licence

All external facts, data licences, file hashes and the list of things that could not be verified are in [docs/sources.md](docs/sources.md); methods and equations are in [docs/methods.md](docs/methods.md). Weather: NOAA National Centers for Environmental Information, Global Historical Climatology Network-hourly. Code: MIT licence, see `LICENSE`.
