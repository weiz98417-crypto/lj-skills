# lj-skills (v2.19.0)

AI 与行业结合、AI 赋能求职的技能套件。支持 OpenRouter / LiteLLM 动态价格底座、`llms.txt` 文档探测、快慢变量分家、内容级自动探活续期（`atoms_refresh.py`）、SWR 后台无感保鲜（`auto_refresh.py`）、按需本地落地铁证存档（`grounding.py --hydrate`）与跨技能共享经验库。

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
| `commands/` | 斜杠命令入口（`lj-career.md`、`lj-efficiency.md`、`lj-industry.md`、`lj-product.md`、`lj-proposal.md`、`lj-radar.md`、`lj-ui-copy.md`、`lj-upgrade.md`） |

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
| 动态技术栈与选型雷达 | `python lj-tech-radar/scripts/stack_sync.py` / `radar_cli.py` | 10 槽位实时活态与价格同步、加权选型矩阵、混合路由与私有化拐点、POC 验收 PDF、ADR 与 `handoff-1` 交接 |
| 雷达并发核验 | `python lj-tech-radar/scripts/data_sources.py batch github:vllm-project/vllm pypi:torch eol:kubernetes --json` | 并发拉取开源活跃度、包版本、EOL 与定价 |
| 立项 ROI 与 PDF | `python lj-proposal-skill/scripts/roi_calc.py` / `export_pdf.py` | 统一口径三场景与敏感性测算 + A4 打印 HTML/PDF 导出 |
| 简历与求职工作台 | `python lj-career-skill/scripts/career_cli.py` / `resume_qa.py` / `retry_scheduler.py` | JD 审计、AST 扫仓、数字核查与实时成本反算、单一主档案裁剪（`compact-1p`/`deep-2p`/`dossier`/脱敏 MD）、Print+ATS 验收与复练调度 |
| 产品跨平台 CLI | `python lj-product-skill/scripts/product_cli.py progress\|impact\|check-refs` | Windows/macOS/Linux 通用项目脚手架与上游变更影响分析 |
| 行业探针与经济账 | `python lj-industry-skill/scripts/readiness_calc.py probe\|doc-probe\|score\|unit-econ` | CSV/JSON 与 PDF 探针、加权评分、人民币 API vs 私有化一体机摊销临界点 |
| 企业治理验收包 | `python lj-industry-skill/scripts/governance_pack.py generate\|validate` | 生成并校验 R0–R3 权限矩阵、MCP 审计、Computer Use 禁区与对抗 Eval 契约 |
| 多宿主提效编译器 | `python lj-efficiency-skill/scripts/scaffold_gen.py compile --host agent\|feishu\|dingtalk\|coze\|dify\|n8n\|python` | 按真实宿主编译 `SKILL.md` / 脚本 / DSL / Excel Eval / 基线追踪器 |
| UI 微文案审查与回归 | `python lj-ui-copy-skill/scripts/gate.py scan\|dom\|anti-escape\|inject-agents\|lessons` | Tailwind/AntD/Element/shadcn 规则、AI 凑数编号词、Playwright Aria Snapshot diff、WCAG 2.2 点击区、反逃逸与幂等 `AGENTS.md` 注入 |
