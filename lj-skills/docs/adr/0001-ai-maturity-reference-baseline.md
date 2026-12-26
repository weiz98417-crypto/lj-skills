# ADR 0001: AI 成熟度/自动化潜力参考系基线（C0 文献核实结果）

- 日期：2026-08-24
- 状态：已接受
- 决策人：用户（经 /implement 阶段 C0 前置步骤核实）
- 关联计划：本仓库 v2 升级计划（当时是一次性会话计划文件，未随套件交付）阶段 C0/C1/C2/C3

## Context

industry/efficiency 方法论升级依赖三个外部参考系（Gartner AI 成熟度模型、McKinsey 三档、
自动化机会评估）。v1 计划凭记忆引用（"Gartner 7 维×5 级 / McKinsey
Starters-Experimenters-Leaders（ResearchGate AIMAA）/ structure×frequency×error-cost"），
未经核实。本 ADR 记录 2026-08-24 联网核实的结果，作为 C1-C3 修订依据。

## Decision

### 1. Gartner AI Maturity Model（核实为官方正规口径）

- **5 级**（官方 toolkit）：Foundational → Emerging → Operational → Scaled → Transformational
  （第三方常见的 Awareness/Active/Operational/Systemic/Transformational 是同构别名，以官方命名为准）
- **7 维**（官方确认存在）：AI Strategy / AI Value（含 AI Product Portfolio）/
  AI Governance / AI Engineering / AI Data / AI Operating Model（aka AI Organization）/
  People & Culture
- 来源：
  - Gartner toolkit（官方页面，确认"five stages: Foundational — Ad hoc experimentation"）：https://www.gartner.com/en/chief-information-officer/research/ai-maturity-model-toolkit
  - Gartner official document 6383743（AI Maturity Assessment，确认"seven main AI capability categories: strategy, value, organization, people and..."）：https://www.gartner.com/en/documents/6383743
  - Gartner banking reprint（7 维调研细节，AI Data 各维度公认最低）：https://www.gartner.com/doc/reprints?id=1-2N18X2Y5&ct=260320&st=sb
- **C1 归并映射表（industry 5 维 ← Gartner 7 维）**：
  | industry 维度 | Gartner 维度 |
  |----------|-------------|
  | 数据 | AI Data |
  | 技术基础设施 | AI Engineering |
  | 人才 | People & Culture（技能/训练/队伍准备度；文化侧并入组织战略） |
  | 治理合规 | AI Governance |
  | 组织战略 | AI Strategy + AI Value（价值/ROI 度量）+ AI Operating Model + People & Culture 文化侧 |
- **industry 4 级锚点（对齐官方 5 级压缩）**：L1≈Foundational+Emerging、L2≈Operational、
  L3≈Scaled、L4≈Transformational（每级锚点描述照官方层级语义写）

### 2. McKinsey（修正引用：无"Starters-Experimenters-Leaders"正式标签）

核实结论：McKinsey 公开材料没有 "Starters/Experimenters/Leaders" 标签；**可证引用改为**：

- **"From adoption to impact: Three horizons of AI transformation"（2025）**：
  Horizon 1 Enablement（局部试点）→ Horizon 2 Automation（端到端跨职能自动化）→
  Horizon 3 Reinvention（工作/流程/模式按 AI 重塑）。关键数据：工作流重设计企业
  价值捕获 5.3×（32% vs 6%）；AI 流畅领导者 3.9×（35% vs 9%）；技能支持 3.3×（30% vs 9%）。
- **State of AI 2025**：88% 企业至少一个功能用 AI，仅 1/3 开始企业级规模化；2/3 仍处
  测试/POC（约等于"Starters/Experimenters"群体）；>5B 收入近半规模化 vs <100M 仅 29%；
  62% 试验 AI agent、仅 23% 规模化；高绩效（≥5% EBIT）3× 更可能做激进转型、
  3× 更可能强领导承诺、1/3 数字预算 >20% 投 AI（vs 7%）。
- 来源：
  - Three horizons（英文官方，确认 enablement/automation/reinvention 三个 horizon）：https://www.mckinsey.com/capabilities/people-and-organizational-performance/our-insights/from-adoption-to-impact-three-horizons-of-ai-transformation
  - Superagency in the workplace：https://www.mckinsey.com/capabilities/tech-and-ai/our-insights/superagency-in-the-workplace-empowering-people-to-unlock-ais-full-potential-at-work
  - Taking tech from experiment to enterprise：https://www.mckinsey.com/featured-insights/week-in-charts/taking-tech-from-experiment-to-enterprise

### 3. 自动化机会评估（C3 公式的业界依据）

- **乘积式是主流**：
  - Automation Decision Matrix：Score = Frequency × Time × Error Cost × Longevity（各 0-5）；
    >40 Automate Now / 20-40 Automate If Easy / <20 Stay Manual
  - Sista.ai：Frequency × Time × Error Cost × Feasibility——乘积式"惩罚任何单弱因子"
    （直接支持 C3 的四项乘积设计）
  - Fernside / Atlas Atlantic：1-5 分级相乘（5×5×5=125 为"自动化头彩"）
- **加权加总式**（替代方案）：2V Automation：(F×3)+(T×3)+(E×2)−(Complexity×2)+(Buy-in×2)，30+ 本季度
- **Override 否决项**（C3 建议同步引入）：高风险未验证 / 创意独特工作 / 受监管行业 /
  单点故障 / 需求快速变化 → 需 human-in-the-loop 或缓行
- 来源：
  - Atlas Atlantic（Decision Matrix + error cost 为"最被低估因子"）：https://www.atlasatlantic.co/resources/guides/what-should-i-automate-first
  - Sista.ai（乘积式论证）：https://sista.ai/it/insights/score-ai-automation-candidates
  - 2V Automation（加权式）：https://www.2vautomation.ai/blog/which-processes-to-automate/
  - Kenility（Priority Matrix，不自动化坏流程）：https://www.kenility.com/blog/stop-automating-wrong-things-smart-process-guide/
  - automation-advisor（确认 4 维乘积 frequency × time × error cost × longevity）：https://skills.salient.community/catalog/automation-advisor

## 核实方式

2026-08-24 经 anysearch CLI（`python $SUITE_ROOT/anysearch/scripts/anysearch_cli.py`）二次交叉验证，
三条核心论断（Gartner 7 维/5 级、McKinsey Three Horizons、4 维乘积式）与首次 WebSearch 结果一致。

## Consequences

- C1 归并映射表、4 级锚点、C2 权重口径、C3 公式/阈值表述全部以上述核实结果为准；
  原 v1 中 "Starters-Experimenters-Leaders（ResearchGate AIMAA）" 引用作废。
- C3 的 0.5/0.25 阈值为内部校准值（业界为 0-5 量表乘积，无可比常模），按 D2 纪律
  标注"假设（待验证）"；公式格局（乘积式）有据。
- state.json / 文档中引用此模型时以本 ADR 为准，不得再用未核实表述。
