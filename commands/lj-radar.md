---
description: 技术成熟度雷达与动态选型核验入口
---

# lj-radar — 技术成熟度雷达入口

用法：`/lj-radar`，后面跟要评估的工具、模型、框架或二选一选型问题。

真正执行的是技能 `lj-tech-radar`：

- 结合 `stack_sync.py` 读取与刷新 `~/.lj-skills/stack-snapshot.json`（国内镜像优先、GitHub 无 Token 降级）；
- 给出 Adopt / Trial / Assess / Hold 环位判定、成本口径、来源链接与核验日期；
- 过期快照不直接当作新结论。

细节见技能 `lj-tech-radar/SKILL.md`。
