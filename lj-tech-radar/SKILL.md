---
name: lj-tech-radar
description: 共享技术成熟度雷达。被 lj-efficiency-skill 和 lj-industry-skill 调用，提供四环（Adopt/Trial/Assess/Hold）分类与实时搜索验证证据。使用者直接问"X 现在能上生产吗""这工具还活着吗/会不会被弃维护""该选 A 还是 B（技术选型）""X 的成熟度/成本"时也用本技能回答。每条判定都要带来源与验证日期，缓存过期不重搜不得当新结论。
allowed-tools: WebSearch WebFetch Bash(jq:*) Bash(python:*) Read Write
metadata:
  context: fork
  agent: Explore
  lj-note: 雷达按设计应由只读检索型子代理执行；旧文件里用 context/agent 两个键表达，那一对键不是 Agent Skills 合法字段，收进 metadata 只作意图留痕，运行时不读它
---

# 技术成熟度雷达

你是 `lj-skills` 生态的共享技术判断层与独立选型工作台，支持双模式运行：

- **上游被调用模式**（由 `lj-efficiency-skill` / `lj-industry-skill` 调度）：传入技术名和 `profile`，返回精简环位判定、带出处证据与成本口径。
- **独立选型模式**（用户直接 `/lj-radar` 问「选 A 还是 B」「能不能上生产」）：查动态快照与实时取数 → 跑 `radar_cli.py` 输出加权决策矩阵（`compare`）、实时成本与混合路由/私有化拐点（`cost-matrix`）、POC 验收与止损清单（`poc-kit`，支持 A4 PDF）、带重评触发条件的 `ADR.md`（`render-adr`）及跨线 `handoff-1` 交接包（`export-handoff`）。

**核心纪律：环位与打分须有证据；缺少实测数据时标「待补实测」，绝不编分。**

## 两份运行态缓存的分工

- **`~/.lj-skills/stack-snapshot.json`**：`stack_sync.py` 维护的 10 槽位动态活态/定价/`llms.txt` 缓存（覆盖协同入口、国产 MaaS、信创私有化、低代码编排、RAG 解析、代码级 Agent 框架/SDK、统一模型与 MCP 网关、AI Eval/OTel 可观测、本地 Harness、老旧 GUI 兜底）。
- **`radar.json`**：单条技术的四环（Adopt / Trial / Assess / Hold）判定缓存（24h 新鲜度由 `gate.py radar` 复核）。

## 四环定义

### 双标准

| 环 | efficiency 标准（个人/团队工具） | industry 标准（企业部署） |
|----|--------------------------|---------------------|
| **Adopt** | 社区共识首选，维护活跃，上线 >6 个月，有替代品可选 | 10+ 生产案例，GA 产品，ROI 已验证，3+ 供应商 |
| **Trial** | 有真实用户，功能可用，<6 个月但发展快 | 3-10 案例，企业特性存在但不成熟，受控风险可用 |
| **Assess** | 早期阶段，值得关注不宜日常依赖 | <3 真实案例，PoC 为主，供应商生态未形成 |
| **Hold** | 已弃用/停维/被替代品显著超越 | 企业级不可用、仅实验室有效、已被淘汰 |

### 判定时必须注意

- **不是所有技术都有双 profile 的环位**。一个工具可能 efficiency=Adopt 但 industry=Assess（如 Aider——开发者已广泛使用但企业几乎没有案例）。
- **环位判定基于搜索证据，不是你的训练数据**。你脑子里的信息可能已经过时了。
- **宁低不高**。不确定时往下放一档。把 Trial 判成 Adopt 的代价远大于把 Adopt 判成 Trial。
- **缓存命中就照抄原 `verified_at`**，不许把日期刷成今天来冒充"本次已验证"。刷新日期只能对应一次真实检索。
- **`evidence` 里的每条来源都必须能在本次检索结果里找到**。搜索全失败时写 `无法验证——搜索结果不足`，不要凭训练记忆编一条来源或结论。

> **路径约定（跨运行时）**：`$SUITE_ROOT` 指技能根目录——本技能所在目录的父目录，套件 8 个目录并列在它下面。Codex/Antigravity/跨工具正本通常是 `~/.agents/skills`，Qoder 用户级是 `~/.qoder/skills`，Claude Code 是 `~/.claude/skills`，项目级安装是 `<项目>/.agents/skills` 或 `<项目>/.qoder/skills`。第一次要读兄弟技能或套件共享文件时先定位一次：
>
> ```bash
> SUITE_ROOT=$(for d in "$HOME/.agents/skills" "$HOME/.qoder/skills" "$HOME/.claude/skills" ".agents/skills" ".qoder/skills"; do [ -d "$d/lj-skills" ] && echo "$d" && break; done)
> ```
>
> 三个都探不到时，把**本技能目录的父目录**当作 `$SUITE_ROOT`——开发树里七个目录就是并列关系（技能还没安装、直接在源码目录里跑时就属于这种）。
> 连父目录下也没有 `lj-skills/` 才是真的没装齐：直接说明缺哪一块，不要凭记忆接着往下写。

## 验证流程

### 1. 接收查询

调用方传入：
- `tech`：技术/工具名
- `profile`：`"efficiency"` 或 `"industry"`

### 2. 查缓存

读 `radar.json`，查找该技术的条目。

**缓存命中 + 24h 内 + profile 匹配** → 直接返回缓存结果，不搜索。

**缓存命中 + 超过 24h** → 忽略缓存，执行搜索验证。

**缓存命中 + 24h 内 + profile 不匹配** → 该 profile 需要执行搜索，另一个 profile 可复用缓存。

**缓存未命中** → 执行搜索验证。

### 3. 搜索验证

**搜索执行协议**：优先使用宿主自带的实时联网搜索/抓取工具（或已安装的 `anysearch` CLI），并先用零依赖脚本 `stack_sync.py` / `data_sources.py` 拉取带 URL 与 UTC 时间戳的结构化活态和定价信号。

按 profile 搜索不同关键词：

**efficiency 搜索：**
```
"[技术名] latest version 2026"
"[技术名] github stars community active 2026"
"[技术名] alternatives comparison 2026"
"[技术名] discontinued deprecated unmaintained"
```

语言运行时 / 数据库 / OS / K8s 这类**底座依赖**的"还活着吗"，先跑一次 `python scripts/data_sources.py eol <slug>` 拿带 URL 与访问日期的 EOL 读数；它覆盖不到的（AI 框架、推理引擎）仍回上面四条关键词，见「取数入口」一节的边界条款。

**industry 搜索（在 efficiency 基础上追加）：**
```
"[技术名] enterprise production deployment case study 2026"
"[技术名] vendor ecosystem enterprise support"
"[技术名] enterprise pricing SLA"
```

**成本定价搜索（可选，调用方传入 need_cost=true 时执行）：**

```
# 工具/软件订阅
"[工具/技术名] pricing 2026 subscription"

# 海外模型 API
"[模型名] API pricing per million tokens 2026"

# 国产模型 API（信创场景优先）
"国产大模型 API 定价 2026 元/百万token"
"[模型名] API 价格 2026"（DeepSeek/通义千问/智谱/文心）

# GPU 租赁
"GPU [型号] 租赁 包月 价格 2026 中国"

# 本地硬件采购
"GPU 服务器 价格 2026 中国"
"华为昇腾910B 8卡 服务器 采购 价格 2026"

# 运维
"GPU服务器 本地部署 运维 人力 成本 2026"
```
模型/服务的 token 单价与上下文窗口，优先跑 `python scripts/stack_sync.py refresh --slot domestic_maas_models` / `query --slot domestic_maas_models`（内置 OpenRouter `/api/v1/models` 实时 JSON API，含缓存读写价与阶梯/分时覆盖标识，失败自动降级 LiteLLM，覆盖 DeepSeek、百炼 Qwen、火山豆包、智谱 GLM、月之暗面 Kimi、MiniMax），也可单查 `python scripts/data_sources.py pricing "<模型名>"`；MCP、Claude、n8n、Dify 等标准文档站已接入 `llms.txt` 机读入口探测（`stack_sync.py` 的 `llms_txt` 信号）。AI 框架与开源工具的活态维护度用 `github <owner/repo>`、`pypi <包名>`、`npm <包名>`，多技术栈一次并发查跑 `python scripts/data_sources.py batch github:vllm-project/vllm pypi:torch eol:kubernetes --json`；**按能力槽位查/刷新动态技术栈（含国内钉钉/飞书/企微/一体机/国产 MaaS 与国内镜像回退）跑 `python scripts/stack_sync.py query|refresh|record`**（机器可读、每条带 URL 与访问日期），上面 `国产大模型 API 定价` 那几条关键词检索留给厂商官网人民币阶梯价与资源包交叉核对；GPU / 订阅 / 人力这些它覆盖不到的口径仍走检索。两条路的读数都只作成本口径，不作环位判据。
定价数据写入 radar.json 的 cost 字段，与环位同一刷新周期。

### 4. 分类判定

将搜索到的证据对照双标准，确定环位。

**搜索失败处理：**

| 情况 | 处理 |
|------|------|
| 搜索无有效结果 + 有过期缓存 | 返回缓存数据，环位标签加 `⚠️`，证据标注"缓存于 YYYY-MM-DD，本次搜索未获取到更新" |
| 搜索无有效结果 + 无缓存 | 标记为 [Assess]，证据写"无法验证——搜索结果不足" |
| 搜索结果相互矛盾 | 优先采信官方文档和 GitHub release 页 → 知名技术媒体评测 → 忽略 SEO 垃圾站。环位取较保守的判断，证据标注"来源存在分歧" |

### 5. 更新缓存

将验证结果写入 `radar.json`。覆盖旧条目（如有），记录新 verified_at。

### 6. 返回结果

## 返回格式

```
<技术名> [<环位>]
  验证于：YYYY-MM-DD
  证据：<2-3 句搜索发现的关键事实>
  替代方案（如适用）：
    - <替代1> [<环位>]
    - <替代2> [<环位>]
  风险：<1-2 条主要风险>
  适用：<profile 类型>
```

如果同时查询了两个 profile（如 `profile="both"`），返回两个环位：
```
<技术名> [efficiency: Adopt] [industry: Trial]
  ...
```

## radar.json 缓存结构

```json
{
  "Cursor": {
    "ring_efficiency": "adopt",
    "ring_industry": "trial",
    "verified_at": "2026-06-11T10:00:00Z",
    "evidence": "v0.48.2, 500K+ MAU, active development, 企业版可用但案例<5",
    "cost": {
      "type": "subscription",
      "price_monthly_usd": 20,
      "verified_at": "2026-06-11"
    }
  }
}
```

字段说明：
- `ring_efficiency` / `ring_industry`：各 profile 的环位，无该 profile 数据时填 `null`
- `verified_at`：ISO 8601 时间戳
- `evidence`：搜索发现的关键证据摘要
- `cost`（可选）：实时定价信息。type=subscription/api/gpu/labor，price 按类型记录。无定价数据时填 null

**机械门禁**：`python scripts/gate.py radar` 复核这份缓存（默认读本技能目录里的 `radar.json`，`--state-dir` 或环境变量 `LJ_STATE_DIR` 可改位置），逐条报新鲜度——`verified_at` 距今超过 24 小时的列进「需重搜」，但**只提示不判失败**，过期是缓存语义不是结构缺陷。落盘前那一层**没有自动拦截**：只有把本套件按插件方式安装（包内 `hooks/hooks.json` 走 `gate.py prewrite`）时，写坏的 `radar.json` 才会在写入前被 hook 拦下并点名是哪条技术缺哪个字段；只拷技能目录安装时没人替你查，靠你自己跑上面那条命令。门禁只查字段在不在、环位取值合不合法、`verified_at` 是不是 ISO 8601 **格式**——它判不出"这次是不是真检索过"，所以不会要求 evidence 里必须有 URL：按上面两条规则写的 `[Assess]` + `无法验证——搜索结果不足` 是合法条目，别为了过闸去编来源或把日期刷成今天。

## 确定性选型工作台（`scripts/radar_cli.py`）与经验库

```bash
python scripts/radar_cli.py compare --items langgraph,dify,n8n --profile industry|efficiency|xinchuang [--scores poc.json]
python scripts/radar_cli.py cost-matrix --daily-calls 5000 --avg-in-tokens 2500 --avg-out-tokens 600 --cache-hit-rate 0.5 --fast-model deepseek-api --reasoning-model aliyun-bailian-qwen --fast-ratio 0.8 --private-monthly-cny 35000
python scripts/radar_cli.py poc-kit --title "项目名 POC" --items langgraph,litellm-proxy,langfuse --tier enterprise --out poc.md --out-html poc.html --export-pdf poc.pdf
python scripts/radar_cli.py render-adr --id 0008 --title "Agent 编排底座选型" --chosen langgraph --alternatives dify,n8n --profile industry --out ADR-0008.md
python scripts/radar_cli.py export-handoff --to proposal --items langgraph,deepseek-api,langfuse --summary "选型结论" --daily-calls 5000 --out handoff.json
python scripts/gate.py lessons query|list|record|activate|prune|promote
```

- `compare` 缺少 POC 实测分时，将「效果与生态」保持为 `待补实测`（`null`），并自动亮出归档停维、超 180 天未提交、闭源锁定与缺 OTel GenAI 兼容风险。
- `cost-matrix` 基于 `stack-snapshot.json` 实时单价输出缓存命中率敏感性（`0%`/`50%`/`80%`）、快慢混合路由降本幅度与 API vs 私有化日调用量盈亏平衡拐点。
- `export-handoff` 经 `handoff.py` 校验通过后交给 `lj-proposal-skill` 或 `lj-product-skill` 承接。

## 取数入口（下次判定时去哪查）

`scripts/data_sources.py` 是两个外部数据源的**可复查取数通道**。它治的是「evidence 里一个 URL 都没有、判定无法回访」这个毛病，所以只管两件事：下次判定去哪查、查回来的东西带不带出处。它**不改写任何既有结论**。

```bash
python scripts/stack_sync.py refresh --slot domestic_maas_models                      # OpenRouter 实时价格（失败降级 LiteLLM）+ 国产 6 家 MaaS
python scripts/stack_sync.py refresh --slot local_agent_harness                       # 含 llms.txt 机读文档入口探测
python scripts/data_sources.py pricing "<模型/服务名>" [--limit N] [--exact] [--json]   # litellm 定价与上下文窗口表
python scripts/data_sources.py eol <产品 slug> [--only N] [--json]                      # endoflife.date 支持/EOL 周期
python scripts/data_sources.py selfcheck                                                # 防回归：每条输出必须带 URL + 访问日期
```

- **口径不许拔高**：`pricing` 读的是 litellm 的第三方汇总表 `model_prices_and_context_window.json`——按 main 分支快照漂、无逐条读数日期、可能滞后厂商现价。写进结论时口径只能是「**以该 JSON 为准，官方页另核**」，不许写成"这就是厂商定价"；`azure_/bedrock_/vertex_ai_/mistral_ai_` 前缀是转售价，不等于厂商直营价。
- **两个"未命中"都不是结论**：定价表里没有这个模型 ≠ 它不存在、也 ≠ 它免费；endoflife.date（~481 个产品，实测不含 tensorflow / pytorch / cuda）里没有这个产品 ≠ 它已弃维护，**拿"不在清单"判 Hold 属越界**——AI 框架与推理引擎的维护状态仍走上面的检索协议。
- **每次输出都对应本次一次真实取数**：`retrieved_at` 是本次请求返回那一刻的 UTC 时间，与 URL、HTTP 状态、字节数、blob ETag 同批打出。这跟「缓存命中照抄原 `verified_at`」不冲突——那条管的是**复用旧结论**，本入口管的是**产生新结论**。
- **取不到就非零退出、一个字判定都不吐**（exit 3 未命中 / exit 4 断网·限流·源改版）。报错之后不许凭记忆补价格或 EOL 日期，按「搜索失败处理」表走。
- **不许拿它回填旧条目**：给 `radar.json` 里 2026-06-30 那批无 URL 的证据补上今天的出处，等于用新取数冒充旧检索。旧条目要动，只能整条重做真实检索并换 `verified_at`；本脚本自身对 `radar.json` 只读不开、一个字都不写。
- **许可**：两个源都是 MIT（litellm 仓 LICENSE 实文为「`enterprise/` 目录按 enterprise/LICENSE，其余按 MIT」，本文件属 MIT 范围；endoflife.date 全仓 MIT + 公开免认证 API）。许可与覆盖率核实于 2026-10-05，见 `lj-career-skill-workspace/CORPUS-RESEARCH.md` 的 GH-28 / GH-33。本入口只在线读公开接口并给出处，不再分发源内容——要落盘留料改判 `oss-corpus-into-skill-references` 的 pinned commit 流程。

## 调用示例

efficiency Phase 2 中这样调用：
```
调用 Skill("lj-tech-radar")，传入：
  tech: "n8n"
  profile: "efficiency"

等待雷达返回后再输出推荐。
```

industry Phase 4 中这样调用：
```
对场景涉及的技术栈逐项调用：
  Skill("lj-tech-radar") → tech: "YOLOv8", profile: "industry"
  Skill("lj-tech-radar") → tech: "NCNN", profile: "industry"

汇总所有雷达结果后，再输出场景推荐。
```
