# Sources, licences and what could not be verified

All pages were retrieved on 2026-11-15 unless stated. "Verified" means the page or file was opened and the
figure was read in the source text; search-engine snippets were never used as evidence. The per-figure table
(value, URL, page or section, publication date, what it is used for) is `config/benchmarks.csv`; this file adds
licences, hashes and the things that are missing.

## 1. Data

| Dataset | Issuer | Use | Licence / terms | In this repo |
|---|---|---|---|---|
| Global Historical Climatology Network-hourly (GHCNh) v1, doi:10.25921/jp3d-3v19; yearly station files under https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/ | NOAA National Centers for Environmental Information | hourly dry bulb, dew point, station pressure, 20 stations x 2024 and 2025 | The dataset metadata record (https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc:C01688/html) lists a citation request and liability disclaimers and no redistribution licence text. Because non-US station data in NOAA archives has historically carried redistribution conditions, the raw files are **not committed**. | `scripts/fetch_weather.py` downloads them into `data/raw/ghcnh/` (git-ignored); SHA-256, size, URL and retrieval date of all 40 files are in `data/raw_manifest.json`; only derived tables of hours per (quarter, dry-bulb bin, wet-bulb bin) are committed in `data/derived/bins/` |
| GHCNh documentation, https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh_DOCUMENTATION.pdf (SHA-256 df5694efdc2d498f006a343165bae65701d14809174b9bed660149bd4fe591b7) | NOAA NCEI | column meaning and quality-code tables used in `src/dcpm/weather.py` | as above | not copied |
| Per-campus quarterly and trailing-twelve-month PUE, https://datacenters.google/efficiency/ | Google | validation target, 2024Q1 to 2025Q4 | No open-data licence is stated on the page. Only the figures (year, quarter, campus name, two PUE values) are kept; no page text. | `scripts/fetch_google_pue.py`; page SHA-256 e7a13172b6dae7a7de40ce7208d8e2748a049ee8b6eb3dd7e90ca2e18f418ca2 recorded in `data/raw_manifest.json`; figures in `data/derived/google_pue_quarterly.csv` |

Citation requested by NOAA: Menne, Matthew J.; Noone, Simon; Casey, Nancy W.; Dunn, Robert H.; McNeill, Shelley;
Kantor, Diana; Thorne, Peter W.; Orcutt, Karen; Cunningham, Sam; Risavi, Nicholas. 2023. Global Historical
Climatology Network-Hourly (GHCNh). Station-year subsets listed in `data/raw_manifest.json`. NOAA National Centers
for Environmental Information. https://doi.org/10.25921/jp3d-3v19. Accessed 2026-11-15.

Station choice: the GHCNh station nearest each site that has both years (`config/stations.json`). One nearer
station (USI0000KH71) had no 2024 file (HTTP 404 on 2026-11-15) and was replaced by Tulsa International.

## 2. Policy and regulatory text (verified)

| Id | Document | Issuer | Date | What was read | URL |
|---|---|---|---|---|---|
| P1-P3 | 关于印发《数据中心绿色低碳发展专项行动计划》的通知, 发改环资〔2024〕970号 | 国家发展改革委、工业和信息化部、国家能源局、国家数据局 | 成文日期 2024-07-03 | Attachment PDF (SHA-256 30d310ed765d51abce62ecdaea1dc79d26fc3e1e3966432ce2c50e541480f39e), text extracted locally. Section 一: "整体上架率不低于60%，平均电能利用效率降至1.5以下". Section 二（二）: "到2025年底，新建及改扩建大型和超大型数据中心电能利用效率降至1.25以内，国家枢纽节点数据中心项目电能利用效率不得高于1.2。" | https://www.gov.cn/zhengce/zhengceku/202407/content_6964165.htm ; https://www.gov.cn/zhengce/zhengceku/202407/P020240724272072479001.pdf |
| P4 | “东数西算”三问 (新华社) | 中国政府网 | 2022-02-17 | names the ten national data-centre clusters, including 韶关、中卫、和林格尔、贵安 | https://www.gov.cn/zhengce/2022-02/17/content_5674406.htm |
| P5-P6 | “粤港澳大湾区枢纽”启动建设 (转载南方网) | 国家发展改革委网站 | 2022-03-19 | news report of the reply letter: "数据中心平均上架率不低于65%", "数据中心电能利用效率指标控制在1.25以内". The reply letter itself was not found; this is a secondary report on an official site. | https://www.ndrc.gov.cn/xwdt/ztzl/ygadwqjs1/202203/t20220319_1319604.html |
| - | 国家发展改革委关于印发《国家发展改革委重大项目后评价管理办法》的通知, 发改评督规〔2024〕1103号 | 国家发展改革委 | 2024-07-22, in force 2024-09-01 | Article 14 lists the seven parts of a post-evaluation report (概述; 项目前期决策总结与评价; 项目建设准备和实施总结与评价; 项目运行总结与评价; 项目效益效果评价; 项目目标及可持续性评价; 项目后评价结论及意见建议). Article 28 repeals 发改投资〔2014〕2129号. Used only for the headings of `reports/post_evaluation_*.md`. | https://www.gov.cn/gongbao/2024/issue_11586/202409/content_6975088.html |
| - | 中央企业境外投资监督管理暂行办法, 国资委令第28号 | 国务院国资委 | 2012-03-18 | Article 15 cites 《中央企业固定资产投资项目后评价工作指南》（国资发规划〔2005〕92号）, which confirms that guideline exists. Its own text was not opened (see section 5). | https://www.gov.cn/gongbao/content/2012/content_2199092.htm |

Applicability note: the 2024 plan's PUE figures are targets "到2025年底" for new and expanded projects. This
study applies them as limits to a hypothetical later project; whether a newer document tightens them was not
found (an article on the NDRC site dated 2026-07-27 mentions an April 2026 opinion that "严格PUE等能效指标管理"
without figures).

Delay analysis method: Society of Construction Law, Delay and Disruption Protocol, 2nd edition, February 2017,
https://www.scl.org.uk/resources/delay-disruption-protocol (page read 2026-12-24). Guidance part B, paragraphs 4.3, 4.8,
4.10 and 11.6(a), and core principle 8 were read. All rights reserved; only paragraph numbers are given here. The
Protocol is guidance, not a contract, and is not specific to Chinese law.

## 3. Benchmarks from operators, approvals and tenders (verified)

Listed with URL, page or section and date in `config/benchmarks.csv` (rows G, V, R, C, T, B). Local copies of the
filings were hashed when read:

| Document | SHA-256 |
|---|---|
| GDS Holdings Form 20-F FY2025 | 855ba7a1014ba8fc490a865e3e76253277ea868a03bd07c6118106609a3eda64 |
| GDS Holdings Form 20-F FY2024 | e787e4e6afd3c37559cc4f5af326c8c2a3a3612c66d989971c196f2a30c130c2 |
| VNET Group Form 20-F FY2025 | b49e70aecd6d8d8bb6747fbdadb600e4b79f805ddabb7573c50413528eb3d0c9 |
| VNET Group Form 20-F FY2024 | 4f55e2363b134d36bf8004dec9929a4ae223a0b7ac2bf0375025d7ddf8ab03ee |
| 润泽科技 2024年年度报告 | cfbc634b15fcdaf2b90a57f09699356dabc049873cc612567ec018e4c8e43537 |
| 沪经信基〔2023〕414号 project list (PDF) | d919c14d7b81cdde6b07d536616a0b635c6689a8d304ba12958da885ff893d4f |
| 沪经信基〔2021〕575号 (PDF) | d417f46e31b2facc301c18935877e1b877886b033d9f29b6fb10d1a46b75d863 |
| Beijing tender pre-qualification notice, 6号地数据中心项目 (PDF) | ff3d8c3e6288174cd3ebb14e0beab22de110051a2d0543ad8f21d19eb1140ed5 |
| Beijing tender pre-qualification notice, 林河数据中心 (PDF) | 26dca7811f70e105d340c27315e099af9a83ae2c9e26347d4eab7cbfe7578e70 |

Government web pages (Guangdong energy-review opinions, Beijing notices, Zhongwei news item) returned slightly
different bytes on each request, so no stable hash is given for them. These documents are cited, not
redistributed.

Caveats on these figures:

- **Derived rows are rough.** G6 and V4 divide one year's cash capital expenditure by that year's net capacity
  change; spending leads delivery, GDS sold two data centres into a REIT in 2025 (net area understates gross
  additions), and VNET's capex definition includes acquisitions and long-term investments. C8 divides a rounded,
  three-phase total investment reported in a municipal news item by nameplate rack power. None of the sources
  says whether IT equipment is included.
- **G7 (rent)** divides colocation revenue by the mean utilised area times the average power density of area in
  service and under construction; it is a portfolio average weighted towards first-tier markets, with power
  bundled.
- **Utilisation is measured differently**: by area (GDS), by MW (VNET wholesale), by cabinets (润泽, and only for
  "mature" data centres without a definition of mature).
- **PUE in approvals is a ceiling in the energy-review opinion** ("不高于"), not a measurement.
- **Construction periods are planned**, from tender notices or an operator's general statement. T2 (365 days) is a
  supervision tender whose stated scope is the installation of 16 machine-room modules with their equipment plus
  approved but unbuilt phase-one work; the notice also lists main structure, so it is unclear how much is new building.
  Without T2 the median is 548 days instead of 479.
- "Standard rack" in the Guangdong opinions converts at 2.5 kW (my arithmetic from the stated rack counts; the
  opinions do not state the factor); the Shanghai guideline defines a standard rack as 6 kW.

## 4. Formulas stated without a quoted source

Magnus saturation vapour pressure, the ventilated-psychrometer equation and the standard-atmosphere pressure
formula in `src/dcpm/psychro.py` are textbook relations written from memory; they were not checked against a
cited edition. Instead the wet-bulb solver is checked numerically against the wet-bulb values NOAA derives in
GHCNh (`results/weather.json`, `wetbulb_check_all`). Earned-value formulas in `src/dcpm/evm.py` are the standard
definitions, likewise not quoted from a standard.

## 5. Could not verify

- **GB 50174-2017 《数据中心设计规范》 clause text and Appendix A.** The Ministry of Housing and Urban-Rural
  Development site could not be reached (DNS failure on 2026-11-15) and no official full text was found. The
  redundancy, autonomy, fuel-storage and ride-through requirements in the design review are therefore the
  project's own design basis, labelled "assumption", and no clause is cited.
- **GB 40879-2021** (data-centre energy-efficiency grades): not opened; not used.
- **中央企业固定资产投资项目后评价工作指南（国资发规划〔2005〕92号）:** existence confirmed through a later
  SASAC order; the guideline's own text was not opened from an official source, so the post-evaluation structure
  follows the 2024 NDRC measures instead.
- **Reply letters approving the individual hub nodes (2022)** and any per-cluster PUE figures other than the news
  report in P5.
- **Provincial electricity tariffs** for the five candidate cities: no official tariff table was opened; the
  tariffs are assumptions.
- **City-specific colocation rents** and any capex split by system: not found.
- **Commissioning level definitions (L1 to L5)** and integrated-systems-test pass criteria: no public standard
  text was opened; the level names follow common industry usage and the criteria are my own.
- **Rack-density limits for air cooling**: an ASHRAE white paper on liquid cooling exists but could not be
  downloaded (HTTP 403); the limits in the review are rules of thumb.
- **Public cost benchmark per watt for Chinese cities** from cost consultants: the index page found did not show
  city figures; not used.
- **Search leads not opened and therefore not used:** a 2025 environmental approval for a Zhongwei substation, a
  press figure of 17,600 cabinets for the Zhongwei project (conflicts with the 15,680 in the municipal item that
  was opened), two municipal PDFs that timed out, figures for a Qingyang project.
- **Why some Google campuses deviate** (for example one quarter of 1.24 at one campus): unknown.
