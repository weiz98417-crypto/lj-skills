# 📄 lj-proposal-skill — 提案生成

> 分析结果 → 领导的语言。先出一页纸(30 秒能拍板),再生成 14 章完整立项报告,最后附反对问题预案——进会议室就有弹药。

## 总览

```mermaid
flowchart TD
    A[输入:诊断结果 / 上传材料 / 粘贴文本 / 从零开始] --> B[Step 1 输入识别<br/>五种输入模式]
    B --> C[Step 2 读者定向<br/>CEO / CTO / 财务 / 业务 → 话术不同]
    C --> D{Step 2.5 国企?}
    D -->|是| E[政治账 + 经济账双轨<br/>六维评估 · 一利五率对表 · 退出机制]
    D -->|否| F[Step 3 一页纸决策摘要<br/>痛点量化 · 投入分项 · 三场景 ROI · 风险]
    E --> F
    F --> G[Step 4 反对问题预案<br/>5 个问题 + 应对话术 · 基于一页纸数据生成]
    G --> H[Step 5 完整报告<br/>一页纸置顶 · 14 章 · 附录含反对预案]
```

## 产出物

| 产出 | 形态 | 用途 |
|------|------|------|
| **一页纸决策摘要**(核心,先出) | 可打印 A4 | 领导 30 秒决定批不批:痛点量化、投入分项、三场景 ROI、回本时间、风险+退出条件、同行对标 |
| **完整立项报告** | 14 章 | 立项留档,一页纸放最前面 |
| **反对问题预案**(附录) | 5 问 + 话术 | 进会议室前演练弹药 |
| **国企双账** | 追加模块 | 政治账六维、一利五率对表、退出机制 |

## 核心公理

1. 领导不关心技术,关心结果 2. 数字比形容词有说服力 3. 不做 AI 的代价必须说 4. 方案要小步快跑 5. 申请事项要具体

## 目录结构

```
lj-proposal-skill/
├── SKILL.md              # 主流程:Step 1-5
├── evals/evals.json      # 行为校验
├── scripts/validate.sh   # 一页纸结构校验（bash 版）
├── scripts/gate.py       # 同一口径的 Python 版，插件安装时由 hook 调用
└── references/
    ├── one-page-template.md     # 一页纸模板
    ├── reader-playbook.md       # 四角色定向话术
    ├── objection-handbook.md    # 反对问题弹药库
    ├── roi-calculator.md        # ROI 计算
    ├── industry-benchmarks.md   # 同行对标
    ├── soe-checklist.md         # 国企双账清单
    ├── change-management.md     # 变革管理
    └── proposal-templates.md    # 完整报告模板
```

## 触发词

提案、立项、汇报、给领导看、生成提案、`/lj-proposal`

## 版本

随 lj-skills 套件 v2.6(2026-08-24)交付,README 补齐统一模板(此前无独立 README)。
