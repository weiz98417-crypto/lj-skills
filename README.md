# lj-skills (v2.11.0)

AI 与行业结合、AI 赋能求职的技能套件。

## 套件目录

| 目录 | 说明 |
|---|---|
| `lj-skills/` | 统一调度器、共享参考、打包与体检脚本、更新日志与 ADR |
| `lj-career-skill/` | 求职自助教练（简历环 + 面试环，主张—证据账本贯通） |
| `lj-efficiency-skill/` | 个人与团队工作流 AI 提效诊断与架构方案 |
| `lj-industry-skill/` | 垂直行业 AI 落地诊断与场景建议 |
| `lj-product-skill/` | 产品全生命周期文档教练 |
| `lj-proposal-skill/` | AI 项目提案与一页纸决策摘要生成 |
| `lj-tech-radar/` | 共享技术成熟度雷达 |
| `lj-ui-copy-skill/` | 前端 UI 微文案减法审查（删字测试、信息信道分离、无障碍树复核与 `AGENTS.md` 规则模板） |
| `commands/` | 斜杠命令入口（`lj-career.md`） |

## 文档与安装

- 套件总览与命令说明：[lj-skills/README.md](lj-skills/README.md)
- 安装与 hooks 接线：[lj-skills/docs/INSTALL.md](lj-skills/docs/INSTALL.md)
- 更新日志：[lj-skills/CHANGELOG.md](lj-skills/CHANGELOG.md)

## 安装后自检

```bash
python lj-skills/scripts/audit.py
python lj-skills/scripts/atoms_query.py --selfcheck
python lj-career-skill/scripts/gate.py atoms
```

## 常用确定性工具

| 工具 | 命令 | 说明 |
|---|---|---|
| 原子两段式检索 | `python <skill>/scripts/gate.py query search --q "<关键词>" --limit 5` | 适用 `proposal` / `industry` / `efficiency` / `career`，含 `catalog` / `get` / `stats` |
| 跨线无损交接 | `python lj-skills/scripts/handoff.py export --from industry --to proposal` | 导出带合法 `atom_ids`、雷达快照、成本与缺口的 JSON 交接包 |
| 雷达并发核验 | `python lj-tech-radar/scripts/data_sources.py batch github:vllm-project/vllm pypi:torch eol:kubernetes --json` | 并发拉取开源活跃度、包版本、EOL 与定价 |
| 立项 ROI 与 PDF | `python lj-proposal-skill/scripts/roi_calc.py` / `export_pdf.py` | 统一口径三场景与敏感性测算 + A4 打印 HTML/PDF 导出 |
| 简历 QA 与复练 | `python lj-career-skill/scripts/resume_qa.py` / `retry_scheduler.py` | 一键版面与禁词验收 + 对齐 `retry.md` 的量化复练调度 |
| 产品跨平台 CLI | `python lj-product-skill/scripts/product_cli.py progress\|impact\|check-refs` | Windows/macOS/Linux 通用项目脚手架与上游变更影响分析 |
| 行业探针与评分 | `python lj-industry-skill/scripts/readiness_calc.py probe\|score` | CSV/JSON 数据完整性探针 + 确定性加权评分与 TCO |
| 提效脚手架 | `python lj-efficiency-skill/scripts/scaffold_gen.py --target n8n\|dify\|python` | 生成可运行 MVP 起步原型 |
| UI 反逃逸审查 | `python lj-ui-copy-skill/scripts/gate.py anti-escape --base HEAD` | 检查 diff 中跨行按钮文案膨胀、`13.x–14px` 逃逸与行内噪声注释 |
