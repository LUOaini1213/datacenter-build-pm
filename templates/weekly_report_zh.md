# 项目周报 - 第 {week} 周

统计截止日 {status_date}。**合成数据**：由 `src/dcpm/progress.py` 为假设项目生成；本报告中每个数字在写出前都由 `src/dcpm/report.py` 从 `ledger/` 台账 CSV 独立复算核对。

## 进度
- 计划完成 {planned_pct}%（按预算权重），实际挣得 {earned_pct}%。
- 进度绩效指数 SPI {spi}（{spi_flag}）；进度偏差 {sv} 百万元。
- 作业：已完成 {n_done} 项，进行中 {n_in_progress} 项，未开始 {n_not_started} 项，共 {n_activities} 项。
- 基线关键路径上落后于计划的作业：{n_critical_behind} 项。
- 基线竣工日期：{baseline_finish_date}。

## 投资执行
- 计划值 PV {pv}、挣值 EV {ev}、实际成本 AC {ac} 百万元；完工预算 BAC {bac}。
- 成本绩效指数 CPI {cpi}（{cpi_flag}）；成本偏差 {cv}；完工估算 EAC {eac}；完工偏差 VAC {vac} 百万元。
- CPI 最低的费用科目：{worst_account}（CPI {worst_account_cpi}）。
- 预警阈值：低于 {amber} 为黄色，低于 {red} 为红色。

## 质量
- 检验批：已检 {lots_inspected} 批，首检不合格 {lots_failed_first} 批（一次合格率 {first_pass_rate}%），待复检 {lots_open} 批。

## 问题
- 累计提出 {issues_raised} 项；未关闭 {issues_open} 项；逾期 {issues_overdue} 项；高严重度未关闭 {issues_high_open} 项。
