---
description: 技术成熟度雷达与动态选型核验入口
---

# lj-radar — 技术成熟度雷达入口

用法：`/lj-radar`，后面跟要评估的工具、模型、框架或二选一选型问题。

真正执行的是技能 `lj-tech-radar`：

- 结合 `stack_sync.py` 读取与刷新 `~/.lj-skills/stack-snapshot.json`（10 个能力槽位，含国产 MaaS 实时价、`llms.txt` 与 GitHub 无 Token 降级）；
- 通过 `radar_cli.py` 提供 `compare`（加权决策矩阵，缺数标「待补实测」）、`cost-matrix`（缓存敏感性与混合路由/私有化拐点）、`poc-kit`（验收与一票否决卡，可导出 PDF）、`render-adr`（含重评触发条件）与 `export-handoff`（无损交接给方案/产品线）；
- 给出 Adopt / Trial / Assess / Hold 环位判定、来源链接与核验日期；过期快照不直接当作新结论；避坑经验通过 `gate.py lessons` 管理。

细节见技能 `lj-tech-radar/SKILL.md`。
