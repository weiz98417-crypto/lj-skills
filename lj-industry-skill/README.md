# 🏭 lj-industry-skill — 行业诊断

> 垂直行业 AI 落地 → 行业定位(实时搜索)→ 业务健康诊断 → 就绪度评估 → 2-3 个打分排名的产品方案。
> 覆盖 10 个行业 61 个场景，另有智能体与跨行业通用场景若干条。敢说"这个场景别做",也敢说"这个场景立刻启动"——每条推荐带实时验证来源。

## 总览

```mermaid
flowchart TD
    A[企业/行业上下文] --> B[Phase 0 环境检测<br/>档位锁定 · 数据源发现]
    B --> C[Phase 1 行业定位<br/>实时搜索 AI 趋势和渗透率]
    C --> D[Phase 2 业务理解<br/>找信息密度最高的 AI 切入点]
    D --> E[Phase 2.5 健康诊断<br/>四维评分卡 → 激进/集中/精准/止血]
    E --> F[Phase 3 就绪度评估<br/>数据画像 → 推荐技术路径]
    F --> G[Phase 3.5 政策扫描<br/>红利 / 红线 / 预算窗口]
    G --> H[Phase 3.6 技术锚定<br/>雷达逐项验证 环位]
    H --> I[Phase 4 场景推荐<br/>5 维加权 → 2-3 个产品方案 + 分项成本]
    I --> J[Phase 4.5 用户选择] --> K[Phase 5 7 模块实施计划]
    K --> L[Phase 6 14 章完整报告]
```

## 诊断阶段

| 阶段 | 干什么 | 强制项 |
|------|--------|--------|
| Phase 0 | 环境检测、档位锁定(E1)、数据源发现(收口不穷举) | — |
| Phase 1 | 行业定位:AI 趋势、渗透率、先行者 | 实时搜索验证 |
| Phase 2 | 业务深度理解:流程、痛点、信息密度 | 多源验证 · 用户知识库 |
| Phase 2.5 | 业务健康诊断:四维评分卡 → 四策略 | 数据覆盖 |
| Phase 3 | 数字化与 AI 就绪度:数据画像 | 强制证据 |
| Phase 3.5 | 政策与行业动态:红利/红线/窗口 | 强制搜索 |
| Phase 3.6 | 技术成熟度锚定:雷达四环 + 成本 | 雷达验证 |
| Phase 4 | 场景推荐:5 维加权评分 → 2-3 方案 | 分项成本 |
| Phase 4.5 | 用户选择与方案确认(1 轮交互) | — |
| Phase 5 | 选定方案 7 模块实施计划 | — |
| Phase 6 | 14 章完整报告落盘 | 产物校验 |

## 目录结构

```
lj-industry-skill/
├── SKILL.md              # 主流程:Phase 0-6
├── evals/evals.json      # 行为校验
├── scripts/validate.sh   # 产物结构校验（bash 版）
├── scripts/gate.py       # 同一口径的 Python 版，插件安装时由 hook 调用；atoms 模式复核同行案例能否回指原子
├── scripts/distill_atoms.py   # 素材层 → 知识原子（只拆不改写、不补数字）
├── scripts/validate_atoms.py  # 原子校验器：效果句逐字回指 / 缺字段点名 / 单企业当行业基准一律拒绝
└── references/
    ├── framework.md                    # 落地框架
    ├── scenario-library.md             # 场景库
    ├── business-diagnostic-framework.md# 健康诊断四维评分卡
    ├── data-characteristics.md         # 就绪度数据画像
    ├── policy-search-guide.md          # 政策扫描
    ├── phase-outputs.md                # 各阶段产物口径
    ├── signals.md / cases.md           # 信号与案例
    └── user-knowledge-base/            # 用户自定义知识库
```

## 触发词

行业诊断、我们行业适合做什么 AI、企业 AI 落地、AI 场景推荐、`/lj-industry`

## 版本

随 lj-skills 套件 v2.6(2026-08-24)交付,README 补齐统一模板(此前无独立 README)。
