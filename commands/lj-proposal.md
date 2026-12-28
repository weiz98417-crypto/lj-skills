---
description: AI 项目立项提案与向上汇报材料生成入口（支持 CEO/CFO/CTO/业务总监/国企双账视角与高管版 A4 PDF）
---

# lj-proposal — AI 项目立项提案入口

用法：`/lj-proposal`，后面跟诊断结论（或 `handoff.json`）、预算基数、汇报对象（CEO / CFO / CTO / 业务总监 / 国企评审）或现场质疑清单。

真正执行的是技能 `lj-proposal-skill`：

- 用跨平台 `proposal_cli.py init|scaffold|verify` 管理状态机、承接上游 `handoff.json` 并挂载动态技术栈快照与历史避坑经验；
- 收益、NPV/IRR、Agent 多轮 Token + 人工接管（HITL）Full TCO、单次成功交付成本与 90 天分期拨款统一由确定性 `roi_calc.py` 计算，无实测基数明标 `【未核验·估算】`；
- 先出一页纸决策摘要经用户确认后再扩展完整报告与 2026 反对问题预案，并可用 `export_pdf.py --theme exec` 导出高管版 A4 PDF。

细节见技能 `lj-proposal-skill/SKILL.md`。
