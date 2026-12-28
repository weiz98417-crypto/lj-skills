# lj-skills · AI 提效与落地技能套件 v2.15.0

> 不知道自己行业该做什么 AI？先做诊断，再出方案，最后写一页纸给领导批——全在这套工具里。
> 今天做到一半，明天 `/lj-restore` 接着做。
> 用户求职：简历一条龙 + 面试教练,`/lj-career`。
>
> **现状 v2.15.0**：新增按需本地落地铁证存档回源（`grounding.py --hydrate` 与 `--active-only`，遵守 ADR 0002 不进 Git/交付包）+ 单域名故障熔断与 7 天退避（`atoms_refresh.py` / `auto_refresh.py`）+ 清理 10 条吉林串页错配重复条目 · SWR 后台无感自动保鲜（`auto_refresh.py` 原子锁/冷却/脱离进程 + `~/.lj-skills/atoms-overlay.json` 运行态叠加层，`lj-gate.py session-check`、`atoms_query.py` 与 `stack_sync.py` 双入口零阻塞触发，不破坏 `skills-lock.json` 哈希锁）· 内容级自动探活续期引擎（`atoms_refresh.py`：PDF Range `%PDF-` 校验、条件请求 `304`、HTML 软 404 拦截与正文锚点核验、老旧政务网 `http_fallback` 强制锚点、静态公文/PDF 年度 `365d` 分级 TTL、`--overlay`/`--merge-overlay` 与失败自动回滚）· `lj-career-skill` 接入共享经验库 `lessons_store.py`（`gate.py lessons` 透传、`resume_qa.py` 与 `retry_scheduler.py` 支持 `--record-lessons` 与活跃护栏回显）· 动态价格底座与快慢变量分家（`stack_sync.py` 接入 OpenRouter `/api/v1/models` 实时价格与缓存/阶梯标识 + LiteLLM 自动降级覆盖 DeepSeek/百炼 Qwen/火山豆包/智谱 GLM/Kimi/MiniMax + MCP/Claude/n8n/Dify `llms.txt` 探测；`lj-efficiency-skill` 退役 202 条快变价格碎片、保留 28 条季度复核慢变量规律与采购参照；`atoms_query.py` 默认屏蔽 `retired` 并按线分档 `ATOM_FLOORS`）· 结构性根治契约落差（`stack_sync.summarize_snapshot` 单一权威快照层、`lessons_store.resolve_source_repo` 源码仓隔离晋升、`proposal_cli` 无损交接 + `--roi-input` + `.lj/roi_result.json` 真值核验、`upgrade.py` 通道隔离与完整受管集回滚、`build-plugin.py verify_hooks_schema` 宿主 Hook 契约门禁）· `lj-proposal-skill` 投委会与央国企双线评审引擎（`proposal_cli.py init|checkpoint|scaffold|verify|lessons` 无损承接 `handoff.json`，`roi_calc.py` 统一分母 + NPV/IRR + Agent 多轮 Token/HITL Full TCO + 单次成功交付成本 + 90 天分期拨款敞口，`export_pdf.py --theme exec` 高管看板版 A4 PDF）· 双层自更新与经验演进底座（`upgrade.py` 事务镜像、`skills-lock.json` 哈希校验、装后体检失败自动回滚 + `lessons_store.py` 隔离经验库、跨项目升格、TTL 退场与门禁晋升 + `lj-gate.py session-check` 启动只读提醒 + `/lj-*` 斜杠命令薄壳）· `lj-product-skill` Spec-Driven 双模引擎（`product_cli.py init|compile-spec|promote|archive|verify|lessons`，OpenSpec 原生编译、大小写不敏感验收校验、可点击 HTML 原型、动态技术栈鲜活度与反漂移门禁）· 动态技术栈同步底座（`lj-tech-radar/stack-catalog.json` + `stack_sync.py`，`LJ_STACK_SNAPSHOT` 解耦、GitHub `releases.atom` 无 Token 降级、PEP 691、消费 `pricing_key`、支持 `GITHUB_TOKEN` 与 `--skip-fresh`）· `lj-efficiency-skill` 多宿主资产编译器与质量门禁（`scaffold_gen.py compile|verify`，国内审批卡片与字段表模板、中文 slug 防碰撞、CSV UTF-8 BOM、`calc_roi.py` 三档口径与净收益核算）· `lj-industry-skill` 快慢双轨（`gate.py` 正式兼容 `track=fast`）+ 人民币单位经济与 PDF 复杂度探针（`readiness_calc.py`）+ R0–R3 治理与国内 PII/零数据留存验收包（`governance_pack.py` B2B/B2C 分型、`--strict-eval`）· 单进程声明式机械门禁（`lj-gate.py`，Windows `.cmd` 单次启动）· 零依赖两段式原子检索层（`atoms_query.py`）· 跨线交接契约（`handoff.py`）· 雷达多源并发取数（`data_sources.py`）· 确定性计算与交付脚本（`roi_calc.py` / `export_pdf.py` / `resume_qa.py` / `retry_scheduler.py` / `anti-escape`）· 参照完整性线性索引（`refcheck.py`）· 并发全套体检（`audit.py`）· 官方技能规范对照（`spec_lint.py`）· 措辞规则进数据（`prose_lint.py`，作用域限定 `lj-*`）· 跨运行时安装（`$SUITE_ROOT` 约定，见 `docs/INSTALL.md`）

---

## 架构总览

```
lj-skills/               ← 调度器
lj-tech-radar/           ← 共享技术雷达（四环·缓存·cost）
lj-efficiency-skill/     ← 提效诊断（个人/团队）
lj-industry-skill/       ← 行业诊断（企业落地）
lj-proposal-skill/       ← 提案生成（向上汇报）
lj-product-skill/        ← 产品文档教练（边做边教）
lj-career-skill/         ← 求职教练（简历+面试一条龙）
lj-ui-copy-skill/        ← UI 微文案减法审查（Critic Pass）
```

## 快捷命令

| 命令 | 功能 |
|------|------|
| `/lj` | 统一入口，自动分流 |
| `/lj-efficiency` | 提效诊断——我的工作哪些能用 AI |
| `/lj-industry` | 行业分析——我们行业适合做什么 AI |
| `/lj-proposal` | 生成提案——把分析结果变成领导会批的材料 |
| `/lj-product` | 产品文档——全套规划文档 边做边教 |
| `/lj-career` | 求职一条龙——简历指导/制作/优化 + 面试教练 |
| `/lj-radar` | 技术成熟度雷达与动态选型核验 |
| `/lj-upgrade` | 检查、安全更新或回滚 lj-skills 技能套件 |
| `/lj-save` | 保存进度 |
| `/lj-restore` | 继续上次的诊断 |
| `/lj-report` | 合并多次存档成报告 |

---

## 套件能力

### lj-skills — 调度器

统一入口。听懂用户意图 → 分流到 efficiency/industry/proposal → 跨模块衔接。

每个 Phase 完成后根据产出信号给出智能建议，不硬推固定流程。支持跨会话状态管理。

### lj-tech-radar — 共享技术雷达

不直接对用户暴露。被 efficiency 和 industry 内部调用。

- 双标准四环分类（Adopt/Trial/Assess/Hold）
- 运行时实时搜索验证
- radar.json 24h 缓存
- 搜索失败自动降级
- 成本定价字段（API/GPU/人力）

### lj-efficiency-skill — 提效诊断

**你遇到的情况**：感觉工作很忙，但说不清哪个环节最该用 AI。试了几个工具，要么不匹配要么不会搭。

**诊断师怎么帮你**：先拆解你的工作流，用"四项判断法则"找到 AI 最适合切入的 2-3 个环节，然后按 L1-L5 五级架构设计具体的工具方案（用现成 SaaS 还是自己搭？），最后给出一份本周就能启动的实施路线图。每条工具推荐都经过雷达实时验证——不是写死在文档里的过期清单。

**诊断旅程**：
```
Phase 0  检测环境 → 判断诊断深度
Phase 1  拆解工作流 → 对标同类岗位的自动化实践 → 找到改造点
Phase 2  设计工具架构 → 雷达实时验证每个推荐 → 标注环位+成本
Phase 3  输出路线图 → MVP 两周做什么 → 建设期做什么 → 今天第一步
```

**典型产出**：一份工作流 AI 化诊断报告 + L1-L5 工具架构方案 + 分阶段实施路线图 + 工具订阅成本估算。

### lj-industry-skill — 行业诊断

**你遇到的情况**：公司想上 AI，但不知道从哪开始。行业里有人说"训练大模型"、有人说"上 Agent"、有人说"先买 GPU"——没人能告诉你哪个是对的，以及为什么。

**诊断师怎么帮你**：像拿手术刀一样切掉伪场景，留下能落地的。从行业定位开始（实时搜索验证 AI 渗透率），到业务健康诊断（公司现在该激进投入还是止血降本？），到就绪度评估（数据和团队扛得住什么级别的方案），最后给出 2-3 个打分排名的产品方案，每个都标注底层技术的实时成熟度。

**诊断旅程**：
```
Phase 0    检测环境 → 判断能接多少企业数据源
Phase 1    行业定位 → 实时搜索行业 AI 趋势和渗透率
Phase 2    业务理解 → 找到信息密度最高的 AI 切入点
Phase 2.5  健康诊断 → 四维评分卡 → 激进/集中/精准/止血策略
Phase 3    就绪度评估 → 数据画像 → 推荐技术路径
Phase 3.5  政策扫描 → 红利/红线/预算窗口
Phase 3.6  技术锚定 → 雷达逐项验证 → Adopt/Trial/Assess/Hold
Phase 4    场景推荐 → 5 维加权评分 → 2-3 个产品方案 + 分项成本
Phase 5    7 模块实施计划（用户选定方案后）
Phase 6    14 章完整报告
```

**典型产出**：行业 AI 落地诊断报告（含就绪度、场景排名、产品方案、分项成本估算）。所有推荐带实时验证来源。敢说"这个场景别做"，也敢说"这个场景立刻启动"。

### lj-proposal-skill — 提案生成

**你遇到的情况**：分析做完了，方案也想好了。现在要写汇报材料给领导看——但你写的"用 RAG+向量数据库搭建知识库"，领导看完问"要多少钱？能省多少？不做会怎样？"你发现技术方案和决策者需要的东西之间有一道鸿沟。

**商业翻译怎么帮你**：不是再写一份技术方案，而是把分析结果翻译成领导的语言。先出**一页纸**——痛点量化、投入分项、三场景 ROI、回本时间、风险+退出条件、同行对标。领导 30 秒能决定批不批。再生成完整 14 章立项报告。最后附上**反对问题预案**——领导可能问的 5 个问题及应对话术，让你进会议室就有弹药。

**生成旅程**：
```
Step 1   输入 → 从 efficiency/industry 诊断导入 / 上传材料 / 粘贴文本 / 从零开始
Step 2   定向 → 给 CEO 看还是 CTO 看？话术完全不同
Step 2.5 国企？→ 激活政治账+经济账双轨模式
Step 3   一页纸 → 立即出·含雷达验证和实时成本·先给你确认
Step 4   弹药库 → 5 个反对问题+应对话术·基于一页纸数据生成
Step 5   完整报告 → 一页纸放最前面·14 章·附录含反对预案
```

**典型产出**：一页纸决策摘要（可打印 A4）+ 完整立项报告（14 章）+ 反对问题预案附录。国企额外包含政治账六维评估、一利五率对表、退出机制。

### lj-product-skill — 产品文档教练

**你遇到的情况**：产品想法在脑子里，但没成文。要么不知道怎么开始，要么写出来自己都说不清逻辑。

**教练怎么帮你**：边做边教。三种入口（新建 / 续跑（文档即状态）/ 引导修订（丢文档→三维评审→逐处修订）），四阶段主线（市场洞察与战略定位 → 用户与价值定义 → 验证与商业模式 → 产品设计），单篇文档走六步循环（讲→采→查→写→验→冻），36 份写作模板兜底。产出是**事前决策记录**——每篇文档用"讲清楚→采缺口→查来源→写落盘→双 Agent 验→冻"六步冻结。

**典型产出**：`00-立项简报.md` 起的一套编号产品文档 + 素材索引 + 检查点登记。

### lj-career-skill — 求职教练（简历+面试一条龙）

**你遇到的情况**：简历写得单薄或注水撑不住追问，面试不知道从哪准备，死过的题下次还死。

**教练怎么帮你**：材料进场先判路线——简历环 A（证据还原九段链分清个人/AI 动作 → 指导五段式改写+强动词审计 → 制作 18 套模板选型 HTML+Print QA → 优化只给三条诚实路径），共享主张—证据账本（state-claims.json：强主张逐条 原始事实/表述/责任级/确认状态/边界，外部核实可翻状态）；面试环 B 从账本出追问——一问一诊（方向档+岗位类）→ 匹配度报告+破绽点清单（=必考题）→ 四模式（训练即时点评 / 全真零点评 / 预测题集标来源意图 / 复练变体题）→ 四象限复盘+复练队列+跨场次档案。题库来源：ai-engineering-interview-questions（Apache-2.0，492 题蒸馏）+ 旧 interview-coach 13 资产并入。

**典型产出**：可编辑简历 HTML（18 套模板选型）+ 主张—证据账本 + 匹配度报告 + 破绽点清单（必考题）+ 逐题点评训练记录 + 复练队列 + 跨场次复盘档案。

---

## 可靠性保障

每个 Phase/Step 开头包含三层约束，防止 Agent 跳步或偷懒：

```
⚠️ 硬约束：不可跳过的强制条件
最小产出：即使偷懒也必须交付的字段
完成后自检：□ 字段1 □ 字段2 □ 字段3
```

关键操作（雷达调用、实时搜索）全部配置 fallback 机制：
- 一次失败 → 自动重试
- 两次失败 → 使用过期缓存（标注⚠️）
- 无缓存 → 明确标注"验证暂时不可用"

---

## 数据流

```
用户
  ↓
lj-skills（调度分流）
  ├─→ lj-efficiency-skill → lj-tech-radar（工具验证）
  │       ↓                    ↓
  │   提效报告             radar.json 缓存
  │
  ├─→ lj-industry-skill → lj-tech-radar（技术验证）
  │       ↓                    ↓
  │   诊断报告             radar.json 缓存
  │
  ├─→ lj-proposal-skill → lj-tech-radar（标注验证）
  │       ↓                    ↓
  │   立项提案             radar.json 缓存
  │
  ├─→ lj-product-skill（产品文档·边做边教）
  │       ↓
  │   事前决策记录
  │
  └─→ lj-career-skill（求职一条龙·自成闭环）
          ↓
      简历 HTML + 主张—证据账本 + 匹配度报告 + 复盘档案
```

所有实时验证（实时搜索、雷达调用、成本搜索）由各 skill 独立执行，不依赖上游是否已完成。

---

## 安装

```bash
# 1. 打包（产出 dist/{qoder,claude}/lj-skills 与交付 zip）
python lj-skills/scripts/build-plugin.py build --zip

# 2. 装技能目录 —— 按你用的运行时选一个目标
#    Qoder：~/.qoder/skills/  或  <项目>/.qoder/skills/
#    Claude Code：~/.claude/skills/
python lj-skills/scripts/build-plugin.py install --runtime qoder      # 只拷技能，逐文件比 hash

# 3. 想要"写坏档案会被当场拦下"，必须再装 hooks（见 docs/INSTALL.md 第 2 节；hooks 只在**新会话**生效）
```

别用 `cp -r lj-*` 这种通配安装——它会把 `lj-career-skill-workspace/` 等开发工作区一起拷进技能目录。用上面的 `install`，它只拷七个技能目录，且覆盖前会报"内容与包不一致"的文件。

无外部依赖，仅需系统自带 bash + python3（无 python3 的机器回退 python）；macOS 需 `brew install jq`（Windows 的 Git Bash 通常已带）。MCP 为可选增强，无 MCP 时自动降级为对话+文件+搜索模式。

---

## 版本历史

- **v2.8.2**（2026-09-07）：菜单收敛——删除 `/lj-interview` 旧名别名命令（v2.8.1 保留的兼容别名使 `/` 菜单出现三重复入口；回归 v2.6 删 `/prep /coach` 惯例），`/lj-career` 唯一命令入口，技能条目 `/lj-career-skill` 与其他家族一致
- **v2.8.1**（2026-09-07）：lj-career-skill 架构深挖四件套——目录归位（lj-interview-skill → lj-career-skill，`/lj-interview` 保留兼容别名）、题库接缝接通（role-tracks 按岗位类加载+兜底 tech-questions，删 role-mapping 断链）、术语单一权威化（glossary 唯一定义表；小微 ≤100 人边界规则/复练 5 型/强动词并集）、三层门禁（check-refs.sh/evals 10→14+coverage/搜索计数落地）；旧单环资产 13 件归档
- **v2.8**（2026-09-04）：lj-career-skill 增 **AI 岗句式素材库**（bullet-phrases.md：万能句式/量化指标词表/岗位句模板/七大模块句库/技术栈分组写法/问题诊断对照/三类背景策略）——简历环"给框架也给句子"，占位数字以账本为准；evals 9→10 条
- **v2.7**（2026-09-04）：lj-interview-skill 升级求职一条龙——简历环（九段证据还原/五段式指导/18 套模板库/强主张审计三条诚实路径）+ 面试环增强（契约=训练/全真档、预测题集、复练队列、场景题指南），主张—证据账本（state-claims.json）贯通两环；`/lj-career` 新命令
- **v2.6**（2026-08-24）：lj-interview-skill 并入（lj-msdy 教师中控 → 用户自助拟真面试教练，十项决策定案）；每子技能 README 补齐（统一模板：命令表/触发词/流程图/版本历史）+ 套件根 README 图表化（mermaid 架构/数据流图）；全文发布校验（文件名全英文/密钥零命中）
- **v2.5**（2026-08-24）：全局 phase-gate 废弃（判据迁入 validate.sh/check-refs.sh）、state-{skill}.json Session 隔离、anysearch 实时搜索协议统一、proposal 一页纸结构校验与 evals 对齐、生态术语表
- **v2.3**（2026-07-01）：Phase 强制门禁（exit 2 阻断）、Session 隔离、SKILL.md 拆分（signals/cases 提取到 references/）、第三人称 description、绝对路径、evals 测试体系、per-skill validate.sh
- **v2.2**（2026-06-30）：hooks frontmatter、state management 覆盖 efficiency+proposal、radar.json 缓存初始化、Stop/SubagentStart hooks
- **v2.1**（2026-06-11）：proposal 升级：一页纸决策摘要、四角色定向、国企双账、反对预案、五输入模式
- **v2.0**（2026-06-11）：共享雷达、Phase 0 数据源发现、强制实时搜索验证、成本估算体系、信号驱动建议、可靠性约束层
- **v1.2**（2026-05-07）：快捷命令、状态管理、用户自定义知识库
- **v1.0**（2026-05-07）：初始版本
