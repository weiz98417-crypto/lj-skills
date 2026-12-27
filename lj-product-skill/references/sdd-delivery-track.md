# Spec-Driven 实战交付轨与双模分流规范（2026）

本文件定义 `lj-product-skill` 的精准双模分流、活文档防膨胀规则与 OpenSpec 编译闭环。

## 双模精准分流（教练 vs 交付）

| 判定方式 | 命中 `delivery`（实战交付） | 命中 `coach`（产品教练） |
|---|---|---|
| 用户强信号 | 说「直接出原型」「出 OpenSpec」「给编程 Agent 施工」「快速立项」「跳过讲解」 | 说「教我怎么写」「带我梳理」「边做边学」「评审/批改这份文档」 |
| 工作区信号 | 目录已有代码、`AGENTS.md` 或 `openspec/`（无明确教学请求） | 无代码且用户丢入待评审规划文档 |
| 模糊首轮 | 只问一次二选一：「直接出可点击原型与 Spec 包」或「边讲边问带你梳理想法」 | 同左，锁态后不反复追问 |

选定后把 `"mode": "delivery" | "coach"` 与 `"track": "fast" | "full"` 写入 `state-product.json` 与 `.lj/profile.json`。途中用户说「展开教我」或「别讲了直接出 Spec」即刻切换，不丢已有产物。

## 实战交付轨（`delivery` + `fast`）

1. **初始化活文档骨架**：`python scripts/product_cli.py init <目录> --mode delivery --track fast --type ai-agent|saas|hybrid --name "<产品名>"`。
   自动产出精简 `AGENTS.md`、`.claudeignore`、`GLOSSARY.md`、`docs/adr/`、`00-立项简报.md`；AI/混合产品同步产出 `AI_ECONOMICS_AND_GATES.md` 与 `eval_contract.jsonl`。
2. **编译可点击原型与 OpenSpec 增量包**：
   `python scripts/product_cli.py compile-spec <目录> --feature "<功能名>" --slug <slug> --format openspec --prototype`（无 OpenSpec 环境改 `--format generic`）。
3. **业务深填（禁止交付空壳占位词）**：
   - 在 `00-立项简报.md` 写清决策摘要表、一页话（做什么/不做什么/防越权/防自欺）与真实非目标；
   - 在 `openspec/changes/<slug>/specs/<slug>/spec.md` 用 EARS 句式（`WHEN ..., THE SYSTEM SHALL/MUST ...`）写清正常路径、边界降级与高危人工门，并附 `Given / When / Then` 场景；
   - AI 产品补齐单次 Token 成本、P95 延迟预算、降级逻辑与至少 6 条覆盖正常/边界/对抗/降级的 `eval_contract.jsonl`；
   - 深填 `prototypes/<slug>-prototype.html`，保留「验证原型 · 非生产数据」标识并能点击切换核心状态；
   - 发现明显逻辑矛盾（目标用户与非目标冲突、成本明显倒挂）时做简短红灯纠偏，不长篇说教。
4. **机械验收**：`python scripts/product_cli.py verify <目录> --strict`，必须 `rc=0`。

## 活文档防膨胀与自动归档

- **状态流转**：`draft`（变更提案/待落地）→ `living`（已对齐代码、可随 PR 原地修订）→ `archived`（旧快照或已合并变更，移入 `docs/archive/` 或 `openspec/changes/archive/`）。
- **主目录不留 `v0.1/v0.2` 副本**：小改直接原地编辑靠 Git 留史；大改版运行 `python scripts/product_cli.py promote <文档> --snapshot`，自动把旧版快照移进 `docs/archive/`。
- **OpenSpec 变更闭环**：任务勾选完成后运行 `python scripts/product_cli.py archive <slug> <目录>`，自动把 delta spec 合并进权威 `openspec/specs/` 并归档变更目录，避免长期堆积。
- **体积守卫**：单份活文档建议控制在 500 行以内；超过后按概述、接口、状态机与评测集拆文件。

## 运行时经验演进与技术栈鲜活度

- **经验库与源码物理隔离**：踩坑经验写入 `~/.lj-skills/lessons/lj-product-skill.jsonl`（由 `LJ_LESSONS_DIR` 覆写），绝不直接改写 `SKILL.md`。单项目记录默认 `candidate`，跨 2 个不同项目复现或人工 `activate` 后转为 `active`。
- **预算注入与 TTL 退场**：`init` / `compile-spec` 仅按标签检索最多 5 条 `active` 经验（总长不超过 600 字符）；长期未命中的超期规则通过 `lessons prune` 自动标记 `retired`。
- **环外门禁晋升**：`python scripts/product_cli.py lessons promote <id>` 把规则写入 `references/learned-guardrails.md` 并串联 `audit.py --quick`，任一项失败立即回滚。
- **动态技术栈鲜活度**：AI/混合项目 `init` / `compile-spec` / `verify` 会读取 `~/.lj-skills/stack-snapshot.json`（超过 14 天或缺失时给出过期提醒并提示运行 `stack_sync.py refresh`）。
- **常用命令**：
  - `python scripts/product_cli.py verify <目录> --strict --record-lessons`
  - `python scripts/product_cli.py lessons record|query|list|activate|prune|promote`
