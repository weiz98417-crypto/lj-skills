# AI 提效能力槽位与选型判据（慢变量指南 · 2026+）

> **核心纪律：本文件只存「慢变的架构槽位、选型判据与国内约束」，绝不写死模型版本号、具体订阅价和静态榜单。**
> 自动化通道已接入 OpenRouter `/api/v1/models`（含缓存读写价与阶梯/分时覆盖标识，失败自动降级 LiteLLM，覆盖 DeepSeek、百炼 Qwen、火山豆包、智谱 GLM、月之暗面 Kimi、MiniMax）及 `llms.txt` 机读文档探测。每次推荐具体工具或报价前，先通过共享动态技术栈底座查询最新活态读数：
> ```bash
> python $SUITE_ROOT/lj-tech-radar/scripts/stack_sync.py query --slot all
> python $SUITE_ROOT/lj-tech-radar/scripts/stack_sync.py refresh --slot <槽位名>
> ```
> 闭源国内平台（钉钉/飞书/企微/扣子/百炼/火山方舟/一体机）按返回的 `verify_query` 走实时搜索核验，核实后可用 `stack_sync.py record` 带 URL 与 UTC 时间戳沉淀进本地快照。

---

## 一、2026+ 执行闭环分层（L1–L5）

| 层级 | 名称 | 核心问题 | 典型能力槽位 | 适用边界 |
|---|---|---|---|---|
| **L1** | 嵌入式单点增强 | "把 AI 塞进我每天已经打开的工具里" | 办公套件/IDE 内置 AI | 零搭建成本，不改流程 |
| **L2** | 确定性管道 + AI 节点 | "80% 规则走确定性管道，20% 语义走小模型" | `workflow_agent_orchestration` / `domestic_collab_portal` | 高频重复、结构清晰 |
| **L3** | 活态知识与技能资产化 | "SOP 变成可复用 `SKILL.md`，复杂文档能准确回源" | `local_agent_harness` / `doc_parsing_rag` | 复杂 PDF/表格解析、多人复用经验 |
| **L4** | 受控自主执行 Harness | "打通本地与跨系统执行，同时管住权限与验收" | `local_agent_harness` + `legacy_gui_fallback` | 有 API 走 MCP，无 API 走 Computer Use 兜底 + 人工审批门 |
| **L5** | 组织级多智能体协同与治理 | "把个人碎时间传导进部门 SLA 与利润表" | `domestic_collab_portal` + `private_xinchuang_appliance` | 跨部门权限隔离、混合路由、Shadow AI 纳管 |

---

## 二、国内真实宿主与部署形态选型矩阵

### 2.1 按使用者真实运行宿主选交付形态（严禁对非技术业务人员硬推 Python 栈）

| 使用者画像 | 优先宿主 | 编译器目标（`scaffold_gen.py compile --host`） |
|---|---|---|
| 运营 / 销售 / 财务 / HR / 行政 | 飞书多维表格、钉钉 AI 表格、企业微信、扣子（Coze） | `--host feishu` / `dingtalk` / `coze`（产出配置卡 + Excel 评测/基线表） |
| 轻技术团队 / 自动化维护者 | Dify、n8n | `--host dify` / `n8n`（产出可导入 YAML / JSON + CSV 评测表） |
| 开发者 / 重度 AI 知识工作者 | Claude Code / Qoder / Antigravity / OpenClaw / Cursor | `--host agent` / `python`（产出专属 `SKILL.md` + 确定性脚本 + MCP 模板 + 自动 Eval） |

### 2.2 按数据安全与信创约束选部署形态

| 安全与合规级别 | 部署路径 | 关键核验点 |
|---|---|---|
| 公开 / 个人脱敏数据 | 国内公有云 MaaS（人民币按量/峰谷/缓存） | 核实最新人民币单价与上下文缓存规则 |
| 企业一般内部数据 | 企业版协同入口（钉钉/飞书/企微）或专享 VPC | 核实数据不用于训练承诺、日志留痕天数与组织权限透传 |
| 机密 / 强合规（金融/制造/政企） | 私有化自建（Dify + RAGFlow/FastGPT + vLLM/SGLang）或**国产算力大模型一体机** | 先跑 `readiness_calc.py unit-econ` 核对固定摊销临界月任务量，避免低频倒挂 |
| 物理隔离内网（Air-Gapped） | 离线一体机 / 本地模型推理 + 内网知识库 | 明确放弃依赖公网 API 的插件，全面审计本地 MCP |

---

## 三、能力槽位索引（对应 `lj-tech-radar/stack-catalog.json`）

| 槽位 ID | 解决什么问题 | 选型硬判据 |
|---|---|---|
| `domestic_collab_portal` | 国内 IM / 审批 / 团队智能体入口 | 是否复用现有组织架构与审批流（钉钉 / 飞书 / 企微） |
| `domestic_maas_models` | 国产大模型与分层路由 | 快模型/主力/推理分层比例、Prompt Caching、人民币口径 |
| `private_xinchuang_appliance` | 私有化与信创软硬一体 | 信创适配成本、运维人力、固定摊销临界任务量 |
| `workflow_agent_orchestration` | 确定性流程与低代码编排 | 是否支持代码节点、失败重试、审计日志、私有部署 |
| `doc_parsing_rag` | 复杂文档深度解析与检索 | 先跑 `doc-probe`：扫描件/复杂跨页表格高 → 选深度版面解析（RAGFlow 等）+ 行级权限 |
| `local_agent_harness` | 本地通用执行工作台 | 是否原生支持 `SKILL.md` + MCP + Hooks 拦截 |
| `legacy_gui_fallback` | 无 API 老旧系统（用友/金蝶/泛微/政务网） | 优先 MCP/API，无接口才用 Computer Use / RPA；涉及资金/税务/停机禁自动提交 |

---

## 四、确定性代码 vs. AI 节点拆分原则

设计任何工作流时，先逐环节剥离不需要大模型的工作：
- **确定性代码/表格公式（0 Token、0 幻觉）**：数据拉取、去重、正则清洗、金额计算、格式校验、状态回写；
- **廉价快模型**：工单分类、意图路由、实体抽取、多语言翻译；
- **主力/推理模型**：复杂非结构化综合分析、方案起草、跨源矛盾发现（默认产出草稿态）；
- **人工拍板（R3 审批门）**：对外发送、资金/合同变更、批量覆盖生产数据、不可逆删除。

---

## 五、公开样板检索（P1.5「有参考样板」因子）

判断是否有成熟样板前，先检索对应公开模板库并附可点击链接：
- n8n 公开模板库：`n8n.io/workflows`
- Dify / Coze（扣子）官方应用与工作流模板市场
- 飞书多维表格 / 钉钉 AI 表格官方行业模板中心
- T1/T2 官方实践案例或本地 `atoms-workflow-ai.jsonl`（通过 `python scripts/gate.py query` 检索）
