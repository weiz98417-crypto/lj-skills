# ADR 0004: run 目录布局是评测契约的一部分

- 日期：2026-10-14
- 状态：已接受
- 决策人：用户（/grill-with-docs 会话 Q19–Q20）
- 关联：`lj-skills/scripts/machine_checks.py`、ADR 0003、用户级技能 `skill-double-arm-iteration` 的 pipeline 文档

## Context

机判断言要跑，前提是 checker 能拿到「这一轮产出的文件」。一条断言往往只判一个产物，
而一个 run 至少有三类产物：交付文档、状态档案、对话记录。

2026-10-14 实测：历史 80 个 run 目录**全部**在 run 根下有一级 `state/`
（career 线 52 个 `state-career.json` + 74 个 `state-claims.json`，内容逐 run 不同、带 `"run"` 字段、
mtime 早于 `grading.json`，即跑完之后写的），60 份 `grading.json` 已经引用 `state/state-*.json`。
这个布局由双臂流水线约定，写在用户级技能 `skill-double-arm-iteration` 的 pipeline 文档里，
不在本仓库。

也就是说：机判化能不能落地，取决于一个**目前只存在于另一个目录里的约定**。

## Decision

1. **把 run 目录布局升为契约**：`<RUN_DIR>/` 下 `outputs/`（交付物）、`state/`（状态档案）、
   对话记录同级；`machine_checks.py` 以 `--run-dir` 为根，`checker_args` 里写相对路径，
   例如 `["state", "state/state-efficiency.json"]`。
2. **不为产物另立命名系统**（不做 `{state}` / `{output}` 这类占位符）。
   理由是相对路径拼不出来时 checker 直接报 `unavailable`，而命名系统一旦与实际布局漂移，
   失败方式是「名字解析到空」——静默，且看起来像没配。
3. **本轮不改双臂技能**，只在本仓库把契约写死并让它可核：`machine_checks.py` 的自检用临时目录
   造一份符合契约的 run 布局，验证三条路径（产物在、产物不在、run 根不在）各自的分类。

## 后果

- 契约有两个持有者（本仓库的 checker 与双臂侧的写盘逻辑），因此它有跨目录漂移的风险。
  缓解手段是第 3 条：checker 在产物缺失时报 `unavailable` 而不是 PASS，
  漂移的表现会是「一片 unavailable」而不是「全绿」——看得见。
- 若将来双臂侧改布局，必须先改本 ADR 再改代码；否则机判断言会整批失效，
  而失效方向是「判不了」而不是「判错」，这是可接受的失败方向。

## 补记（同日，v2.9.0）：双臂侧真的改了，加的是「交付什么名字」而不是「占位符」

使用者点头之后，`skill-double-arm-iteration` 落地了交付物命名：`eval_metadata.json` 增一个
`deliverables` 数组（run 目录下的相对路径，如 `["outputs/deliverable.pdf"]`），runner 任务单逐字要求
「交出去的那一份原样落在这些路径」，`gate.py` 逐格核对缺落盘并按数据不齐拦（`--allow-missing-deliverable` 降级），
裁决页顶部报「声明 N 项、覆盖 X/Y 个 eval、落盘缺 M 格」。career eval-11 先声明了一条。

这与上面第 2 条不冲突：`deliverables` 里存的就是相对路径本身，checker 与 gate 都按字面找文件，中间没有
占位符解析层，所以不会出现「名字解析到空」那种静默失败——失败方式还是看得见的一条一条点名。

为什么要补这一层，是实测出来的：eval-11 历史六格的 PDF 散在 `outputs/`、`qa/`、`tmp/qa/` 三个目录、
四个不同文件名。对着通配跑 checker，命中 0 个或多个都按契约报 `unavailable`，而 `unavailable` 长得像
「仪表没看到」——于是「runner 根本没交货」这个行为缺陷会被记成数据缺失，两臂一起变灰，判别力闸也报不出装饰。
给交付那一份一个确定名字，是把「判不了」变成「判得动」的最小一步。

历史轮次从没声明过 `deliverables`，今天重读它们会报缺，那是准确读数，不追改旧裁决；需要复跑旧目录时加
`--allow-missing-deliverable`。两条来源路径各有一格测试盯着：run 目录自带的元数据
（`lj-career-skill-workspace/test_gate_deliverables.py`）与 round 布局回指技能侧声明
（`test_gate_round_deliverable.py`）——只测前者的话，套件轮次会一直报「声明 0 项」而命名闸形同空转。
