---
description: 行业 AI 场景诊断与快慢双轨落地方案入口
---

# lj-industry — 行业 AI 场景诊断入口

用法：`/lj-industry`，后面跟行业背景、业务流程、现有数据样本或合规约束。

真正执行的是技能 `lj-industry-skill`：

- 先做实时检索与雷达环位核验，按企业类型区分 B2B / B2C 口径与老旧系统接入方式；
- 支持快轨决策包与完整诊断流程，配套 `readiness_calc.py` 与 `governance_pack.py` 生成量化预算、数据探针与 R0–R3 治理验收条款；
- 所有外部结论带来源与核验日期，缺失数据显式标缺。

细节见技能 `lj-industry-skill/SKILL.md`。
