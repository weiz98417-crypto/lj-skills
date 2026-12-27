---
description: 产品规划与 Spec-Driven 交付双模入口（实战交付 / 产品教练）
---

# lj-product — 产品规划与规格交付入口

用法：`/lj-product`，后面直接跟产品想法、功能需求或现有项目目录。

真正执行的是技能 `lj-product-skill`，按意图分流：

- **实战交付**：直出精简 `AGENTS.md`、可点击 HTML 原型、OpenSpec 变更规格（EARS 约束 + `Given/When/Then` 验收场景）与 `eval_contract.jsonl`，通过 `product_cli.py verify --strict` 后交付。
- **产品教练**：按讲采查写验冻循环带写规划文档，沉淀决策与依据。
- **意图模糊时**：首轮只做一次二选一确认，锁态后中途可随时切换。

涉及项目踩坑复盘或规则沉淀时，使用 `product_cli.py lessons` 读写隔离经验库，经 `promote` 过门禁后再写入参考规则文件。

细节见技能 `lj-product-skill/SKILL.md`。
