# 项目后评价报告（桌面演练）- {city_zh}

假设项目。建设成本与工期“实际值”为**合成数据**（台账生成器）；运营期气象为**真实数据**（{wx_year_actual} 年 NOAA GHCNh 气象站 {station}）；上架率“实际值”是用真实公开基准（{util_low_src} 与 {movein_src}）构造的压力情景，并非观测数据。章节结构依据 {posteval_doc} 第十四条（已核对原文），各章内容为本人编写。

## 一、概述
计划：{city_zh} 建设 IT 负荷 {it_mw} MW，投资 {capex_plan} 百万元，计划工期 {dur_plan} 天（{p80_label} 为 {dur_p80} 天）。

## 二、项目前期决策总结与评价
选址位于国家枢纽节点数据中心集群内；以 {wx_year_plan} 年气象计算的设计 PUE 为 {pue_design}，限值 {pue_limit}（{pue_src}）。计划净现值 {npv_plan} 百万元，内部收益率 {irr_plan}%。

## 三、项目建设准备和实施总结与评价
- 投资：实际 {cost_actual} 百万元，计划 {capex_plan} 百万元（偏差 {cost_var_pct}%）；超支最大的科目：{worst_account_zh}（{worst_account_pct}%）。
- 工期：实际 {dur_actual} 天，计划 {dur_plan} 天（偏差 {dur_var_days} 天，{dur_var_pct}%）；合成结果{p80_position_zh}进度风险分析的 {p80_label}。
- 实际（竣工）关键路径上工期增加最多的作业：{slip_activity}（增加 {slip_days} 天）。
- 质量：{lots_total} 个检验批一次合格率 {lots_fpr}%；共记录问题 {issues_total} 项。

## 四、项目运行总结与评价
- 同一设计在 {wx_year_actual} 年气象、满负荷下 PUE 为 {pue_full_actual}（气象年影响 {pue_weather_delta}）。
- 运行 PUE：计划 {pue_op_plan}（IT 负载率 {load_plan}%）；运营首年 {pue_op_y1}（负载率 {load_y1}%）；稳定期 {pue_op_steady}（负载率 {load_steady}%）。
- 上架率：计划首年平均 {util_plan_y1}%、稳定期 {util_plan_steady}%；压力情景 {util_act_y1}% 与 {util_act_steady}%（入驻期 {movein_act} 个月，开始时间推迟 {delay_months} 个月）。

## 五、项目效益效果评价
重新测算净现值 {npv_actual} 百万元（计划 {npv_plan}）；内部收益率 {irr_actual}%（计划 {irr_plan}%）。稳定期运行 PUE {pue_op_steady}，{pue_verdict_zh}政策限值 {pue_limit}。运营首年因负载率低，运行 PUE {pue_y1_verdict_zh}该限值：计划入驻情景 {pue_op_y1_plan}，压力情景 {pue_op_y1}。

## 六、项目目标及可持续性评价
设计审查 {rules_total} 条规则通过 {rules_passed} 条；联调（IST）桌面校核 {ist_total} 个场景通过 {ist_passed} 个（IT 负荷 {it_mw} MW）。以上桌面校核只覆盖连通性与单台设备退出，不覆盖市电中断时整段发电机母线退出的情况。压力情景上架率{util_vs_floor_zh}全国上架率下限 {util_floor}%。

## 七、项目后评价结论及意见建议
（一）投资：超支集中在 {worst_account_zh}，下一期应针对该科目预留预备费。
（二）工期：实际关键路径上 {slip_activity} 工期增加最多，下一期应为该类作业预留时差。
（三）能效：{energy_conclusion_zh}
