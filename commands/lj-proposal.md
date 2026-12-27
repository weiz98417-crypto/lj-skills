---
description: AI 项目立项提案与向上汇报材料生成入口
---

# lj-proposal — AI 项目立项提案入口

用法：`/lj-proposal`，后面跟诊断结论、预算约束、汇报对象（CEO/CFO/CTO/业务总监/国企评审）或质疑清单。

真正执行的是技能 `lj-proposal-skill`：

- 先出一页纸决策摘要，再按需扩展完整报告与反对意见预案；
- 收益与敏感性核算统一走确定性 `roi_calc.py`，无出处数据明标估算；
- 支持导出排版整洁的汇报 PDF。

细节见技能 `lj-proposal-skill/SKILL.md`。
