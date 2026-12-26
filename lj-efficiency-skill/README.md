# ⚡ lj-efficiency-skill — 提效诊断

> 个人/团队工作流 → 五项判断找改造点 → L1-L5 架构方案(买 or 自建)→ 雷达验证 → 本周可启动的实施路线图。
> 每条工具推荐都经过技术雷达实时验证,不是写死在文档里的过期清单。

## 总览

```mermaid
flowchart TD
    A[用户描述自己的工作/团队] --> B[Phase 0 环境检测<br/>档位锁定 E1 + 数据源发现]
    B --> C[Phase 1 工作流拆解<br/>自动化对标搜索 + 五项判断法则<br/>→ 2-3 个改造点]
    C --> D[Phase 2 架构方案设计<br/>L1-L5 五级架构 + Buy/Build 两条路径]
    D --> E[雷达逐项验证<br/>环位 + 成本标注 → 推荐策略]
    E --> F[Phase 3 实施路线图<br/>MVP 两周 / 建设期 / 今天第一步]
    F --> G[诊断报告 + 订阅成本估算]
    G -.可选.-> H[lj-proposal-skill 生成上报]
```

## 五级架构(L1-L5)

| 层级 | 名称 | 核心问题 | 典型工具栈 | 投入门槛 |
|------|------|---------|-----------|---------|
| **L1** | 单点增强 | "每个工具都变聪明一点" | Claude Code, Cursor, Notion AI, Raycast AI | 极低,安装即用 |
| **L2** | 工作流自动化 | "让多个工具自动协作" | n8n, Make, Zapier, Coze | 低,可视化配置 |
| **L3** | 个人知识系统 | "我的知识可以被AI检索" | Obsidian+RAG, Memos, AnythingLLM | 中,需配置 |
| **L4** | Agent工作流 | "AI自主完成多步骤任务" | Dify, Coze, LangChain, CrewAI | 中高,需设计 |
| **L5** | 组织级系统 | "整个团队的AI基础设施" | Dify企业版, 私有化RAG, RPA+AI | 高,需开发 |

## 两条路径

| 路径 | 思路 | 优点 | 代价 |
|------|------|------|------|
| **A 市场产品组合(Buy)** | 现成 SaaS 拼装 | 上线快、维护少 | 持续付费,受产品路线图约束 |
| **B 自建方案(Build)** | 开源/自研 | 数据主权、可定制 | 需技术能力,建设周期长 |

> 详细工具清单见 `references/tech-stack-guide.md`;Phase 2 每个推荐必须先过雷达验证(30 秒超时重试 → 失败用过期缓存标注 ⚠️ → 无缓存标[Assess])。

## 目录结构

```
lj-efficiency-skill/
├── SKILL.md              # 主流程:Phase 0-3(五项判断/L1-L5/采购决策)
├── evals/evals.json      # 行为校验
├── scripts/validate.sh   # 产物结构校验（bash 版）
├── scripts/gate.py       # 同一口径的 Python 版，插件安装时由 hook 调用
└── references/
    ├── tech-stack-guide.md         # 工具选型(搜索起点)
    ├── workflow-templates.md       # 工作流模板
    └── implementation-templates.md # 实施模板
```

## 触发词

提效诊断、我的工作哪些能用 AI、工作流自动化、效率提升、`/lj-efficiency`

## 版本

随 lj-skills 套件 v2.6(2026-08-24)交付,README 补齐统一模板(此前无独立 README)。
