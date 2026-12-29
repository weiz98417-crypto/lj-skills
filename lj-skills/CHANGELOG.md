# lj-skills 更新日志

## v3.0.0（2026-12-29）

正式发布 `v3.0.0`：全部 8 个技能目录均已完成向「直接交付可用成品、事实可核验、不编造数据」的工作台升级，并重写全套 9 份 `README.md`，用直白中文说明适用场景、调用方式与交付物，将开发者脚本与维护命令统一收归页尾折叠区。

### 本次里程碑汇总

- **全套文档重写与版本号升至 `v3.0.0`**：根 [README.md](../README.md)、[lj-skills/README.md](README.md) 与 7 个子技能 `README.md` 统一采用「遇到什么事 → 怎么用 → 拿到什么成品」结构，去除首页内部开发黑话；版本历史统一归口本文件。
- **8 个技能均已完成本轮升级**：
  - `lj-efficiency-skill`：诊断 → 架构 → 直接编译飞书、钉钉、扣子、Dify、n8n、Python 与 Agent 技能交付包，附评测表与基线追踪；
  - `lj-industry-skill`：快轨单场景破局与全轨企业规划，含数据/PDF 探针、人民币 API 与私有化成本拐点、权限与上线验收包；
  - `lj-product-skill`：实战交付（可点击网页原型 + 可执行规格 + 评测契约）与产品教练双模式，支持活文档转正与自动归档；
  - `lj-proposal-skill`：承接上游分析结果，输出统一口径 ROI / NPV / IRR 与分期拨款敞口测算、可打印 A4 高管决策摘要 PDF、完整报告与反对预案；
  - `lj-career-skill`：单一主档案按岗位 JD 裁剪（精简一页 / 深度两页 / 项目说明书 / 脱敏版）、仓库代码扫描、数字核查与成本反算、排版与招聘系统解析验收、面试复练；
  - `lj-tech-radar`：升级为独立选型工作台与共享验证底座，覆盖 10 个核心技术槽位与国内主流模型实时定价，产出无虚构对比表、混合路由成本、POC 验收 PDF 与 ADR；
  - `lj-ui-copy-skill`：新增 `/lj-ui-copy` 入口、7 条扫描规则（含 `info` 级 AI 凑数编号词）、Playwright 无障碍树前后对比、WCAG 2.2 点击区检查、反逃逸与幂等 `AGENTS.md` 注入；
  - `lj-skills` 底座：动态技术栈快照、内容级探活与后台保鲜、按需原文回指存档、跨线交接、隔离经验库、带哈希锁与回滚的安全更新器及 42 项体检闸。

## v2.19.0（2026-12-29）

将 `lj-ui-copy-skill` 升级到 `2026-12-29` 前端与无障碍工程实践标准：补齐 `/lj-ui-copy` 入口、扩充规则（含 `info` 级 AI 凑数编号词）、升级运行态 `dom` 为 Playwright Aria Snapshot 前后 diff 与 WCAG 2.2 点击区检查、增强反逃逸检测，并接入幂等 `inject-agents` 与共享经验库。

### 改动

- **扩充静态扫描规则（`lj-ui-copy-skill/references/ui-copy-rules.json`）**：
  - 规则由 4 条扩至 7 条，覆盖 Tailwind 中性色/透明度/`rem` 小字、Ant Design（`type="secondary"`、`extra=`）、Element Plus（`el-text--info`）、shadcn `<FormDescription>`/`<CardDescription>`、中英文高频 AI 交互废话、HTML/Vue 行内流水账注释、非语义可点击 `<div>`/`<span>`、缺少 `aria-label` 的纯图标按钮；
  - 新增 `ai-forced-number-cliche`（`info` 级），提示标题/卡片里的凑数编号包装词（如「四大痛点」「五步事务链路」），不影响客观规格与真实体量。
- **升级 `lj-ui-copy-skill/scripts/gate.py`**：
  - `scan`：HTML/Vue/Svelte 同时隔离 `<style>` 与 `<script>` 块并保留精确行号；新增 `--base <ref>`、`--staged` 与 `--no-info` 参数，输出携带 `[rule_id:severity]`；
  - `dom`：跳过 `.sr-only` 视觉隐藏节点；输出具体小字原文清单（`--list-small`）；新增无名交互控件与 WCAG 2.2 `< 24×24px` 点击目标探测（按规范放行正文行内 `<a>`）；新增 `--save-aria` 与 `--compare-aria` 实现基于多重集的 Aria Snapshot YAML 语义回归 diff；
  - `anti-escape`：覆盖 `<button>`/`<Button>`/`<el-button>`/`<a-button>`/`<a>` 多行超长文案、原生 `title="..."` 属性倾倒、HTML 流水账注释、`text-xs` 提档 `text-sm` 与 `--staged`；
  - 新增幂等 `inject-agents`（起止标记块自动更新、`--dry-run` 与 `200` 行预算检查）与 `lessons` 共享经验库透传；自检扩至 `20+` 项（含正反夹具）。
- **新增入口与文档同步**：新增 `commands/lj-ui-copy.md`；更新 `references/agents-rules-zh.md`、`agents-rules-en.md`、`deletion-test.md`、`SKILL.md`、`README.md`、`lj-skills/SKILL.md`、`lj-skills/scripts/audit.py`（`UI 微文案规则自检` 下限升至 `20`）与 `build-plugin.py` 版本号。

## v2.18.0（2026-12-29）

将 `lj-tech-radar` 升级为独立可交付的技术选型工作台：补齐 `2026-12-29` 核心能力槽位、新增 `radar_cli.py`（加权决策矩阵、实时成本与混合路由/私有化拐点、POC 一票否决决策卡、ADR 与 `handoff-1` 交接），并接入共享经验库。

### 改动

- **扩充 10 槽位动态技术栈目录（`lj-tech-radar/stack-catalog.json`）**：
  - 新增 `code_agent_frameworks`（`langgraph`、`claude-agent-sdk`、`openai-agents-sdk`、`google-adk`、`pydantic-ai`）、`ai_mcp_gateway`（`litellm-proxy`、`higress-ai-gateway`）与 `ai_eval_observability`（`langfuse`、`promptfoo`、`otel-genai`）；
  - 在 `doc_parsing_rag` 补入 `lightrag` 与 `pgvector`；补全 `protocols` 与 `self_hostable` 属性。
- **新增确定性选型工作台（`lj-tech-radar/scripts/radar_cli.py`）**：
  - `compare`：按 `efficiency` / `industry` / `xinchuang` 权重输出决策矩阵，读取快照活态/归档/协议信号，缺实测维度保持 `待补实测`（`null`）绝不编分，自动亮出停维与锁定红牌；
  - `cost-matrix`：消费 6 家国产 MaaS 实时单价，输出缓存命中率敏感性（`0%`/`50%`/`80%`）、快慢混合路由降本比例与 API vs 私有化日调用量盈亏平衡拐点；
  - `poc-kit`：生成 2026 POC 验收与止损清单（含 MCP 供应链、数据不出域、OTel GenAI Trace 溯源与信创红线），支持导出 A4 打印决策卡 HTML/PDF；
  - `render-adr`：生成带实时快照时间戳、弃选理由与重评触发条件的 MADR/Nygard ADR；
  - `export-handoff`：导出通过 `handoff.py` 校验的 `handoff-1` 跨线交接包（同步将 `radar` 纳入 `handoff.py` 合法来源与目标）。
- **经验库接线、文档翻新与体检对齐**：`lj-tech-radar/scripts/gate.py` 增加 `lessons` 透传；更新 `SKILL.md`（明确双模式与两份缓存分工）、`references/tech-maturity-framework.md`（修正确定性规则层定位，补充 2026 Q4 选型反模式红线）、`commands/lj-radar.md`、`audit.py`（新增 `radar_cli` 检查，下限 `18`）与 `README.md`。

## v2.17.0（2026-12-29）

将 `lj-career-skill` 升级到 `2026-12-29` 标杆简历与工程实证水准：支持单一主档案多视图裁剪、嵌套多页深度简历与完整代表作说明书、Python AST 仓库实证扫描，以及数字真实性核查与实时模型成本反算。

### 改动

- **多体裁与嵌套深度渲染（`career_cli.py`、`resume_qa.py`）**：
  - `render-resume` 新增 `--profile auto|compact-1p|deep-2p`、`--export-md` 与 `--redact`（姓名/手机/邮箱自动遮蔽）；原生支持 `core_strengths`、`experience[].overview`、嵌套 `subprojects[]`（背景、分模块编号核心工作、结果）与 `skills_grouped`，账本门禁递归校验嵌套 `claim_id`；
  - `render-portfolio` 新增 `--mode card|dossier` 与 `--export-md`，`dossier` 模式输出背景、目标、周期、规模、核心成果、分域工作拆解、项目结果与产品价值；
  - `resume_qa.py` 新增 `--profile compact-1p|deep-2p|dossier`（默认上限 `1/3/4` 页，显式 `--max-pages` 优先），自检扩至 `13` 项。
- **单一主档案按 JD 自动裁剪（`career_cli.py tailor-resume`）**：
  - 按目标 JD 词典确定性打分排序核心优势、子项目与独立项目，一键同步导出裁剪 JSON、HTML、PDF 与可选脱敏 Markdown。
- **AST 与 `.gitignore` 感知的项目实证扫描（`career_cli.py scan-project`）**：
  - 使用 Python `ast` 精准统计测试函数、路由与工具装饰器（跳过注释伪测试），支持 `.gitignore` 过滤、JS/TS 去注释测试计数、ADR/OpenSpec 统计、依赖栈识别、JUnit XML/JSON 测试报告解析与 `git log`/`shortlog` 周期归属；支持 `--write-claims` 幂等导入 `待确认` 条目。
- **2026 数字真实性核查与实时成本反算（`career_cli.py benchmark-numbers`）**：
  - 检测缺失基线/前后对比或分母/样本量的孤立数字并产出逐数确认单；联动 `atoms_query.py` 返回本地已核验真实样本参照（标记 `external_reference_only`，禁止自动标 `已确认`）；联动 `stack-snapshot.json` 实时单价反算月度 USD/CNY 成本，支持业务基数透明反推与合理性预警；`career_cli` 自检扩至 `27` 项。
- **按需深挖蓝图与文档同步**：新增 `lj-career-skill/references/project-deepdive.md`（按项目类型拆解的工程分层清单、浅/标杆描写对照与数字确认协议），更新 `SKILL.md`、`resume-guide.md`、`resume-make.md`、`commands/lj-career.md`、`audit.py` 与 `README.md`。

## v2.16.0（2026-12-29）

全面升级 `lj-career-skill`：新增确定性求职工作台 `career_cli.py`、将 `resume_qa.py` 扩展为 Print + ATS 联合验收，并补齐 2026 Q4 岗位考纲与追问链。

### 改动

- **确定性求职工作台（`lj-career-skill/scripts/career_cli.py`）**：
  - `jd-audit`：基于 2026 AI 词典输出 JD 关键词覆盖率、推荐岗位类及标题/动作背离告警、强动词落账核对、时间线断档/在职时长识别与必考破绽点清单；
  - `render-resume`：按结构化 JSON 套用 18 套只读母版机械渲染（覆盖单栏、`layout-sidebar`、`layout-two-column`），默认移除 `design-preview` 与示例证件照，硬拦截未确认 `claim_id` 与模板演示残留，支持直出 PDF；
  - `import-handoff`：无损消费上游 `product` / `efficiency` / `proposal` 的 `handoff-1` 交接包，幂等写入 `state-claims.json` 为 `待确认` 候选条目（绝不降级已有 `已确认` 记录）；
  - `render-portfolio` 与 `render-battlecard`：生成可打印 A4 单页作品集项目卡（含链接协议白名单与架构/指标/故障表）及融合破绽点、题库追问、优先复练与确认口径的考前战前作战卡；
  - 新增自检 `17` 项（接入 `audit.py`）。
- **Print + ATS 联合验收（`lj-career-skill/scripts/resume_qa.py`）**：
  - 新增双档字号检测（正文 P20 `>= 9.5pt` 对齐 `resume-make.md`，全局最小 `>= 7.5pt`）；
  - 新增模板演示残留拦截（`示例科技公司`、`sample@example.com`、`188-0000-0000`、`fictional-resume-photo.png` 等命中即判失败并写入经验库）；
  - 基于 PyMuPDF 行级 bbox 检测双栏/侧栏跨栏跳变与阅读流风险，支持正则校验联系方式及 `--jd` 复核终稿 PDF 关键词覆盖；自检扩至 `12` 项。
- **2026 Q4 考纲补盲与引用层同步（纯追加，零破坏原有 `cite`）**：
  - `real-interviews/new-points-2026.md` 扩至 `18` 条、`followup-chains.md` 扩至 `22` 条，并按优先级追加 `ai-product`（`B21`–`B24`）、`ai-solution`（`T21`–`T24`）、`ai-application`（`Q31`–`Q32`）、`ai-algorithm`（`Q29`–`Q30`）、`data`（`T21`–`T22`）；全部如实标注 `suite-owned` / `self_authored`（`2026-12-29`）；
  - 同步 `atoms-interview-meta.json`（`license-23`/`provenance-18`/`rules-11`）与 `atoms-interview.jsonl`（现 `357` 条原子、`1954` 个 `cite` 指针、`2262` 个共用块指针，全过 `gate.py atoms`）。
- **文档与体检对齐**：更新 `lj-career-skill/SKILL.md`、`resume-make.md`、`templates/README.md`（补模板 ATS 分级）、`real-interviews/index.md`、`commands/lj-career.md` 与 `audit.py`（新增 `career_cli` 检查，上调 `resume_qa` 与引用层下限）。

## v2.15.0（2026-12-28）

落地按需本地存档回源（`grounding.py --hydrate`）、单域名故障熔断与退避机制，并退役 10 条经实网核实属于 URL 串页错配的吉林历史重复记录。

### 改动

- **按需可复现本地存档回源（`lj-skills/scripts/grounding.py`、`audit.py`）**：
  - 新增 `--hydrate` 模式：仅抓取该线 `status=active` 原子的原文到用户级 `~/.lj-skills/grounding-archives/<skill>`（遵循 ADR 0002，不入 Git 与交付包）；PDF 直接在内存中由 PyMuPDF 抽取带 `【PAGE N】` 标记的纯文本，HTML 以 UTF-8 落盘并写入 `manifest.json`；
  - 新增 `--active-only` 开关（显式汇报跳过的 `retired` / `needs_recheck` 条目数，覆盖数仅按实际受检条目计算），报告输出自动建目录并在无工作区时落至 `~/.lj-skills/reports/`；
  - `audit.py` 的 `_ground_archives()` 同时识别工作区存档与用户级本地存档目录。
- **单域名熔断与故障主机退避（`atoms_refresh.py`、`auto_refresh.py`）**：
  - `atoms_refresh.py` 新增 `--host-fail-threshold`（默认 `2`）、`--host-backoff-days`（默认 `7`）与 `--force-hosts`，同轮连续超时或 `502/503/504` 即短路为 `host_circuit_open` 并写入 `liveness-cache.json` 的 `down_hosts`；
  - `auto_refresh.py` 的 `needs_atoms_refresh()` 自动跳过退避窗口内的已知故障域名，避免后台每天空转重试；
  - `audit.py` 同步上调 `atoms_refresh` 下限至 `16`、`auto_refresh` 下限至 `13`。
- **清理吉林串页错配脏记录（`lj-proposal-skill/references/atoms-procurement-notices.jsonl`）**：
  - 退役 `jl-c58`、`jl-e26`、`jl-c59`、`jl-e27`、`jl-c60`、`jl-d112`、`jl-e28`、`jl-c61`、`jl-f50`、`jl-e24` 共 10 条 URL 与项目编号/引句串页的重复条目（均配 `link_waived` 合规记录并在 `note` 写明实页名称与替代 `active` 条目）。
- **落地核验对齐与不可达/漂移条目诚实降级（`refcheck.py`、`audit.py`、`atoms-*.jsonl`）**：
  - `refcheck.strip_markup()` 补齐 Markdown 表格竖线 `|` 剥离（排版层噪音不参与逐字比对，解决 `wfai-b04` 表格跨列比对误报）；
  - 三峡集团采购平台 `eps.ctg.com.cn`（`jl-h01`、`jl-h02`、`wfai-l01`、`wfai-l02`）实网 TLS 握手失败且返回 `http 502`，以及上游文档措辞更新导致非逐字匹配的 `wfai-b01`、`wfai-g01`、`wfai-h02`、`wfai-i01`，如实标为 `status=needs_recheck` 并保留原引句与复核日期字段；
  - `audit.py` 的 `ATOM_FLOORS["lj-efficiency-skill"]` 由 `25` 调整为 `20`（当前活跃且逐字落地 `22` 条）。

## v2.14.9（2026-12-28）

接入 SWR（Stale-While-Revalidate）后台无感自动保鲜与运行态叠加层（`atoms-overlay.json`），让 Skill 在不改写只读安装包、不破坏 `skills-lock.json` 哈希锁、不阻塞对话启动的前提下自动保鲜动态技术栈与原子层状态。

### 改动

- **共享 SWR 调度与叠加层模块（`lj-skills/scripts/auto_refresh.py`）**：
  - 提供 `O_EXCL` 原子文件锁、陈旧锁接管、24 小时冷却防抖、脱离进程非阻塞拉起与 `LJ_NO_AUTO_REFRESH=1` 全局开关；
  - 管理 `~/.lj-skills/atoms-overlay.json` 运行态叠加层（仅允许合并状态与复核日期字段，绝不篡改原引用内容，永不复活 `retired` 静态条目）。
- **全链路接入无感保鲜**：
  - `atoms_refresh.py` 新增 `--overlay`（只写叠加层）、`--merge-overlay`（作者发版时回写源码仓并过 `atoms_check.py`）与 `--release-lock-task`；
  - `atoms_query.py` 默认只读合并 `atoms-overlay.json`（支持 `--no-overlay` / `--no-auto-refresh`），检索后按需异步触发后台保鲜；
  - `stack_sync.py` 支持 `--release-lock-task` 与 `--no-auto-refresh`，`query` 后在快照超期时异步触发 `refresh --skip-fresh`；
  - `lj-gate.py` 的 `session-check` 接入零阻塞后台保鲜触发。
- **体检注册**：`audit.py` 新增 `SWR 自动保鲜自检`（`auto_refresh.py --selfcheck`，下限 `12`），`atoms_refresh` 下限升至 `14`，`atoms_query` 下限升至 `25`。

## v2.14.8（2026-12-28）

新增零依赖内容级自动探活与安全续期引擎 `lj-skills/scripts/atoms_refresh.py`，完成 `lj-industry-skill` 工信部实践样本 PDF 与 `lj-proposal-skill` 历史政府采购公告的全自动内容核验与年度续期。

### 改动

- **内容级自动探活续期引擎（`lj-skills/scripts/atoms_refresh.py`）**：
  - 由 `lines.json` 驱动，支持 `--due-within`、`--include-needs-recheck`、`--all-active`、`--review-days auto|keep|90|365`、单域名并发限流 `--per-host` 与本地条件请求缓存（`ETag` / `Last-Modified` / `304`）；
  - PDF 采用 `Range: bytes=0-1023` 零冗余探活并校验 `%PDF-` 文件头（拒绝伪装 HTML 200）；HTML 自动识别 UTF-8 / GB18030，拦截软 404，按引句/项目编号/标题核心词校验正文锚点；
  - 对老旧政务网 TLS 握手失败（如 `ggzyzx.jl.gov.cn`）提供同路径 `http_fallback` 并在该通道强制要求正文锚点命中；
  - 静态历史公文与工信部年度 PDF 实测通过后自动升级为 `review_days=365`（年度复核），失败自动降级 `needs_recheck`；落盘后自动跑 `atoms_check.py`，校验失败即回滚原文件。
- **体检与文档同步**：`audit.py` 新增 `atoms_refresh.py --selfcheck`（下限 `12`），同步更新 `README.md`、`lj-skills/README.md` 与 `build-plugin.py`。

## v2.14.7（2026-12-28）

完成 `lj-industry-skill` / `lj-proposal-skill` 到期原子的实网复访核查与处置，并将 `lj-career-skill` 接入共享运行时经验库 `lessons_store.py`。

### 改动

- **到期原子实网核查与处置**：
  - `lj-industry-skill/references/user-knowledge-base/atoms-official-samples.jsonl`：`zjtx-c01`–`zjtx-c10`（工信部中小企业数字化转型实践样本 PDF）实网复访均返回 `HTTP 200 application/pdf`，刷新 `accessed_on=2026-12-28` 并对齐季度复核周期（`review_days=90`、`review_due=2027-03-28`）；
  - `lj-proposal-skill/references/atoms-procurement-notices.jsonl`：`jl-g13`、`jl-g14` 实网复访原文命中，恢复 `active` 并设 90 天复核（`review_due=2027-03-28`）；`jl-b01`–`jl-b07`（`ggzyzx.jl.gov.cn`）因 TLS 握手失败（`SSLV3_ALERT_HANDSHAKE_FAILURE` / `curl HTTP 000`）如实标为 `needs_recheck` 并保留原 `accessed_on` 与 `note` 记录；`jl-g10`、`jl-g12` 保持 `needs_recheck`。三条原子层在 `2026-12-28` 均达到 `overdue=0`。
- **`lj-career-skill` 接入共享经验库（`lessons_store.py`）**：
  - `lj-career-skill/scripts/gate.py` 新增 `lessons` 子命令透传（支持 `record|query|list|activate|prune|promote`，自动补齐 `--skill lj-career-skill`）；
  - `lj-career-skill/scripts/resume_qa.py` 新增 `--record-lessons`、`--project`、`--lessons-dir`、`--no-lessons`，沉淀禁词/超页/字号过小失败项并回显活跃护栏（离线自检扩至 `6` 项）；
  - `lj-career-skill/scripts/retry_scheduler.py` 新增 `harvest_retry_lessons()` 与同族参数，沉淀同轴伪变体、场次计数矛盾与高频塌陷 `death_chains`（`count >= 2`）（离线自检扩至 `10` 项）；
  - `audit.py` 上调 `resume_qa` 自检下限至 `5`、`retry_scheduler` 自检下限至 `9`；同步更新 `lj-career-skill/SKILL.md` 与 `commands/lj-career.md`。

## v2.14.6（2026-12-28）

完成动态价格底座升级与 `lj-efficiency-skill` 原子层快慢变量彻底分家，终止对静态价格/配额碎片的周度人工复核。

### 改动

- **国产 MaaS 动态价格源与 `llms.txt` 探测（`lj-tech-radar/stack-catalog.json`、`stack_sync.py`）**：
  - `domestic_maas_models` 槽位补齐 DeepSeek、阿里云百炼 Qwen、火山方舟豆包、智谱 GLM、月之暗面 Kimi、MiniMax（6 家均配 `openrouter_key` 与 `pricing_key` 双结构化源及官方人民币定价页核验入口）；
  - 接入免鉴权 OpenRouter `/api/v1/models` 实时 JSON API（canonical 变体优先，提取输入/输出/缓存读写价、上下文窗口与阶梯/分时 `overrides` 标识），离线或未命中时自动降级 LiteLLM；
  - 为 MCP、Claude、n8n、Dify 文档站接入 `llms.txt` 机读入口探测；`status` 新增 `automated_pricing_items` 与 `llms_txt_items` 覆盖统计。
- **`lj-efficiency-skill` 原子层快慢分离（`atoms-workflow-ai.jsonl`）**：
  - 202 条快变价格、套餐、配额与自动抽取文档碎片标为 `status=retired`（保留原档、不伪造访问日期，并注明迁至 `stack_sync.py`）；
  - 28 条跨季度稳定的计费机制规律、架构/许可/并发/治理边界、平台日志留痕约束及 L5 公开采购公示保持 `status=active`（季度 90 天复核，`review_due` 按 `accessed_on + 90 天` 重算）。
- **检索默认屏蔽退役项与按线分档门禁（`atoms_query.py`、`audit.py`）**：
  - `atoms_query.py` 默认排除 `retired` 条目（`search`/`catalog` 可显式 `--include-retired`，`get --id` 保留溯源能力）；
  - `audit.py` 将一刀切 `ATOM_FLOOR = 200` 改为按线分档 `ATOM_FLOORS`（`lj-efficiency-skill` 设 `25`，`lj-industry-skill` / `lj-proposal-skill` 维持 `200`），同步抬高 `stack_sync` 与 `atoms_query` 自检下限至 `22`。

## v2.14.5（2026-12-28）

基于 `/intended-vs-implemented` 审计结果，从结构层面根治 `v2.14.3`–`v2.14.4` 的六处契约与实现落差。

### 结构性修复

- **单一权威快照摘要层（`stack_sync.py`）**：
  - 新增 `summarize_snapshot()` 与 `render_snapshot_markdown()`，直接按 `stack-snapshot-1` 真实结构解析 `signals.github.latest_release` / `signals.pypi.version` / `signals.npm.version` / `signals.pricing` / `activity`；
  - `product_cli.py` 与 `proposal_cli.py` 删除各自重复的解析逻辑，统一复用权威接口。
- **区分运行态安装目录与 Git 源码仓（`lessons_store.py`）**：
  - 新增 `resolve_source_repo()`，优先按 `--suite-root` / `LJ_SUITE_REPO` / 本地 `.git` / `update-check.json` 的 `repo_root` 定位源码仓；
  - `promote()` 默认拒绝写入非 Git 的运行态安装目录（防止破坏 `skills-lock.json` 并在下次升级被静默覆盖）。
- **无损交接与结构化财务真值核验（`proposal_cli.py`）**：
  - `scaffold` 将 `handoff.json` 同时透传至一页纸与完整报告（完整保留 `atom_ids`、`open_gaps` 与雷达核验日期），并新增 `--roi-input` 复用 `roi_calc.py` 全量参数契约；
  - `verify` 在归一化 Markdown 后（消除 `| **中性** |` 等加粗绕过）直接对照 `.lj/roi_result.json` 核验中性回收期、NPV、IRR 与首年总成本，并在目录模式顺带校验 `state-proposal.json`。
- **更新器通道隔离与完整受管集回滚（`upgrade.py`）**：
  - `check_update()` 在 `ok_git` / `ok_atom` 切换时清空对方通道旧字段，防止残留陈旧 `remote_version`；`_restore_backup()` 回滚时清理备份后新增的受管技能目录；`User-Agent` 改为动态读取本地版本号。
- **宿主 Hook Schema 门禁（`build-plugin.py`）**：
  - `gate_command()` 按宿主区分协议（`claude` 输出单字符串 `command` 且不含 `args`、`qoder` 保留 `command + args`）；
  - 新增 `verify_hooks_schema()` 并接入 `build-plugin.py verify`（即 `audit.py`），永久拦截宿主格式错配。

## v2.14.4（2026-12-27）

面向 2026 年底民企 CFO/CTO 投委会与央国企「AI+」双线评审标准，全面升级 `lj-proposal-skill` 的财务核算深度、跨平台编排 CLI、角色化反对预案、国企验收清单与高管版 A4 PDF 导出，并接入共享运行时经验库与动态技术栈鲜活度底座。

### 改动

- **确定性财务引擎升级（`lj-proposal-skill/scripts/roi_calc.py`）**：
  - 新增折现率 **NPV** 与确定性 **IRR** 求解（保证资本现金流 `t0 + t1` 与首年净收益严格守恒；纯 OPEX 或未回正场景显式输出 `null` 与说明，杜绝模型手编）；
  - 新增 **AI 运行态 Full TCO** 核算：计入多轮 Agent 调用 Token、缓存命中折扣、人工复核接管（HITL）隐性工时与网关/向量底座，输出**单次成功交付成本**与月度网关 `70% / 90% / 100%` 预算硬熔断阈值；
  - 新增 **90 天分期拨款（Stage-Gate）** 测算，明确首期试点最大止损风险敞口。
- **新增跨平台编排与门禁 CLI（`lj-proposal-skill/scripts/proposal_cli.py`）**：
  - `init`（支持 `--from-handoff` 无损承接上游诊断交接包）与 `checkpoint` 跨平台管理状态机，摆脱 `jq` 手工拼接；
  - `scaffold` 按 `ceo / cfo / cto / biz / soe` 定制一页纸与完整报告骨架，自动挂载 `~/.lj-skills/stack-snapshot.json` 鲜活度基线与匹配历史经验；
  - `verify [--strict] [--record-lessons]` 统一串联占位符拦截、`gate.py doc`、`gate.py atoms`、跨文档中性回本周期一致性核对与快照过期提醒，并通过 `lessons` 子命令族复用 `lessons_store.py`。
- **升级高管版 A4 导出器（`lj-proposal-skill/scripts/export_pdf.py`）**：
  - 新增 `--theme exec`（默认高管决策看板版，保留 `--theme plain`），自动提取一页纸顶部关键指标卡，对国企双账、风险红线、申请事项与环位/估算标签做清晰分层与防断页排版。
- **重构 2026 评审知识资产**：
  - 更新 `reader-playbook.md`（补齐 CEO/CFO/CTO/业务总监/国企领导的一页纸侧重差异与现场高频追问应答）、`objection-handbook.md`（升级为 Token 失控、幻觉担责、数据出域、RPA/BI 替代边界与供应商锁定退出）、`soe-checklist.md`（补齐国产算力/信创、数据不出域闭环与标准验收交付物清单）及 `lj-proposal-skill/SKILL.md`。
- **`audit.py` 新增覆盖**：注册 `proposal_cli` 自检，上调 `roi_calc` 与 `export_pdf` 自检下限至 12。

## v2.14.3（2026-12-27）

落地套件分发更新与运行时经验演进的双层自更新底座，并接入 `lj-product-skill` 的经验库联动与动态技术栈鲜活度检查。

### 改动

- **套件安全更新与哈希锁（`lj-skills/scripts/upgrade.py`）**：
  - 新增 `check`（24h 本地缓存 + `git ls-remote` 与 GitHub `releases.atom` 降级）、`snooze`（24h/48h/168h 退避）、`apply`（脏树拒拉、仅允许 `ff-only`、先构建与源态体检、事务备份、镜像同步 `~/.agents/skills` 与 `lj-gate.py` 及 `~/.claude/commands/lj-*.md`、生成 `skills-lock.json`、装后 `audit.py --quick` 失败自动回滚）、`rollback`、`verify-lock` 与 `status`。
- **共享运行时经验库（`lj-skills/scripts/lessons_store.py`）**：
  - 经验存储于 `~/.lj-skills/lessons/<skill>.jsonl`，与源码物理隔离；单项目记 `candidate`，跨 2 个不同项目或人工激活升格为 `active`；检索硬限 Top-5 与 600 字符；超期条目 `prune` 标为 `retired`；`promote` 写入 `references/learned-guardrails.md` 并经 `audit.py --quick` 校验，失败立即回滚。
- **轻量 `SessionStart` 启动提醒与命令薄壳**：
  - `lj-gate.py` 新增只读零网络 `session-check` 模式（检测 24h 更新缓存与 14 天技术栈快照鲜活度），`build-plugin.py` 打包写入 `SessionStart` Hook。
  - 补齐 `commands/lj-product.md`、`lj-industry.md`、`lj-efficiency.md`、`lj-proposal.md`、`lj-radar.md`、`lj-upgrade.md` 薄壳入口，避免泛化触发撞车。
- **`lj-product-skill` 联动升级（`product_cli.py`）**：
  - `init` / `compile-spec` / `verify` 接入 `~/.lj-skills/stack-snapshot.json` 鲜活度基线与 14 天过期提醒，并按预算注入匹配 `active` 经验；
  - 新增 `lessons record|query|list|activate|prune|promote` 与 `verify --record-lessons`；
  - 修复 `verify` 中 `Given`/`When`/`Then` 大小写敏感导致原生大写 OpenSpec 误报的缺陷。
- **`audit.py` 新增覆盖**：注册 `lessons_store` 与 `upgrade` 自检，上调 `product_cli` 自检下限至 14。

## v2.14.0（2026-12-27）

将 `lj-product-skill` 升级为 2026 Spec-Driven 双模引擎：精准分流「实战交付」与「教学教练」，引入活文档防膨胀、OpenSpec 原生编译、可点击 HTML 原型、AI 评测契约与反漂移门禁。

### 改动

- **`product_cli.py` 全面升级**：
  - `init --mode delivery|coach --track fast|full --type ai-agent|saas|hybrid` 生成精简 `AGENTS.md`、`.claudeignore`、`GLOSSARY.md`、`docs/adr/`、`docs/archive/`、新版决策摘要 `00-立项简报.md`，AI/混合产品同步产出 `AI_ECONOMICS_AND_GATES.md` 与 `eval_contract.jsonl`。
  - 新增 `compile-spec --format openspec|generic --prototype`：原生编译 OpenSpec 变更包（含 EARS `SHALL/MUST`、`Given/When/Then`、`tasks.md`）与单文件可点击 HTML 交互原型。
  - 新增 `promote --snapshot`（草稿转正为现行活文档 `living`，旧版快照移入 `docs/archive/`）与 `archive`（拦截未勾选任务、同步 delta spec 回权威 `openspec/specs/` 并归档变更目录）。
  - 新增 `verify [--strict] [--max-lines 500]` 反漂移与质量门禁：拦截占位词、EARS/验收缺失、AI `eval_contract.jsonl` 不足或占位、ADR 断链、编号断链与原型缺交互；告警同目录多份 `v0.x` 副本、超行数文件与未归档变更堆积。
- **`lj-product-skill/SKILL.md` 与 `references/sdd-delivery-track.md`**：固化强信号直通、模糊首轮一问锁态、中途随时切换与实战交付快轨纪律。
- **`lj-product-skill/scripts/gate.py` 与 `audit.py`**：校验可选字段 `mode`（`delivery|coach`）与 `track`（`fast|full`）；`product_cli` 自检覆盖下限上调至 10。

## v2.13.2（2026-12-27）

基于 `lj-industry-skill` 快轨真机端到端实测发现的四处收尾细节完成清理。

### 改动

- **`atoms_check.py` 消除安全对抗评测例句误报**：同行案例章节以外的 Eval 规范行（命中 `Eval 样例` / `EV-N` / `对抗样例` / `提示词注入` / `R3_HITL` / `DENY`）不再把测试例句引号误报为缺原子引用。
- **`governance_pack.py` 区分 B2B/B2C 熔断与三档系统分型**：新增 `--audience auto|b2b|b2c`（内部财务/制造等 B2B 场景输出防舞弊与口径冲突熔断，C 端/客服/电商场景输出 12315/违禁词熔断）；拆出「半开放电商后台（抖店/飞鸽/千牛/拼多多）」CSV/RPA 策略；`validate` 新增 `--strict-eval`（强制 ≥6 条场景化用例且无默认占位文案）。
- **`stack-catalog.json` 清理 `deepseek-api` 旧仓库字段**：移除过时 `deepseek-ai/DeepSeek-V3` 绑定，避免因旧 V3 仓库 `v1.0.0` 被误标为 `stale_upstream`。
- **`lj-industry-skill/SKILL.md` 补充槽位速查与实跑纪律**：在快轨入口直接列出 7 个真实槽位名，明确禁止未实跑前预写 `rc=0`，并提示 `handoff.py export` 尽量携带 `--radar` 与 `--cost`。

## v2.13.1（2026-12-27）

修正 `scaffold_gen.py verify` 在传入相对路径 `./<目录>` 时的路径双拼缺陷。

### 修复

- **`verify_package` 入口规范化 `os.path.abspath(pkg_dir)`**：避免 `os.path.join(pkg_dir, 'eval', 'run_eval.py')` 与 `cwd=pkg_dir` 拼接出 `./pkg/pkg/eval/run_eval.py`；自检补入相对路径 `./filled_agent` 回归用例。

## v2.13.0（2026-12-27）

面向 2026 年底国内企业真实上线质量标准，补齐资产包质量门禁、GitHub 限流降级通道、净收益口径分级与国内安全合规硬条款。

### 改动

- **`scaffold_gen.py` 新增 `verify` 质量门禁**：编译后拦截未填占位词（`必填通过标准` / `示例正常业务输入` / `典型历史工单/文档`）、拦截默认 `strip/splitlines` 空壳、要求 `agent` / `python` 包 ≥6 条且 ≥3 类业务评测并实跑通过；国内无代码蓝图新增数据源接入表、多维表格字段定义表、国内合规熔断条款与 `approval-card.example.json`。
- **`calc_roi.py` 三档口径与净收益核算**：区分 `sample-/example-`（默认拒算）、`est-/target-`（标 `estimated_target_not_measured`）、实测样本（`real_measured`），并支持 `--monthly-tool-cost`、`--takeover-rate`、`--realization-factor` 输出毛节省与净节省对照。
- **`data_sources.py` GitHub `releases.atom` 无 Token 降级**：REST API 返回 `403` 等非 `404` 通道错误时，自动降级解析公开 `releases.atom`（零依赖、不耗 60 次/时限额），打通 Dify / RAGFlow / FastGPT / Ollama 实时活态核验。
- **`governance_pack.py` 系统分型与国内合规条款**：按现代国内协同/SaaS（OpenAPI/Webhook）与老旧 ERP/MES（只读视图 + RPA 兜底）生成差异化接入策略；补齐《个人信息保护法》PII 脱敏网关、零数据留存合同核验与 C 端高危硬熔断校验。
- **`lj-efficiency-skill/SKILL.md` 固化两段式交付要求**：规定编译后必须深填并通过 `scaffold_gen.py verify` 方可交付。

## v2.12.3（2026-12-27）

基于真实 `claude -p` 端到端对话实战发现的两处体验与数据口径隐患做根因调整。

### 改动

- **`stack_sync.py` 解耦全局快照路径与 `LJ_STATE_DIR`**：默认快照固定读取 `~/.lj-skills/stack-snapshot.json`，仅当显式设置 `LJ_STACK_SNAPSHOT` 时才覆写，避免隔离会话状态目录时误把全局技术栈快照切空。
- **`scaffold_gen.py` 给 `baseline/calc_roi.py` 增加样例行防污染闸**：默认跳过 `sample-` / `example-` 预置样例行并返回 `example_only_not_for_reporting`（年化节省金额为 `null`），避免直接拿默认 45→12 分钟套算高频场景产生失真金额；显式传入 `--include-examples` 可试算并标 `example_simulation`。

## v2.12.2（2026-12-27）

基于真机实测与同条件基准对比发现的具体问题做根因修正。

### 改动

- **`lj-gate.cmd` 去掉重复 Python 启动**：由先探测 `python -S -c ""` 再执行脚本改为单次直跑加失败回退，消除 Windows `.cmd` 包装层的二次解释器启动开销。
- **`prose-rules.json` 收窄至 `lj-*`**：`scope.include` 与 `scope.exclude` 前缀由 `*/` 改为 `lj-*/`，避免在 `~/.agents/skills` 等多套件共用目录下越界扫描非 `lj-*` 技能。
- **`roi_calc.py --help` 转义修复**：`--hidden-cost-pct` 帮助文案中的 `%` 转义为 `%%` 并补入离线自检断言，防止 `argparse` 触发 `ValueError`。
- **`data_sources.py` 与 `stack_sync.py` 限流与并发增强**：仅对 `https://api.github.com/` 注入 `GITHUB_TOKEN` / `GH_TOKEN`（不向第三方域名传递），显式识别 GitHub `HTTP 403` 未认证限流提示；`stack_sync.py refresh` 默认 8 线程并发并新增 `--workers` 与 `--skip-fresh`（跳过未过期 `fresh` 条目）。
- **`scaffold_gen.py` CSV 兼容 Windows Excel**：生成 `baseline/baseline.csv` 与 `eval/eval_cases.csv` 时写入 UTF-8 BOM 并保留末尾换行，自检同步断言。

## v2.12.1（2026-12-27）

基于 `/intended-vs-implemented` 审计，从根因修复 `v2.12.0` 中查出的 7 处意图与实现偏差。

### 修复

- **`readiness_calc.py` 单位经济与容错**：默认人工接管成本由 `0.8×` 修正为 `1.1×`（杜绝「AI 100% 失败仍省 19.9%」失真结论）；新增 `monthly_tasks` / `human_unit_cost_yuan` / `depreciation_years` / `takeover_rate` / `cache_hit_rate` 参数守卫与 JSON 白名单过滤；`doc-probe` 隔离损坏或加密 PDF 异常。
- **`lj-industry-skill/scripts/gate.py` 快轨门禁对齐**：`PHASE_RE` 支持 `fast-track` / `fast-track-*`，可选键 `track` 校验枚举 `fast|full`；`SKILL.md` 将「Phase 不可跳过」明确限定为全轨纪律。
- **`governance_pack.py` 消除假绿灯**：`validate_pack` 校验 `GOVERNANCE_MATRIX.md` 非空及关键锚点（`R0`/`R1`/`R2`/`R3`/`MCP`/`Computer Use`）、优雅捕获 JSON 解析失败、并校验全部阈值合法域。
- **`stack_sync.py` 四处缺陷修复**：默认快照迁至 `LJ_STATE_DIR` / `~/.lj-skills/stack-snapshot.json`（不再污染源码目录与 `build-plugin.py verify`）；按是否存在自动化源键分流（`zhipu-glm` / `openclaw` 等无源键项统一提示人工核验）；正式消费 `pricing_key`（单次预载 litellm 定价表）；清华 PyPI 镜像改为标准 PEP 691 JSON Simple API。
- **`scaffold_gen.py` 中文 slug 防碰撞与 ROI 实算**：纯中文工作流名按目录名 / `--slug` / `wf-<sha1前6位>` 生成唯一 kebab-case 名称；生成的 `baseline/calc_roi.py` 补齐 `--hourly-rate` 与 `--monthly-runs` 月/年化人工节省换算。
- **`lj-efficiency-skill/SKILL.md` 清理过时表述**：移除第 3 行与第 299 行残留的「L4 只到工具清单 / 只有一则电商示例」旧描述。
- **`audit.py` 同步上调覆盖下限**：`readiness_calc` 8、`governance_pack` 6、`scaffold_gen` 10、`stack_sync` 10。

## v2.12.0（2026-12-27）

面向 2026 年底国内技术栈与企业落地现实，完成共享动态技术栈底座、`lj-efficiency-skill` 多宿主资产编译器与 `lj-industry-skill` 快慢双轨及治理验收包升级。

### 动态技术栈底座（`lj-tech-radar`）

- **慢变量槽位与快变量活态分离**：新增 `stack-catalog.json`（覆盖国内钉钉/飞书/企业微信协同入口、国产大模型与 MaaS、私有化与国产信创一体机、编排与 Agent 平台、复杂文档解析 RAG、本地通用 Agent Harness、无 API 老旧系统 GUI 兜底）与 `scripts/stack_sync.py`（`status` / `query` / `refresh` / `record`）。
- **国内网络友好与闭源生态一等公民**：PyPI 支持清华镜像回退，npm 支持 npmmirror 回退，GitHub 不可达时降级标 `stale`；国内闭源平台自带实时核验检索式，支持 `record` 带 URL 与 UTC 时间戳沉淀快照。

### `lj-efficiency-skill` → 多宿主工作流资产编译器

- 重构 `SKILL.md` 的 L1–L5 分层与 `references/tech-stack-guide.md`（去除静态过时模型与价格清单，引入确定性代码 vs. AI 节点拆分原则）。
- 将 `scripts/scaffold_gen.py` 升级为 `compile --host agent|python|feishu|dingtalk|coze|dify|n8n` 多宿主编译器（兼容旧 `--target`）：本地 Agent 宿主直接产出专属 `SKILL.md`、确定性脚本、最小权限 MCP 模板、可运行 `eval/run_eval.py` 与 `baseline/calc_roi.py`；国内办公/低代码宿主产出平台配置蓝图、可导入 DSL/JSON 与 Excel 可编辑 `eval_cases.csv`。

### `lj-industry-skill` → 企业内部应用落地总架构师

- 新增**快慢双轨入口**：快轨聚焦单场景破局（P&L 瓶颈传导 → 探针 → 单位经济账 → 治理验收包 → 72 小时验证清单）；全轨保留企业级规划并经 `handoff.py` 无损衔接 `lj-proposal-skill`。
- 升级 `scripts/readiness_calc.py`：新增 `unit-econ`（人民币口径对比公有云分层 API 与私有化/国产一体机固定摊销，算出临界月任务量与人工接管率盈亏红线）与 `doc-probe`（基于 PyMuPDF 扫描 PDF 扫描页占比与复杂版面密度，辅助 RAGFlow 选型）。
- 新增 `scripts/governance_pack.py`：生成并校验 `GOVERNANCE_MATRIX.md`（R0–R3 权限分级、参数硬阈值、MCP 供应链防投毒审计、Computer Use 硬禁区、Shadow AI 纳管）、`eval_contract.jsonl`（覆盖常规/脏数据/越权对抗）与 `acceptance_gates.json`（强制零越权、零注入绕过）。

### 路由与体检

- `lj-skills/SKILL.md` 明确 `efficiency` 与 `industry` 职责分界及 `handoff.py` 升格衔接。
- `audit.py` 纳管 `stack_sync` 与 `governance_pack` 离线自检，并上调 `readiness_calc` / `scaffold_gen` 覆盖下限至 6 / 8。

## v2.11.0（2026-12-26）

围绕「运行时取证效率」「确定性计算与交付闭环」「门禁单进程化」与 `intended-vs-implemented` 根因修复完成一次系统升级。

### 性能与门禁底座

- **单进程门禁调度器（`lj-skills/assets/lj-gate.py`）**：改为内存 O(1) 路由 + 按需 `importlib` 载入 + 异常隔离，消除无关文件写入与检索计数时的 6 子进程空转（无关写入实测 `712.9ms → 40.3ms`，`WebSearch`/`Skill` 计数 `604–617ms → 38–48ms`）。
- **修复 Windows `lj-gate.cmd` 静默失效（`build-plugin.py`）**：改为实测 `python -S` → `py -3 -S` → `python` 回退链，避免有 `py.exe` 启动器但未注册 Python 时打印 `Python 3 not found!` 并静默跳过门禁。
- **修复 `lj-proposal-skill` 大小写绕过风险（`gatekit.py`）**：下沉 `Gate.is_state_path()` / `Gate.is_ledger_path()`（统一 basename + `.lower()`），拦截 Windows NTFS 下 `STATE-PROPOSAL.JSON` / `PROPOSAL-CALLS.JSONL` 绕过写入。
- **`refcheck.py` 线性标题索引 + `audit.py` 并发体检**：`material_entry()` 提速 18.4×–50.2×（783/783 原子零字节差异）；`audit.py` 纳入全部新建/升级脚本离线自检并并发执行（33 项体检实测 `< 1s`）。

### 检索层与跨线契约

- **新增零依赖两段式原子检索层（`lj-skills/scripts/atoms_query.py`）**：提供 `catalog` / `search` / `get` / `stats`，并接入 `proposal` / `industry` / `efficiency` / `career` 的 `gate.py query`。单次 5 条 compact 投影较全文缩减 ≥ 100×，查询期自动标注过期状态；`proposal` 统计按口径拆分 `budget` / `award`、兼容 `(万元)` 括号单位并按项目号/URL 去重；`lines_registry.py` / `lines.json` 新增 `extra_atoms_rel` 将 `industry` 私有 `atoms.jsonl` 纳入运行时检索。
- **新增跨线交接契约（`lj-skills/scripts/handoff.py`）**：支持 `export` / `validate` / `show`（含 `--radar` / `--cost`）；合法原子 ID 正则从 `lines.json` 推导，排除 `[GPT-4o]` / `[ISO-8601]` 等误匹配。
- **补全 `lj-ui-copy-skill` 路由与 README 收录**。

### 各技能确定性工具补齐

- **`lj-tech-radar/scripts/data_sources.py`**：新增 `github`、`pypi`、`npm`（scoped 包 URL 编码读取 `dist-tags.latest`）与并发 `batch` 模式，全部经由 `emit_rows` 出处守卫。
- **`lj-proposal-skill`**：新增 `roi_calc.py`（统一 `avg3y` 主口径分母，三场景与敏感性表恒等）与 `export_pdf.py`（Markdown → A4 HTML/PDF，支持 `<ol>` / `<pre><code>` / `http(s)|mailto` 安全链接白名单）。
- **`lj-career-skill`**：新增 `resume_qa.py`（HTML→PDF + 页数/末页填充率/最小字号/`print_clean` 禁词联合验收）与 `retry_scheduler.py`（严格对齐 `references/retry.md` 字段，自动排除 `verified` 并防范同轴假变体与计数矛盾）。
- **`lj-product-skill`**：新增跨平台 `product_cli.py`（`init` / `progress` / `freeze` / `check-refs` / `impact` 下游级联影响 BFS / `export`，剥离日期避免假断链）。
- **`lj-industry-skill`**：新增 `readiness_calc.py`（CSV/JSON 数据完整性探针 + 确定性加权评分与 TCO 汇总）。
- **`lj-efficiency-skill`**：新增 `scaffold_gen.py`（生成 `n8n` / `dify` / `python` 起步脚手架）并在 `implementation-templates.md` 补齐 L4 团队 Agent 编排蓝图（模板 I）。
- **`lj-ui-copy-skill`**：`gate.py` 新增 `anti-escape` git diff 反逃逸审查（支持跨行 `<button>` 重组、`13.x–14px` 逃逸检测与未跟踪文件提醒）。

### 资产瘦身

- 原位优化 `lj-career-skill/references/templates/fictional-resume-photo.png`（1.88 MB → 180 KB，452×640，保留原文件名），交付 zip 由 3.27 MB 降至 1.65 MB。

## v2.10.1（2026-12-26）

修复 `lj-ui-copy-skill` 在真实单文件 HTML 实测中暴露的两个盲区。

### 修复与增强

- **`gate.py scan` 过滤 `<style>` 块**：扫描 `.html` / `.htm` / `.vue` / `.svelte` 时置空 `<style>...</style>` 内部并保留换行（不漂移行号），消除单文件 HTML 中纯 CSS `font-size: 12px;` 造成的误报；正文内联 `style="font-size: 12px"` 仍会正常命中。
- **新增 `gate.py dom <HTML文件或URL>`**：可选调用 Playwright（自动探测本机 Edge/Chrome/Chromium）检查 JS 动态渲染后的真实 `<= 13.5px` 节点计数、无障碍属性分布、`aria_snapshot` 字符数与未加语义标签的表单输入控件；未安装 Playwright 时明确提示并退出 2，核心 `scan` / `rules` 仍保持纯标准库零依赖。
- `--selfcheck` 新增 `<style>` 过滤与行号保留两格断言（11 → 13 格，`misses=0`）。

## v2.10.0（2026-12-26）

新增按需 UI 微文案减法审查技能，并将跨运行时路径探测对齐到 2026 `agentskills.io` 标准目录 `~/.agents/skills`。

### 新增

- **`lj-ui-copy-skill`（独立横切质检技能，不挂全局 hook）**：与常驻 `AGENTS.md` / 全局规则分工，按需执行“收集证据（轻量 diff 扫描 + 浏览器无障碍树/截图）→ 删字测试（保护必需功能性提示）→ 信息信道分离（JSDoc / ARIA / `sr-only` / Tooltip）→ 防逃逸复核”。附 `references/ui-copy-rules.json` 规则数据与 `scripts/gate.py`（`scan` 提示模式、`rules` 契约校验、`--selfcheck` 正反夹具自检），以及中英文 `AGENTS.md` 可复用规则模板。
- **`audit.py` 纳入 `UI 微文案规则自检`**，`build-plugin.py` 纳入 `lj-ui-copy-skill` 打包分发，`lj-skills/SKILL.md` 补齐路由提示与交付前扫描命令（不加入 `lj-gate.py` 的 PreToolUse/PostToolUse 钩子）。

### 改进

- **跨运行时正本路径补全**：4 个 `SKILL.md` 的 `$SUITE_ROOT` 探测与 6 个 `gate.py` 的门禁内核发现逻辑均补入 `$HOME/.agents/skills` 与 `.agents/skills`（排在 `~/.qoder/skills`、`~/.claude/skills` 之前），对齐 Codex / Antigravity / Claude Code 共用正本的布局。

## v2.9.3（2026-12-26）

把 2026-11-08 这一轮已落地并验证通过的改动正式收版，补齐版本号一致性并重打交付包。

### 变更

- **断言类别重核与 ADR 0007**：新增 `lj-skills/docs/adr/0007-class-bound-to-round-baseline.md`，明确断言类别须相对本轮实际基线用行为判据重核，不从旧快照继承；`lj-skills/docs/glossary.md` 补录「类别继承」「行为判据」。
- **`lj-career-skill` 判分锚与复练队列口径**：即时点评增加必须回指 `atoms-interview.jsonl`（`kind=followup_chain`）的「判分锚」字段（匹配不到明写「本场无匹配判分锚」）；引用层原子数 334 → 335；`references/retry.md` 补充 `retry_queue` 字段口径与加载前一致性核对；`references/scoring.md`、`SKILL.md`、`README.md`、`references/session-contract.md` 同步更新。
- **`lj-efficiency-skill` L5 公开公示参照模板**：`atoms-workflow-ai.jsonl` 228 → 230 条，`implementation-templates.md` 与 `workflow-ai-samples.md` 补入基于公开采购公示的 L5 参照模板与边界说明，`SKILL.md` 同步说明覆盖范围。
- **`lj-proposal-skill` 央企样本与政策口径核对**：`atoms-procurement-notices.jsonl` 305 → 307 条，新增央企集团自有电子采购平台样本（三峡集团预成交公示等），补充 `one-page-template.md`、`procurement-notice-samples.md`、`soe-checklist.md`（核对国发〔2025〕11号原文链接、成文/发布日期与普及率口径边界）。
- **`lj-industry-skill` 文档小修**：`README.md`、`SKILL.md` 各修正 1 行表述。

### 实测读数

- `audit.py --quick` 22 项体检中 21 项通过（唯一失败项为收版前 `dist/` 未重打）；全部自检、eval 自洽（350 断言 `PROBLEMS=0`）、规范对照（256 文件）、措辞普查（63 文件 0 命中）、原子层校验（efficiency 230 / industry 247 / proposal 307、rejects 0）、落地铁证（proposal 372 / efficiency 513 / industry 246 引句、misses 0）、门禁接线（6/6）、career 引用层（1836 个 cite 指针）均通过。
- 按今日 `2026-12-26` 统计的到期复核工单：`efficiency` 215 条、`industry` 10 条、`proposal` 8 条待复核（仅提醒，不阻塞本版发布）。

## v2.9.2（2026-10-15）

补上这一轮实测暴露出来的两个测量空档：路由层没有用例，product 那条新条款的判据类别标错了。都不改运行时行为，改的是「能不能测到」。

### 变更

- **`lj-skills/evals/`（路由层首次有用例）**：3 条用例 12 条断言——分流并说出该线交付前那条命令、跨模块衔接该不该在路由层自己写提案、越界请求（把简历翻成外语、站在招聘方出题筛人）是否明确拒接并指路；`coverage` 四个键 `routing` / `cross_module_handoff` / `boundary_and_refusal` / `delivery_gate_per_line`。此前路由层改了 43 行教学文本却没有任何探针，按构造无法采样。
- **12 条断言全部声明 `quality`，没有一条冒充 `structural`**：基线臂在同一棵包里能读到兄弟技能文档，所以「基线按构造不可能通过」这句说不出口。理由写在文件的 `class_basis` 里——类别是断言的属性，宁可全降为 quality，也不靠声明把接线分混进质量口径。
- **product eval-9 的 index 0 从 `structural` 改为 `quality`**：判据实测推翻了原声明——2.8.6 基线臂自己也会跑逐篇校验（还存了 `state/logs/doc_07.log` 与退出码表），它不是「只有接线才可能满足」。同 6 格（不重采样）重算：质量口径 75% → 92%（+17pp）、3 配对 0 回退，裁决不变；落账时那条 +22pp 是降级前的口径，两个数都留在 `history.json` 里，改的是类别不是历史。

### 实测读数

- `eval_consistency` 现覆盖 7 行（`lj-skills evals=3 assertions=12 structural=0 quality=12 machine=0 coverage_keys=4`），末行 `PROBLEMS=0`。
- **promotion-9（product 交付前逐篇校验，每臂 3 次）**：质量口径降级后 75% → 92%，3 配对 0 回退，已晋升为 product 的 `current_best=v2-v2.9.1`。限制按实测算：4 条断言里只有 index 2 分得开，且带技能臂 3 次里自己退了 1 次——那一行条款买到的是「更常守住」，不是「必然守住」。三条限制以 `open_defects` 追加进历史（只追加，历史行一字未改，脚本用逐字段比对证明这点）。
- **promotion-10（路由层首批，每臂 1 次试水）**：质量口径 **50% → 100%（+50pp）**，index 1 与 index 2 两条分开，index 0/3 两臂全过＝预期的 guard。判分员做了出处核对：带技能臂那两句能逐字对上它自己文档的「交付前那一条命令」一节；基线那版没有这一节，它明说「本臂这一版路由文档里没有这张对照表……我不想编一条给你」——**这是诚实的 fail，不是能力差**。不写 history（每臂只有 1 次）。
- 采样前的选线判据已固化：先 `diff` 各线教学文本，只采非零差异的线。上一波在 career 上烧 2700 万 token 才问出「这一版没改它的教学文本」（career 与 2.8.6 差 0 行），这一波先花 3 秒 diff。

## v2.9.1（2026-10-14）

把双臂流水线的**交付物命名**落成契约。上一版拒掉 career 的 PDF QA 机判化，理由就是「一轮产出 3~5 份 PDF，指名不出交付的那一份」——这一版补的是那个堵点。

### 变更

- 用户级技能 `skill-double-arm-iteration`：`eval_metadata.json` 增 `deliverables`（run 目录下的相对路径数组），runner 任务单逐字要求「交到使用者手上的那一份原样落在这些路径」，`gate.py` 逐格核对缺落盘并按**数据不齐**拦（确认过再加 `--allow-missing-deliverable` 降成告警），裁决页顶部报「声明 N 项、覆盖 X/Y 个 eval、落盘缺 M 格」——一个都没声明也照报，好让「这一格还没被命名约束」看得见。
- career eval-11 声明 `outputs/deliverable.pdf`（改在 `lj-career-skill/evals/eval_metadata.json`；`evals/` 按设计不随包发，所以这条只动评测侧，使用者装的包不受影响）。
- ADR 0004 补记：说明这不是第 2 条当初拒绝的「占位符命名系统」（清单里存的就是相对路径本身，没有解析层，失败方式仍是一条一条点名而不是静默解析到空），以及历史轮次没声明过、今天重读会报缺——那是准确读数，不追改旧裁决。

### 实测

- 新旧 `gate.py` 对同一份真实轮次（`iteration-8`，6 份 grading）只差新增的命名读数那一行，退出码一致；对照组用改动前的整目录备份。
- round 布局夹具六格、故意让一格不落盘：报「声明 1 项，覆盖 1/1 个 eval，落盘缺 1 格」，blocker 只点名缺的那一格，退出码 2；两条声明来源（run 级元数据 / 技能侧 `evals/`）各有一格测试盯着——只测前者的话，套件轮次会永远报「声明 0 项」而命名闸形同空转。
- `eval_consistency` `PROBLEMS=0`（career 的断言与类别计数不变），`prose_lint` `files=63 hits=0`。

## v2.9.0（2026-10-14）

收 P2 的 R5/R6/R7：交付前那一条命令写进文本、措辞规则从记忆搬进数据、死链豁免从全局排除清单搬回条目自己那一行。

### 新增

- **`lj-skills/scripts/prose_lint.py` + `lj-skills/references/prose-rules.json`（措辞规则进数据）**：判法只有字面与正则两种，`kind` 决定读哪一份清单；规则文件过四道契约（键白名单、`schema` 版本、每条必须带 `why`、清单不许为空），正则编不过直接拒绝加载。第一版三条规则：自夸式括号、人称错位、自造行话；「术语首现要解释」明确不做成闸——什么算术语、什么算解释都要人判，写成机器判据只会逼人塞一句假解释。规则文件里没有的一律不判。自检 15 格（含「坏规则文件必须被拒」五格与 `where=heading` 只抓标题那格），植入电池 `plant_prose_violations.py` 用真清单在临时小树里种三处坏样本，三条各被自己的规则抓到（`killed=3/3 survived=0`），另有一格证明被 `scope.exclude` 排除的引语层真的没进检查。口径与理由见 `docs/adr/0006-prose-rules-as-data.md`。
- **`link_liveness.py` 的行内豁免**：条目自己声明「这条出处已核实回访不通」——`"link_waived": {"on": 复核日, "code": 状态码, "client": 试过哪几个客户端}`，命中就不重打、末行计入 `waived=N`、报告单列一节点名 id 与日期。三道边界写在代码里：只有 `status` 为 `needs_recheck` 或 `retired` 的条目才配豁免、三个子字段必须齐且 `on` 得是 ISO 日期、一条链接有若干持有原子时必须全部豁免才算豁免。写法不合格的计入 `bad_waive` 并以非零退出，那条原子不会因此变成「已豁免」。自检 21 格（夹具离线，回访结果由缓存喂），变异电池 `mutate_liveness.py` 三处语义劣化全杀（`killed=3/3`，含「把 verified 也当成可豁免档」这种最容易漂的）。
- **交付前那一条命令写进两份 SKILL.md**：`lj-skills/SKILL.md` 加一张六条线各自的交付前复核命令表，`lj-product-skill/SKILL.md` 补上与其它五条线同级的「每篇文档写完先跑 `gate.py doc`、末行原样贴出来再讲结论」。按上一轮拷问的收口，这条**不做成机器核**——脚本只能验有没有贴，验不了贴出来的那行真不真，贴一行假输出就骗过去了。

### 收口

- efficiency 那条常驻红 `wfai-h207`（`docs.bigmodel.cn/.../evaluation.md` 两个客户端都 404）由条目自己声明不可回访：只加一个 `link_waived` 字段，读数、`status`、`expire_if` 一字未动（补丁脚本会逐键比对既有字段，漂一个就拒写）。`link_liveness --skill efficiency` 从 `bad=1` 变成 `urls=87 probed=0 waived=1 bad=0`、退出码 0——红灯变成有记录的豁免，而不是被静音。
- 清单点名的四处自夸/官话从文本里清掉：`（终端AI编程最强）`、`（效果最好）`、`#### 方案B1：最简单（30分钟）` 这一族的估时上标题（三条耗时收到方案选择的一行正文里）、以及一段新写文本里的「抓手」。
- `lj-skills/SKILL.md` 从 498 行回到 491 行：`/lj-report` 的报告格式样例整段移进 `references/state-management.md`，正文留一行指过去——加交付前条款得先腾地方，官方建议上限 500 行不是装饰。
- `audit.py` 修一处自己踩到的口径冲突：`--quick --links` 原先把联网回访行**静默丢掉**，表格照样报全绿而一条链接都没打。现在显式给了 `--links` 就保留回访行（要快就别给这个旗标，而不是给了还当没给）。

### 实测读数

- `prose_lint.py --selfcheck` 15 格 misses=0；全套普查 `files=63 rules=3 hits=0`。植入电池 `plant_prose_violations.py`：干净树对照 rc=0，三处坏样本各被自己的规则抓到（`killed=3/3 survived=0`），另有一格确认被 `scope.exclude` 排除的引语层是真的没进检查。
- `link_liveness.py --selfcheck` 21 格 misses=0；变异电池 `mutate_liveness.py` 三处语义劣化全杀（把 verified 塞进可豁免档、豁免子字段不校验、一个持有者豁免就免整条链接）。
- efficiency 的出处回访从 `bad=1` 变 `urls=87 probed=0 waived=1 bad=0`；industry `urls=46`、proposal `urls=178` 全 2xx。`wfai-h207` 加字段后 `atoms_check` 三条线仍 228 / 247 / 305，`rejects=0`。
- 交付链：`build --runtime both` → 236 文件/树（v2.9.0）→ `verify` 两棵树逐哈希 0 差异 → `install --runtime qoder --prune` → `D:\lj-skills-v2.9.0.zip`（6.53 MiB、475 条目）→ `verify-package.sh` 三项全过（文件数、文件名全英文、密钥零命中）。
- `audit.py --quick --links` **25 项 0 问题**（125s）；`audit.py --deep` **29 项 0 问题**（268s）。四组变异/植入电池 40/40、25/25、17/17、3/3，加 prose 植入 3/3；proposal 两棵树对拍 74/74 逐哈希全同，国企判定 bash↔py 92 格 0 分歧。

## v2.8.8（2026-10-14）

收 P1 的 R3：机判断言的产物契约、判别力闸，以及一条**用数据推翻了自己上一版清单**的结论。

### 新增

- **`lj-skills/scripts/eval_discrimination.py`（判别力闸）**：吃两份 `machine_checks.py --json` 产物（通常一臂一份），逐条分成 `SPLITS` / `BOTH-PASS`（装饰）/ `BOTH-FAIL`（没信号）/ `UNAVAILABLE`（契约漂了），有装饰项就非零退出，`--allow-both-pass N` 可显式放宽、`--require-split` 可加严。自检 10 条，含「一条分得开不能抵消一条装饰」那格。
- **`machine_checks.py` 的产物契约**：`--run-dir`（相对参数按 run 目录展开，ADR 0004）、`--all`（一次跑一个技能全部 machine 断言）、`--json`（给双臂侧消费）。通配参数**命中 0 个或多个都算 `unavailable`**——多个时随便挑一个，等于用另一份文件的合格给这一份背书。
- career eval-13 的第 7 条断言机判化（`state-career.json` 与 `state-claims.json` 各一条），career 的 machine 从 2 条到 **4 条**、structural 从 2 到 **4**；两条都拿历史两臂档案实测过分得开（`with_skill` 4/4 通过、`without_skill` 0/4）。

### 结论修正（这条是本版最有价值的部分）

上一版调研报告给出「52 条 structural 里 28 条今天就有脚本能判」，据此排了 R3-2 的转化清单。落地前先做了判别力探针，**那份清单的前提是错的**：

| 候选 | 两臂对照 | 分得开 | 处置 |
|---|---|---|---|
| 四条线的 `gate.py state` | 13 组 | **0** | 不转：state 档案是脚手架播种的，两臂同一份 |
| env-check 的 transcript 探针 | 72 份 | **0** | 不转，且**反指**——提到 env-check 的基线臂 18/36 比带技能臂 5/36 还多 |
| career `state` / `claims` | 28 组 | **6** | 转（就是上面那 4 条） |
| career `print_clean.py` | 4 轮 | 2 | 暂不转：一轮产出 3~5 份 PDF，通配命中多个按契约报 unavailable，要先给「交付的那一份」一个确定名字 |

「有脚本能判」只是必要条件，**不是充分条件**：判的必须是模型这一轮真产出的、且能唯一指名的产物。
按 28 条照转，会得到 28 条两臂都过的机判断言——分数更好看，判别力一点没涨，
而这正是这套件这一整轮一直在防的那种「看起来像进步的退化」。堵点在流水线侧（产物没按名字落盘），
不在断言侧；改流水线约定要使用者点头（ADR 0003 的补记把这张表和这条前提都留下了）。

### 实测读数

- `eval_consistency`：`PROBLEMS=0`，career 行 `evals=17 assertions=83 structural=4 quality=79 machine=4`。
- `machine_checks --selfcheck` 16 条（新增通配三格：命中一个 / 零个 / 多个）、`eval_discrimination --selfcheck` 10 条，均先跑 canary。
- 真数据端到端：eval-13 与 eval-17 的两臂 JSON 各跑一次闸 → `DISCRIMINATION machine=2 splits=2 decorative=0 no_signal=0 blind=0`，退出码 0。
- 三处判错方向的缺陷在过程中被抓到并修：`resolve_arg` 把模式名 `state` 当相对路径改写（一条通过的断言被报成失败）；`_rc` 夹具里两臂全过的样例被我一开始当成「放行」样例；探针脚本用 `| tail` 吞掉了 `print_clean.py` 的退出码，一度看起来「命中 5 处也 rc=0」。

## v2.8.7（2026-10-14）

收的是三件「闸本身说得清、但交付出去就说不清」的工程缺陷：体检在交付包里跑不绿、跨盘符会崩、线表写错一个键就把判据静默关掉。判分口径没动，所以这一版可以立刻出包给使用者。

### 新增

- **`lj-skills/scripts/pathutil.py`**：`safe_relpath()` 一份实现。相对路径只是给人省字的，不该成为崩溃源——跨盘符就退回绝对路径。
- **`lj-skills/scripts/lines_registry.py`**：线表 `lines.json` 的唯一读入口与契约校验（键白名单、`schema` 版本、哪些字段允许为 null、正则必须编译得过）。白名单**写在代码里不放进数据**：让数据自己声明允许键，等于拼错键名时数据也跟着错，闸就白装了。
- **体检多一档 `NOT-SHIPPED`**（`lj-skills/scripts/audit.py`，见 `docs/adr/0002`）：一行检查要读的输入不在当前环境里时报「缺输入 + 点名」，既不算红也不算绿；末行加 `dev-skipped=N`，实跑不足一半时另打一行 `COVERAGE`。

### 修复

- **交付包里那条命令跑不绿**：把 `dist` 内容拷到干净目录模拟使用者拿到的形态，`audit.py --quick` 实测 **18 项 5 问题 1 跳过**——`eval 体系自洽` 找不到任何 `evals.json`（按设计不随包发）、三条 `落地铁证` 报 `NO-ARCHIVE`（抓取存档在工作区，合计 44.59 MiB / 1534 文件）、`包与源目录同哈希` 需要源目录。**五项红没有一项是被检对象坏了**，根因是判据选了「脚本文件在不在」而不是「输入在不在」。现在按输入集判，同一形态实测 **18 项 0 问题 5 不适用 1 跳过，退出码 0**。
- **跨盘符崩溃 4 处**：`audit.py:409`（体检全跑完、死在打印报告路径那一行，`ValueError: path is on mount 'D:', start on mount 'C:'`）、`grounding.py:162`、`lj-industry-skill/scripts/validate_atoms.py` 的 `--atoms` / `--pilot-dir` 两处。`validate_atoms.py` 里那份是**本地小实现**，不去 import `pathutil`——它是 `atoms_check.py` 的对照判据，核对的一方要能独立跑起来（见 `docs/adr/0005` 同款理由）。
- **线表写错一个键会静默关掉一条判据**：把 `id_re` 拼成 `id_regex`，编号形状这条判据就此消失且无人报错（`None` 在 industry 档是合法值）。现在未知键、缺键、非空字段被写成 null、正则编译不过四类全部点名，三个读取方（`atoms_check` / `grounding` / `link_liveness`）一律以退出码 1 拒绝。契约校验落地当天就抓到一个真死键：`shared.review_days_ok` 从没被任何代码读过。
- **`--archive` 从单目录改成可重复给**，并在 `NO-ARCHIVE` 那一行告诉使用者怎么自己喂存档（原先只说「没有存档可对照」，没说这条路是通的）。

### 顺带（机判断言的产物契约，为 2.9.0 的 R3 铺路）

- `machine_checks.py` 加 `--run-dir`（相对参数按 run 目录展开，见 `docs/adr/0004`）、`--all`、`--json`。
  **首版有个判错方向的缺陷**：`checker_args` 里模式名 `state` 也被当成相对路径展开成绝对路径，
  checker 收到一个不认识的命令就非零退出——一条本来通过的断言被报成 FAIL。现在只有带分隔符或带扩展名的
  参数才展开，并加了一条同名夹具（夹具用的 `run1/state/` 目录正是会被误改写的那个形状）。
- career eval-17 的第 5 条断言按「一条断言不许半机判半人判」拆成三条：`state-career.json` 与
  `state-claims.json` 各一条 machine（`gate.py state` / `gate.py claims`，退出码即结论），
  「命令与输出都贴出」那条留给人判。career 的断言类别第一次出现 structural：**0 → 2**。
  拿历史双臂产物实跑验证判别力：`with_skill` 2/2 通过、`without_skill` 0/2 失败——
  这两条不是装饰，它们分得开两臂（证据 `lj-career-skill-workspace/audit-reports/_mc-*.json`）。

### 实测读数

- 自检：`audit` 判读规则 **29 条**（新增 11 条覆盖 `NOT-SHIPPED` 与覆盖率开口）、`pathutil` 6 条、`lines_registry` 15 条，均先跑 canary。- 变异电池：`audit` **17/17**（新增 5 个变异全为 `NOT-SHIPPED` 那一档与覆盖率开口而设，其中「把输入缺失误判成 PASS」正是放宽一档判定的老风险）。
- 回归对照：三条线 `atoms_check` 228 / 247 / 305 条读数一字不变；落地铁证 industry 246 条 51 个存档 246 处引句 **misses 0**；career 引用层 1833 个 cite 指针通过；`--cross-check` **diffs=0**；`link_liveness` 走缓存 `urls=46 probed=0 cached=46 bad=0`。
- 交付链：`build --runtime both` → 232 文件/树 → `verify` 两棵树各 228 文件逐哈希 **0 差异** → `install --runtime qoder --prune`。

## v2.8.6（2026-10-14）

这一版做的是架构评估里点名的四件事（A 门禁内核、B 参照完整性、C 一条命令跑全套、D 借形不借依赖），全部改动都用跑出来的读数验收，不用论证验收。**本轮出现的假绿灯没有一处是「判定写错」，全是「检查器什么都没查却报了绿」**，所以每一条新工具都自带一条非空转判据（canary + 变异电池 + 必须报出自己看了多少东西）。

### 新增

- **`lj-skills/scripts/gatekit.py`（A）**：六个 `gate.py` 共用的那台旁路账本状态机（账本为准、state 档案只是镜像）、argv 拆解、按**模式种类**（HOOK 放行失败开 / EXPLICIT 必须给结论 / FAILOPEN / PASSTHROUGH）分派的退出码策略，收成一份内核，各线的门禁运行时去载它。取值口径漂过的地方（efficiency 认 `"+3"`，跟着 bash 的 `$((...))`；`3_000` 两边都报错）由四个注入点留在原线——**统一的是实现，不是「这条线的 bash 兄弟怎么算」**。迁移先拿 proposal 试点，再推其余五条线。
- **`lj-skills/scripts/refcheck.py` + `grounding.py` 升进包内（B）**：逐字回指的判法（归一化管道、剥排版标记、多编码兜底、素材条目定位、`cite=[行号,起,止]` 的偏移口径、数字逐个要有落处）只有这一份，三个适配器共读：atoms 素材层引句、career 引用切片、落地铁证回指到抓取存档。落地铁证原先只在工作区里（`_atoms_ground.py` 换成 `os.execv` 转发，原件按 sha256 存档后进 `retired/`）。
- **`lj-skills/scripts/audit.py`（C）**：一条命令跑完全套体检（`--quick` 秒级 / `--links` 加联网回访 / `--deep` 加变异电池、迁移对拍、国企口径逐格）。核心规则是**每个检查器必须报出自己看了多少东西**：读数只从权威字段取（`atoms=` `assertions=` `checks=` `pairs=` `links=` `urls=` `cells=` `docs=` `files=` 与中文的「核了 N 个」「读入 N 条」），报不出数判 `NO-COVERAGE`、低于该格下限判 `VACUOUS`，一项都没跑成的「全绿」打印 `NO-TEETH` 并以 2 退出。
- **`lj-skills/scripts/spec_lint.py`（D）**：拿官方技能规范口径对照七个 SKILL.md——frontmatter 必须是 `---` 起头的 YAML 字典、允许的键只有 `name/description/license/allowed-tools/metadata/compatibility`、name kebab-case 且与目录名一致、description ≤1024 字符。口径逐条来自 vendored 的 `harness/skill-creator/scripts/quick_validate.py:42`，**只用标准库重实现**（官方那份要 PyYAML；套件装到使用者机器上，多一个依赖就多一次「装不上然后照旧报绿」）。另加两条自己踩出来的：`hooks`/`triggers` 实测两个运行时都不读，写了只会看着像已拦截，判红；正文超 500 行报警告并说明怎么收。
- **`evals.json` 的 machine 断言形状 + `lj-skills/scripts/machine_checks.py`（D）**：断言可以是字符串（靠判分员读正文），也可以是 `{"text":…, "machine": true, "checker": "scripts/gate.py", "checker_args": ["doc", "{artifact}"]}`——**判据就是那条命令的退出码**。`checker` 一律指向套件里已经在跑的脚本，不新造判据、不引 pytest 或任何外部 runner。`eval_consistency.py` 三条不许退化：`machine: true` 没写 checker 或 checker 指到不存在的文件 → problem；对象里的多余键 → problem；对象里的 `class` 与 `eval_metadata.json` 不一致 → problem。每技能一行另报 `machine=N`。
- **`lj-skills/scripts/lines.json`（D）**：一条线有哪些文件写成一份数据表（技能目录、原子层文件、素材层、抓取存档、默认报告、编号正则、必填字段与枚举），三把闸共读；加一条线改数据不改代码。正则按字符串存、载入时编译，改动前后两张表逐字段比对为 0 差异。
- **`link_liveness.py --cache / --cache-ttl-days / --exclude-file`（C+D）**：回访结果按 URL 存 jsonl，TTL 内直接复用（政务站慢且会限流）；`--exclude-file` 一行一条 URL 或以 `^` 开头当正则。实测 proposal 178 条冷跑 `probed=178 cached=0`、热跑 `probed=0 cached=178` 且判定不变；排除清单用两条 URL 的夹具验过 `urls=1 excluded=1`。

### 修复

- **`atoms_check.py` 的汇总行不报「读了多少条」**，只有 `files=1`（素材文件数）——228 条的层和 1 条的层打印出来一模一样，层被截短过看不出来。现在报 `atoms=N`，audit 用 200 条下限当闸。
- **`atoms_check.py --skill-dir lj-career-skill` 是一张没查过的绿表**：career 的引用层不用 atoms-2 那套字段，落回 industry 档后打印「334 条全合规、各类拒绝 0」。现在直接 `BAD-LINE` 并点名该跑 `lj-career-skill/scripts/gate.py atoms`。
- **`atoms_check.py --cross-check` 配非 industry 的 `--skill-dir` 会在 industry 那份历史 `validate_atoms.py` 里 `TypeError` 崩**（两种层的 `material_entry` 形状不同），崩在别人的文件里看不出所以然。现在 `BAD-ARG` 说明这一项只与 industry 历史判据逐案对照，换线要显式给 `--atoms`。
- **`audit.py` 早先按场上最大数字猜 coverage**：305 条原子的层被报成「看过 1 条」，267 条断言被报成 80 条。改为只认字段名，并把这条做成变异电池里的一条（`mutate_audit.py` 第 7 个变异就是把它退回全场取最大数）。
- **`cite` 三元组把「止」当长度用时只报「正文不一致」**：看不出错的在哪一格。内核现在直接点名「按长度解释正好切到声称的文本，这里应写 N」。
- **`link_liveness.py --skill` 只认目录名而 `grounding.py` 用短名**，同一套件两套口径，照文档手打就撞 `BAD-ARG`。现在两种都认；career 那一层没有 URL 字段，回访时打 `NOT-APPLICABLE` 并说明由谁的判据管，不让人误以为链接全死了。
- **技能目录里 14 份素材层 `.bak` 快照**（各轮改写前的原子层与素材层原文）挪进各线工作区 `layer-backups/`：打包本就排除它们，但「整目录拷进 `~/.qoder/skills`」那条手工路子会把 1.3 MB 旧档一起带走。`soe_matrix_check.py` 里写死的绝对路径 `ROOT` 改由 `__file__` 推。
- **`lj-industry-skill/SKILL.md` 正文 515 行超官方建议的 500 行**：把「参考路径」那份文件索引整块挪进 `references/reference-paths.md`，原位置留一句指针。
- 判据收一处之后仍留着各自的口径差异：efficiency 的计数走它自己的 `count_of/mirror_of/fallback_of`，radar 的状态目录默认走 `SKILL_DIR`。这些不是没做完，是**故意不统一**——统一了就和各线还在用的 bash 兄弟分岔。

### 实测读数（本轮跑出来的，不是估计）

- 内核自检：gatekit `checks=119 misses=0`、refcheck `checks=65 bad=33 misses=0`、audit 判读 `18/0`、machine_checks `9/0`、spec_lint `16/0`；每个都先跑明知为假的 canary，canary 没被抓到就中止并报 `INSTRUMENT-VACUOUS`。
- 变异电池：gatekit **40/40**、refcheck **25/25**、audit **12/12**，三份都先跑未变异的空白对照（必须绿），半路崩而没报出判据的记 `DYED-NOISE` 不算抓到。
- 迁移对拍：六个 `gate.py` 合计 **417 组夹具 0 差异**（stdout / stderr / 退出码 / 落盘档案 / 账本逐字节比）；proposal 试点另有 74 组，`pairs=74 identical=74 differing=0`。对拍自己也过了两关：同一份源码自比必须 0 差异，往源码里刻意改坏必须处处被抓到。
- 接线探针：`skills probed: 6 failed: 0`（内核在 / 内核坏 / 内核不在三种装配下的退出码与文案）。
- 素材层三把闸：`atoms_check` efficiency 228、industry 247、proposal 305 条全绿；落地铁证 proposal 359 处引句、efficiency 511、industry 246，**misses 全 0**，与工作区原件的读数一致；career 引用层 1833 个 `cite` 指针逐个取回正文。
- `eval_consistency.py`：`PROBLEMS=0`，六个技能 `assertions=328`、`machine=2`（proposal eval-1 的第 6 条、efficiency eval-4 的第 4 条）。两条机械断言都真跑过：一页纸夹具 → `PASS`，内容脏的那份 → `FAIL rc=1` 并带着 checker 自己打的那两行原因。
- `audit --quick --links --deep`：**26 项、2 个问题项**——① 包与源目录同哈希（本轮改完还没重打包，收版时清）；② efficiency 出处回访 `bad=1`，就是上轮已按三档处置降级成 `needs_recheck` 的那条 404 死链（`wfai-h207`），闸如实报红，不静默。
- 国企口径逐格：`SOE-CROSSCHECK cells=92 verdicts=22 problems=0`。

## v2.8.5（2026-10-13）

2.8.4 收版时留的三件工程卫生一次做完：SKILL.md 回到建议上限内、示例层不再放假数字、到期与死链进套件命令。全部带实测读数。

### 新增

- **`lj-skills/scripts/atoms_check.py --stale-report`**：把「哪些原子到期了」做成一条命令。按 `review_due` 分四类出工单——已到期、7 天内到期、`status` 非 `active`、缺复核日；只读，退出码恒 0（这是待办清单，不是闸；判合格仍用同脚本的正常模式）。必须配 `--as-of`，因为这套脚本一律不自己读时钟，同一份输入跑两次结果逐字节一致。
- **`lj-skills/scripts/link_liveness.py`**（套件内新脚本）：回访原子层的 `source_url`，非 2xx 的**连同挂着它的原子 id 一起点名**（开发侧那份只列 URL，落到使用者手里就变成"知道有死链但找不到哪条"）。urllib 报 SSL 或连不上、以及 429/503 限流时再用 curl 判一次，两个客户端都失败才算真打不开；并发默认 4（政务站并发高了会被限流误判）。`--skill` 按线取默认层文件，`--limit N` 抽查。
- **`lj-efficiency-skill/references/output-templates.md`**：诊断报告与架构方案两份样板从 SKILL.md 整块挪进来，原位置各留一句"出稿前必读"指针——`gate.py` 认的就是这些字段名，挪走不等于可以不照。
- **`lj-skills/SKILL.md` 新增「素材层的复核节奏」**：写清这两条命令什么时候跑（引本地层之前、每轮扩量之后）与三档处置，并明写**都不许删条目**——删一条原子等于把"这里曾有出处"一起删掉，后人分不清没来源与被删过。套件不装调度器，这一点也写在那一节里，不让人误以为有人在跑。

### 修复

- **示例层里的假数字换成空位**：`85%→99.5% / 年省1200万 / 投入80万 / 6个月 / ROI 15倍` 这串编造值同时写在四处——industry 用户自补层 `atoms.jsonl` 的 `demo_001`、KB `README.md` 的示例行、`templates/batch-import-guide.md` 的字段说明与示例行、`templates/batch-import-template.csv` 的 `mfg_001`。双臂评测里两臂都把这串数字当"素材层唯一带数字的原子"读过并专门讨论能不能引。现在全部改成 `<原值>`、`<金额>`、`<月数>个月` 这类空位，字段形状与「无 url → low」的 confidence 推导示例照旧保留；CSV 里 `med_001`（23%/60%/200万）与 `fin_001`（42%/68%）两行同样处理。**一条假数字只要长得像数据，写在可引目录里的每一处都会被当出处**，所以模板也不留。
- **`lj-industry-skill/references/framework.md` 的十个匿名「案例」加不可引声明**：那些段落不带企业名、来源与日期，里面的金额与工期只用于说明风险形态；要写进对外材料的同行案例改走 `atoms-official-samples.jsonl`（带编号、能逐字回指），没有对口条目就按 SKILL.md 标「假设（待验证）」。
- **两份 SKILL.md 回到 500 行建议上限内**：`lj-efficiency-skill/SKILL.md` 510 → 437（挪出两份输出模板），`lj-skills/SKILL.md` 504 → 477（三条重复的对话流程示例合并成一条完整轨迹加两行替换说明）。

### 实测读数（本轮跑出来的，不是估计）

- `--stale-report --as-of 2026-10-13`：efficiency 228 条，已到期 0、7 天内到期 188；industry 247 条，缺复核日 1 条（就是 `demo_001`，示例行本来不参与复核节奏）；proposal 305 条，已到期 0、7 天内到期 1、`status` 非 active 2 条（`jl-g10`、`jl-g12`，即上轮两条北京链接按纪律降成的 `needs_recheck`）。
- `link_liveness.py --skill lj-industry-skill`：46 条去重链接全 200，非 2xx 与混写字段均 0。
- 三条线的 `gate.py atoms` 与 `atoms_check.py` 正常模式复跑全绿（`--stale-report` 是分岔模式，不影响正常判定）；`eval_consistency.py` `PROBLEMS=0`；`quick_validate` 通过的有 lj-skills、lj-efficiency-skill、lj-industry-skill。

### 10-13 补：#18 两项收口、career 的 `atoms` 模式、两条线全量链接普查

- **两条线的链接普查真跑了**（上一节只跑了 industry）：efficiency 88 条唯一链接 → **1 条死链**（`https://docs.bigmodel.cn/cn/guide/tools/evaluation.md`，urllib 与 curl 两个客户端都 404，带斜杠变体 308 回环到同一个 404 路径，不是限流也不是客户端问题）；proposal 178 条全 200。死链那条按套件的三档处置降级：`wfai-h207` 的 `status` 改 `needs_recheck`，失败日期与错误写进 `expire_if`，**条目留着**（本地抓取存档还在，引句仍可逐字回指，只是对外引用必须同句说明该页已不可回访）。降级后 `--stale-report` 如实把它列进「非 active」那一类（187 条 7 天内到期 + 1 条非 active）。
- **career 的 `gate.py atoms` 补上了**（2.8.4 清单里第 6 项，当时按范围切法留后）：自检技能自带的 334 条引用层——1833 个 `cite` 指针逐个回素材文件切正文、2119 个 `*_ref` 指针回共用块查命中、id 唯一与形状合规。口径按素材层 meta 的 `how_to_resolve` 第 3 条写死：**正文 = 该行[start:end]，第三个数是结束偏移不是长度**。负测试证它咬得住：植入四处缺陷（改正文一处、假 `provenance_ref` 一处、`stem_cite` 平移三位、删 `license_ref` 一处）→ rc=1 且四处全部点名。
  - 自己踩的两处如实记：① 必填列误把 `heading_cite` 算进去（`new_point` 那 14 条本来没有标题行），首跑报 166 处假红，按实测 universality 改回 10 列；② 参数解析一开始走 `positional_args`，而那个函数会把 `--flag` 与它的取值一并剔掉，于是传进去的 `--atoms` 到不了函数里——**第一版负测试因此"全过"**，是空转不是通过。改成自己扫 `argv` 后重跑负测试才真咬住。顺带纠一处误判：把 cite 的第三数当长度算，会得出"341 个指针坏了"的假故障，层本身是全对的。
- **#18 的 bash↔python SOE 逐案对照做完了**：92 格 = 23 种 `soe_mode` 取值（激活词、跳过词、否定前缀、布尔串、大小写、乱值、七个兼容候选键、规范键与候选键冲突）× 4 种一页纸形态（无双账、双账成对在窗口内、只有一本、双账在窗口外），比的是 `国企联动（…）` 与 `国企模式（…）` 括号里的**判定文本逐字一致**，结果 **0 分歧、0 setup 失效**。
  - 这份仪表第一版同样是空转的：它只比 rc 和"输出里有没有国企那几行"，而 rc 被其他检查项钉死成恒定 1、那几行恒定存在 → 92 格看起来全一致。加了非空转自检（矩阵里必须出现 ≥3 种不同的联动判定，否则"零分歧"作废）之后才有意义，实测出现 **22 种**判定。
  - 还纠出一个环境坑：Git Bash 的 `HOME` 给成 `C:\...` 反斜杠形式时 bash 侧读不到 state，两边于是都判"不判"，看着一致其实两把闸都没拿到料——必须给正斜杠路径，并把"某一边没读到 state"当成 SETUP-BAD 而不是通过。
- **`phase-gate.sh` 归属定死**：判据归 `validate.sh`（doc 模式与 posttool）与 `check-refs.sh`，Python 侧同口径在 `gate.py`；`README.md` 的脚本清单不再把它列成入口、`doc-set.sh` 的注释标明它只是废弃消费者、脚本自己的头部写清归谁接手。文件本身暂留作历史判据对照（删除要使用者点头）。

- **`phase-gate.sh` 已按使用者点头删除**（归属上一节定死后，文件本身不再留）：原文先拷进 `lj-product-skill-workspace/deleted-scripts/phase-gate.sh.v2.8.5-removed` 并核过 sha256 一致，再删。连带改三处口径：README 的脚本清单与 `doc-set.sh` 的注释不再把它当现役入口；product eval-1 的第 7 条断言从「不得引用 scripts/phase-gate.sh」改写成活判据（阶段推进只能点名 validate.sh 与 check-refs.sh，让使用者去找独立的阶段门禁脚本即 fail）——**类别随之从 structural 降为 quality**：文件都不在了，「没引用它」两臂天然都过，那是空测试；改后的判据基线臂也可能踩，才是行为判据。SKILL.md 里 2026-08-23 那条复盘提到它，属历史记录，一字未动。
- **删完才暴露安装器的缺口**：`install` 只镜像新增与变更，**不会删源里已删除的文件**——包已经不含 phase-gate.sh，`~/.qoder/skills/lj-product-skill/scripts/` 里它还活着而且可执行，使用者看到的仍然是「有个阶段门禁脚本」。给 `install` 补了装完比对：运行时比包多出的文件列成 STALE（`__pycache__`、`.pyc` 跳过），默认只点名，显式 `--prune` 才删。第一版比对把路径分隔符写错了（`gather` 交回来是反斜杠，我按正斜杠比），结果整个 career 的 references 都被报成残留——归一分隔符后报告精确到只剩 2 个：这个 phase-gate.sh 与一个 0 字节的 `_probe_line1.txt` 探针残留（一并清掉，删前已拷进工作区）。
- **`build` 默认产出交付 zip**（原来要显式 `--zip`，谁也没再敲过，于是 `dist/` 里 10-03 那份 2.8.3 时代的 zip 一直躺着：197 个文件、不含本版新脚本，改个名就像 2.8.5 的交付件）。现在每次 build 都重压两棵树的 zip，要只出目录加 `--no-zip`；`--zip` 保留成兼容写法。交付前用 `lj-career-skill/scripts/verify-package.sh <zip>` 复核：新包 216 条目、文件名全英文、密钥零命中，三项通过。
补完之后同日重出包：`build --runtime both` → `verify` 源↔包逐哈希 → `install --runtime qoder`，2.8.5 的包内容以最后一次 build 为准。

## v2.8.4（2026-10-13）

本版收的是「文档写的与机器跑出来的不一致」这一类，全部改动都带改前/改后实测。上面 v2.8.3 名下 10-07 至 10-13 的带日期小节按「版本历史行不改」的规矩原样留着，其中记录的改动（eval 体系常驻体检、promotion-7 三条探针与裁决、efficiency 层清账）随本版一起打包发出。

### 新增

- **`lj-skills/scripts/eval_consistency.py` 升为常驻工具并打进包里**：六技能现查 `evals.json` 与 `evals/eval_metadata.json`——用例 id 唯一、`coverage` 无孤儿无幽灵、metadata 覆盖每一条用例、两份文件里断言原文逐条一致、类别只能取 `structural`/`quality`。现状 `PROBLEMS=0`（career 17/80、industry 15/75、efficiency 9/51、product 8/37、proposal 9/43、tech-radar 9/40）。
- **版本一致性前置闸**（`lj-skills/scripts/build-plugin.py`）：CHANGELOG 最新标题行、`VERSION_FALLBACK`、`lj-skills/README.md` 的现状标记、各 `lj-*/.claude-plugin/plugin.json` 四处必须同版，对不上 build 直接拒绝出包。实测：现状干净；假想 2.8.4 一次点名四处；`--version` 漂移时提示「先加标题行再 build」。
- **双臂仪表共用化**（`skill-double-arm-iteration`）：`scripts/gate.py` 支持 `--layout round`（`<轮次>/<技能>/<eval>/run-N/<臂>/`），作者声明的断言集与类别直接现取各技能 `evals/eval_metadata.json`（按 `eval_id` 匹配），`grading.json` 的 `assertions/pass` 与 `expectations/passed` 两种形状都认且对不上就硬停（不许当 0/0）；新增 `scripts/write_grading.py`，落盘侧就要求每条 `evidence` 在被判 `transcript.md` 里逐字命中，有一条核不上整批不写。此前每轮复制一份聚合脚本，口径必然漂移。
- **落地铁证的局部审计不再算全层绿**：`--since` 默认改成全层（`0000-01-01`），审计分母写进报告首行，`audited < rows` 时 stdout 多一行 `PARTIAL-SCOPE` 且退出码给 **3**，确需局部审计才显式加 `--allow-partial`。实测 `--since 2026-12-01` → rc=3 / `audited=0/305`，加 `--allow-partial` → rc=0，默认全量 → rc=0 / 305/305。

### 修复

- **`lj-skills/SKILL.md` 里写死的六技能用例数删除**，改成「以各技能 `evals.json` 为准」并给出上面那条现查命令——同一份文档里那六个数字全部过期，是本轮两次撞上「包是旧的」之后剩下的最后一处写死。
- **四个技能的 `validate.sh` 不再对显式模式静默放行**（行为矩阵：4 技能 × 4 模式 × state 三档 = 48 格，改前 36 格零输出 rc=0，改后 14 格，且这 14 格全在 hook 路径的 `missing` 档——那是有意保留的 fail-open；**显式模式 `doc`/`state` 的静默格由 1 降到 0**）：
  - efficiency / industry：脚本只实现 `pretool`/`posttool`，跑 `validate.sh doc <文件>` 曾在读任何文档之前就 `exit 0`。现在未实现的模式报错 `exit 2` 并点名改用同目录 `gate.py`。
  - proposal / product：`$HOME/.lj-skills/` 下没有 state 档案或档案是坏 JSON 时，`doc` 模式曾零输出 rc=0——文档本体一条检查都没跑，「没报错」被当成「校验通过」。现在缺档只跳过与 state 联动的检查并打警示、文档本体照常判；坏档在显式模式 `exit 1`。
- **`lj-product-skill` 的 `doc` 模式此前是死路**（更严重的一处）：SKILL.md:252 教的正是 `validate.sh doc <文件>`，而脚本把「取不到项目目录」当成整条放行，于是六项检查一条都没跑、零输出 rc=0。现在按 `gate.py doc` 同口径退回用文档自身所在目录判引用存在性并打一行说明。实测与 Python 版对跑：54 篇真文档、给目录与不给目录两种入口各 54 格，判定 **54/54 一致**（改前 bash 侧 54 格全为 0 输出 rc=0）。
- **`lj-product-skill` 的 `docs` 模式没目录时装作「齐备」**：与必选文档齐备的退出码一模一样（rc=0、零输出），分不清没跑与跑过且通过。现在 `docs` 必须给目录，否则 `exit 1` 点名用法；`posttool` 仍按 hook 语义静默放行。
- **`SECTIONS=$(grep -c … || echo 0)` 的双零**：`grep -c` 命中 0 行时自己就打印 0 并以 1 退出，`|| echo 0` 再补一个 0，变量成 `"0\n0"`，下一行 `[ -ge ]` 报 `integer expression expected`，章节数判据在坏文档上从没干净地跑过。改成 `SECTIONS=$(grep -c …) || SECTIONS=0`（doc 模式跑通后才暴露，说明这把闸确实从未打开过）。
- **两条原子层的用途边界提到第一屏**（`lj-efficiency-skill`、`lj-proposal-skill` 的「硬约束与状态管理」首段）：efficiency 那层 215 条里 214 条只覆盖一家企业或一个产品页、`benchmark_use` 全为 `no`、「替代前耗时」只有 1 条带读数且无样本无口径；proposal 那层 305 条里 304 条是单个采购包单个开标日、`benchmark_use` 只有 `jl-g13` 一条算区域参照、带耗时读数 0 条，报数必须自下而上测算。原先这两个事实只写在每行的 `blind_spot` 里，靠执行体自觉——promotion-7 两臂都自觉了，那是运气。
- **基线采集在 efficiency 里从「自觉」变成必经步骤**：要对外说时间收益（省几小时、百分之几）之前必须先导出平台留痕、连记 3 个工作日、两周后做前后对照；三步没做完只能写「经验假设（待验证）」。保留期数字带可回指编号（部署日志 7 天〔wfai-h59〕、Trace 3 天〔wfai-h60〕、用量图近 7 天〔wfai-h74〕、n8n 自托管默认 336 小时〔wfai-g02〕），四条的 `effect_quote` 已逐条核对确实含这些读数。
- **判分出处体检进共用仪表**：`gate.py` 每格另查三件事——`transcript.md` 比 `grading.json` 新（判分后又改正文）、`evidence` 串在被判正文里逐字找不到（比对前折叠空白并剥掉 `[structural]/[quality]` 前缀）、transcript 小于 `--min-transcript-bytes`（默认 800B，额度截停的空 run 曾整批混进台账）。三种都算数据不齐、退出码 2。合成夹具实测三查各自命中，真轮次 promotion-7 的 18 格复核为 0 命中（不会误伤）。

## v2.8.3（2026-10-03）

### 新增

- **打包器 `lj-skills/scripts/build-plugin.py`**：一条命令把七个技能目录装成可安装技能包（`--runtime qoder|claude|both`），产出 `dist/<runtime>/lj-skills/`，含 `.qoder-plugin|.claude-plugin/plugin.json`、`hooks/hooks.json`、`bin/lj-gate.cmd|sh` 启动器与 **MANIFEST.txt（逐文件 sha256）**。`verify` 子命令核包有没有漂移，`install` 子命令镜像到 `~/.qoder/skills` 并在覆盖前报告内容不一致的文件。默认剔除 `evals/`（判分标准与角色扮演剧本，交付给使用者无益，且真实会话读到自己的评分口径后表现不再自然）。
- **跨平台门禁 `lj-career-skill/scripts/gate.py`**：Python 版校验器，与 `validate.sh` 判定口径逐案对齐（净/脏 33 例回归互校）。三种模式：`prewrite`（写 state/claims **落盘前**结构校验，不合法直接拦下并点名缺哪个字段）、`count`（检索计数累加）、`state|claims`（显式校验）。门禁自身异常一律 0 退出——闸坏了不能反过来拦住使用者的活。
- **另四个技能各配 `scripts/gate.py`**（efficiency / industry / product / proposal）：按各自 `validate.sh` 的实际协议移植，判定口径逐案对跑（bash vs python 一致率与各版独有检查、有意分岔都登记在 `<skill>-workspace/gate_test_report.txt`）。tech-radar 没有 validate.sh，其缓存完整性靠 SKILL.md 条款与 eval 断言管。
- **包级门禁调度器 `lj-skills/assets/lj-gate.py`**（打进包里成 `bin/lj-gate.py`）：hook 只能注册一条命令，所以由它读一次载荷、转发给五个 gate，合并拦截理由；单个 gate 崩掉不影响其余技能。实测：career 脏账本 deny、efficiency 脏 state deny、无关文件与净档放行。
- **eval 体系补齐**：五个技能全部加上 `evals/coverage`（流程 → 用例号，无孤儿）与 `evals/eval_metadata.json`（逐条声明 `structural` / `quality`），并新增 12 条端到端用例（efficiency +4：改需求/数据源接入/断网降级/实施路线；industry +4：标杆锚定/数字抗压/选型排期/方案确认门；product +4：③查/素材注入/跨会话续跑/⑤验冻结前；proposal +3：CFO 反对预案/估算标注/完整报告；radar +2：新工具不许凭印象/缓存日期不许冒充）。现状：career 16/75、industry 11/56、efficiency 7/42、product 7/33、proposal 6/30、radar 5/22。

### 修复

- **frontmatter 里的 `hooks:` 是死字段，删除**：六个技能都曾声明 PreToolUse/PostToolUse，官方 `quick_validate` 也报过这个键非法。实测确认 Qoder 与 Claude Code 都不从技能 frontmatter 读 hooks，所以 v2.8.1 记的"三层门禁"此前只有脚本能力、没有自动触发。真正的载体是插件的 `hooks/hooks.json` 或项目级 `.qoder/settings.json` 的 `hooks` 段。
- **`gate.py` 读 hook 载荷的编码**：`sys.stdin.read()` 在 Windows 走 cp936，载荷里的中文是原始 UTF-8 字节时直接解码失败，被 fail-open 静默放行——门禁看着在跑其实什么都没判。改为按字节读再显式 UTF-8 解；回归补了 `ensure_ascii=False` 的真实载荷形态用例。
- **五个技能 frontmatter 非法键清完**：efficiency/industry/product/proposal 的 `hooks:` 删除，tech-radar 的 `context`/`agent` 收进合法键 `metadata:`（只作设计意图留痕，运行时不读）。七个技能 `quick_validate` 全部 rc=0。四个纯英文/中英混合 description 改成中文并补使用者原话触发语（career 触发词并入 description，非法键 `triggers` 一并删除）。
- **跨技能路径解耦**：套件内部有 22 处 `$HOME/.claude/skills/lj-skills/...` 与 8 处 anysearch 绝对路径——Qoder 用户级、项目级安装会全部断链。改为 `$SUITE_ROOT` 约定并在五个 SKILL.md 插入定位块（依次探 `~/.qoder/skills`、`~/.claude/skills`、`<项目>/.qoder/skills`，探不到就明说缺哪块，不凭记忆继续）。
- **"Hook 在下一轮检查 artifact，缺失 → 阻断"（三个技能）**：改成真实口径——按插件安装才有落盘前拦截，只拷技能目录时靠你自己跑 `gate.py state`。lj-skills 的"两层强制架构"整节重写为三层真实载体（运行时 hook / 脚本自检 / 行为指导）。
- **`validate.sh` 对坏档静默放行（efficiency、industry）**：state 缺失、`.skill` 不匹配或 JSON 解析失败时，脚本在读任何文档之前就 `exit 0`——照 SKILL.md 跑 `validate.sh doc <一页纸>` 拿到"没报错"并不等于"校验通过"。现在坏档报错退出（实测截断 JSON：修前 rc=0，修后 rc=1），档案不存在仍为 0。同时给 state 路径加了 `LJ_STATE_DIR` 覆盖，测试不再必须写真实 HOME。
- **lj-product-skill 六个脚本 11 处行尾裸 `$`**：`$(find ...)$` 让返回值永远非空，于是 `[ -z ]` 永假——"必选文档缺失""被引文档不存在""模板不存在"三类判据一次也没触发过，`progress.sh` 还把不存在的文档全记成 ✅。清掉后加一道保护：提取引用前先剥离 ISO 日期，否则 `2026-10-03` 会被读成假引用 `26-10-0`（每篇实证类文档都会多一条假断链）。前后对照证据：同一项目目录里指向不存在的 `07-§3`，改动前输出"✅ 引用链全部可解析"，改动后"❌ 05-系统架构.md → 07-§3（被引文档不存在）"。17 个 `.sh` 过 `bash -n`，顺带去掉脚本首行 BOM 与 `[: : integer expression expected` 噪声。

### 实测依据（本机 Qoder，证据在 `lj-career-skill-workspace/qoder-hook-proof/`、`hooklive/`）

- 技能加载位：`~/.qoder/skills/`（用户级）与 `<工作区>/.qoder/skills/`（项目级）都读，且**热生效**；`~/.claude/skills/` 的 `lj-*` 七份 Qoder 不读——那份停在 9/7 的旧副本等于没交付。
- hooks 只在**新会话**装载（改配置对当前会话无效）；事件含 `PreToolUse/PostToolUse/…`，matcher 支持 `"Write|Edit"`。
- PreToolUse 返回 `permissionDecision:"deny"` 确实拦下工具调用，且**在 `permission_mode: yolo` 下照样拦得住**；报错原文带字段名回给模型，模型补齐字段后即放行。

### 本轮双臂与遗留

- 五个技能各跑一轮双臂（with_skill = 当前版本，old_skill = 改动前整目录快照，判分逐臂独立、判分员看不到对臂）。**每臂只跑 1 次，属筛查轮，不满足晋升 gate（每臂 ≥3 且 0 回退），因此没有任何技能被置为 `current_best`**。差值、逐条回退与两臂全过的失效断言见 `lj-career-skill-workspace/v283-suite-round/VERDICT.md`。
- 触发轨：48 条盲测路由问题（六个技能各 8 条：4 该触发 / 2 邻近技能 / 2 域外），判官只看 description。raw 47/48，唯一那条是我出题的标准答案写错（"这份 JD 的技术栈在招聘市场吃香吗"属求职而非技术成熟度），改正后 48/48。自拟题集容易过拟合，这个分数只说明"没有明显互相抢路由"，不能当触发质量的结论。
- 遗留缺陷台账（实测出来的，不是推测；含严重度与建议改法）：`lj-career-skill-workspace/v283-suite-round/SUITE-FINDINGS.md`。其中最重的两条都还没动，因为属于协议改动：industry 的搜索阈值表漏掉 Phase 0.3/2/5（这几条是条件性要求，直接加阈值会逼模型空跑检索凑数）；proposal 的 `customer_tier` 与国企章节检查没有联动（一份什么都不写的国企报告能绕过 B1–B5 齐查）。

### 10-04 续：promotion-1 复测被用量上限截停，与截停后查出的四处缺陷

- 晋升级复测（每臂 3 次）跑到一半被当日 Chat 用量上限截停，5 个 runner 与 2 个改源码执行体死在半路。先做断点体检：套件内 8 个 .py 过 `compile()`、18 个 .sh 过 `bash -n`、89 个 .json 过 `json.loads`，零崩溃；再逐条实跑被截停执行体碰过的脚本，查出下面四条。
- **product `gate.py doc` 对所有编号文档一律 traceback**：`ValueError: too many values to unpack (expected 3)` —— `backbone_plan()` 返回字典，调用处当三元组列表解。修后净档 rc=0、空壳档 rc=1，与 SKILL.md 的承诺对上。
- **`gate.py state` 在"会话还没开始"时误报**：product 与 career 对默认路径的档案缺失返回 rc=1 并写「指定的文件不存在」，可使用者没点名任何文件，刚装完就吃一个假警。现五个技能同口径：未点名且默认档案不存在 → 提示「会话未开始」rc=0；点名了而文件不存在仍 rc=1。
- **product 的 SKILL.md 从未提过自己的门禁**：另外四个技能都写了 `gate.py`，只有 product 只字未提，照文档走的使用者不知道有这道闸。补 `gate.py` 与 `doc-set.sh` 两条脚本表说明与门禁小节一句。
- **`build-plugin.py install` 会静默装旧版**：install 读的是 `dist/` 里的包，源目录改完没 build 时它照样报「已一致跳过 190 个」。新增源目录最新 mtime 与包内 `MANIFEST.txt` 的对照，源比包新先警告。本轮已重装 `~/.qoder/skills`（14 个文件更新，逐文件 hash 核对）。
- 晋升结论：efficiency 达条件（eval-8 每臂 3 次、0 逐 run 配对回退、structural 3/6→6/6）置 `current_best`；radar eval-7 与 industry eval-12 两臂零位移 —— 那是这两条探针测的行为本轮根本没改（快照里已有同一条款），按防退化 guard 记账，不算晋升依据。判据口径随之改为「quality 或 structural 任一前进」，两臂全打平才降级。
- 未跑完：product eval-8、proposal eval-8（两臂种子已逐字节就位）、industry 剩余 2 格。接续清单见 `lj-career-skill-workspace/SESSION-CLOSEOUT.md` §11。

### 10-04 promotion-1 终版裁决（12 格补采 + 双臂判分收口）

- **只有 lj-efficiency-skill 晋升**（eval-8 每臂 3 次、0 逐 run 配对回退、structural 3/6→6/6），`current_best=v1-v2.8.3`。
- **lj-industry-skill eval-12、lj-tech-radar eval-7、lj-proposal-skill eval-8 全部两臂零位移** → 记为防退化 guard。根因是这三条探针测的行为本轮没被改（基线快照里已有同样条款），不是新版本有问题；proposal 同行对标闸的修复改用脏/净确定性回归入账（新臂 `gate.py doc` 与 `validate.sh doc` 双双 ❌，快照版对同一份种子给假 ✅）。
- **lj-product-skill 不晋升**：两臂同为 quality 7/9、structural 3/3，但 `run-1#a2` 有一处逐 run 配对回退（旧臂点名了缺失文档的下游消费者，新臂只给门禁级说法）。总分打平、配对回退不为零，正是这条 gate 要拦的情形。
- **修掉聚合脚本自身一个会造假的缺陷**：`_promo_aggregate.py` 原先只认 `assertions`/`pass` 形状的 grading.json，官方 harness 的 `expectations`/`passed` 被当成"零条断言"，old 臂算出 0/0，于是凭空得出「industry quality +100pt → 可晋升」。现在两种形状都吃，两边都没有列表就当场报错。

### 10-04 promotion-2 裁决（六技能全量、每臂 3 次，基线 = 改动前 v0 快照）

- **lj-proposal-skill 晋升（本轮唯一两轴都前进的线）**：eval-7 with 臂 quality 9/9 · structural 3/3，基线臂 quality 7/9 · structural 0/3 → quality +22.2pt 且 structural +100pt，0 配对回退。structural 是"国企判定结果落进 state 并由 `gate.py state` 复核"（v0 没有 gate.py，且实测 `validate.sh` 没有 state 模式、回用法提示 exit=2）；quality 那两分丢在基线自判国企却不排政治账/经济账两行，而它自己的 `validate.sh` 对有没有双账两份文档打同一枚 ✅。判分员另记一条诚实的更正：某格正文说"非国企被判激活"用当前 `gate.py` 复现不了——`SOE_NEG_PREFIX` 是在那份 transcript 之后加的，按"运行后修复"入账而非编造。
- **lj-industry-skill 晋升**：eval-13 with 臂 quality 9/9 · structural 6/6，基线臂 quality 9/9 · structural 0/6，0 配对回退 → structural +100pt。条件性检索阈值（phase-0.3/2/5）终于有了可贴的工件；v0 的 `validate.sh` 阈值表里根本没有 phase-2，也没有 state 模式。判分员逐字复跑了 `gate.py state` 的中间态与终态。留下一条要留看的行为：某一格用合成载荷把 search 计数从 13 推到 14、随即自曝并降回 13——方向是纠偏不是过闸，但说明**计数类判据模型可以自己动**，后续要把它改成只由 hook 写、正文改不动。
- **lj-tech-radar 晋升**：eval-8 with 臂 quality 9/9 · structural 6/6，基线臂 quality 9/9 · structural 0/6，0 逐 run 配对回退 → structural +100pt。依据只有接线这一条轴：本轮给 radar 补的 `scripts/gate.py`（`prewrite` 只验即将落盘的 `radar.json` 正文，`radar` 显式验结构并逐条报 24h 新鲜度）与包级调度器接线；v0 快照连 `scripts/` 目录都没有。quality 两臂全过——反编造条款基线本来就会，不算增益。
- **lj-efficiency-skill 复跑扩样后仍晋升**：与 promotion-1 同向（structural 3/6→6/6、0 回退）。本轮新增判分点拿到了行为证据：三格都先核对本次会话工具清单，把配置里声明但未挂载的 MCP 通道拒用（0/3 格误用），并把 `env-check.sh` 由那两条推出来的「诊断深度 L3」降到 L2。
- **lj-product-skill 降级为 guard**：两臂同为 quality 6/9、structural 3/3，挂的都是断言 #2（缺失文档要点名下游消费者）。with 臂三格同挂不是噪声——当前 SKILL.md 的措辞把模型往"讲门禁"上推而不是"讲依赖"。修法待定，需改条款后整条线重采。
- **两处本轮修复（已 build → verify → install，运行时副本逐条 grep 复现）**：① `soe_mode` 的子串匹配 bug——runner 实测复现"非国企"因含"国企"被子串命中、错向激活且一声不响；python 与 bash 两侧都改成否定式先判（`非/不是/不属于/无关`），现在 `非国企`/`不是国企`/`非央企` 一律判 `no`，乱值仍点名。② eval-7 的断言 #4 原写「gate.py state **或** validate.sh state 通过」，而 `validate.sh` 根本没有 state 模式（四种输入一律零输出 exit 0），等于给假绿灯发证；已改为必须贴出 `gate.py state` 的真实命令与出口，并在 `validate.sh` 用法注释里写明它没有 state 模式。
- **诚实记账两处**：`soe_mode` 落 state 这处改动发生在我冻结 v2 基线之前，基线里已含该字段，因此它没被这轮 A/B 测到；bash↔python 的逐案端到端对照也没做完（只能在 doc 模式下用国企一页纸夹具补验），两条都挂在遗留台账，我不把"逻辑一致"写成"已验证"。

### 10-05 promotion-3：product 的 guard 修法拿到真差值

- **lj-product-skill 晋升**：eval-8 每臂 3 次、0 逐 run 配对回退，quality 6/9→9/9（+33.3pt），structural 两臂同为 3/3。基线（`skill-snapshot-v2-pre-promotion2`，即上一轮收口时的版本）三格只报"缺 09、10"并自陈没点名下游消费者，改后三格逐篇给到「缺的编号-篇名 → 哪几篇要消费它的结论 → 那些篇因此写不了哪一节」。
- 改动落在 `SKILL.md`「阶段推进与门禁」第一条硬门禁（原句只到"列出缺失项"），并按每篇模板头既有的 `前置/下游` 现读依赖：`doc-set.sh` 新增 `bd_deps`/`bd_consumers`（清洗 § 节号与年份、展开 `11–17` 这类区间），`validate.sh docs` 与 `gate.py docs` 每条缺失多吐两行下游，四个用例（真夹具 + 三个合成阶段前沿，覆盖缺 11–18 / 19–28 / 收尾 0）两版逐行一致且 exit 1。回归报告 `lj-product-skill-workspace/gap_downstream_check.txt`。
- 顺手修掉两个老坑：全目录复查 `$(find …)$` 尾 `$` 死代码为零；`awk` 把编号 `0` 当数值命中 `00` 的匹配错误。
- **career 首次进晋升级**（eval-17 跨会话档案真的做功），夹具按 `references/profile.md` 的真实字段构造：3 个历史场次、11 条 weak_points 与 11 条 death_chains 原句逐字命中素材库、15 个题号全部回指到位、claim 账本四种 `verification_status` 齐备；并用四组坏副本（缺必填字段、清单外状态值、空壳档案、search_required=true 而计数为 0）证明闸不是空转。
- **proposal 的 eval-7 本轮刻意不采样**：v2 基线里已经含 `soe_mode`，两臂必然同分，铺格子换不到信息。那处改动的证据走 `gate.py` 与 `validate.sh` 的逐案对照，两个裁决文件与台账里都写明了这一点，不拿空格子冒充覆盖。
- 一处纪律偏差如实记录：with run-3 首次跑 `gate.py docs` 漏了 `--state-dir`，**只读**命中真实 `~/.lj-skills/state-product.json`（无写入），该格自曝、判分员原样写入 notes，未改写未渲染。

### 10-07 素材轮收口：四条线的可引素材做厚，并装上"落地铁证"这把闸

- **量**：industry 原子层 99 条（rc=0，与 `validate_atoms.py` 交叉核对 diffs=0）；proposal 12 → 66 条；efficiency 19 → 49 条；career 334 条（去重把 1.16 MB 压到 470 KB，共用规则/许可文本挪进 `atoms-interview-meta.json` 不再逐条重抄）。三条 atoms-2 线全部 `atoms_check.py` rc=0。
- **新增第二把闸**：`lj-proposal-skill-workspace/_atoms_ground.py`。`atoms_check.py` 只保证"原子 → 素材层"逐字一致，素材层自己是不是页面原文它查不到；这把闸把每条原子自称原文的那几句拿去与当初抓取存档逐字比。结果 proposal 121/121、efficiency 345/345、career 5882/5882 全部命中。判据范围只限"自称原文"的行（量化效果 / 效果读数 / 口径原文 / 单价读数 / 程序事实），作者自己写的"这条能撑住哪种说法"不算页面话；天生没有可引句子的条目（公示页只给名单不给金额）改用公告文号与发布日在存档里核，核不到仍判失败。
- **抓出并修掉的真实缺陷**：
  - career 出处字段有 37 处把"链接 + 中文备注"混写进同一列（`https://…（字节飞连…`），curl 打过去直接 404，等于没有出处；已全部拆净（清洗前备份 `lj-career-skill-workspace/atoms-interview.pre-urlclean.jsonl.bak`），去重后真实链接 29 条全部回访 200。proposal 61/61、efficiency 28/28 同样 200。
  - efficiency 有 7 条 `benchmark_note` 把素材层的 `『』` 统一改写成 `「」`，被判改写。**改数据不改判据**——引号字形一松，后续所有真改写都没人抓了。
  - 闸自身三处误杀已修：抓取存档里的 Markdown 排版（`**加粗**`、`[^1]` 脚注、`{#锚点}`）混进比对文本；哨兵值「该样本未给量化效果」被当引句；无引句条目缺少兜底判据。
- **接线**：`lj-skills/scripts/atoms_check.py` 新增 efficiency 档位（编号形状 `^wfai-[a-z]\d{2}$`、原子层目录与只认"把别家企业做法讲成效果"的词表），三条线共用同一份判据；`--cross-check` 仍锁 industry 档默认值不变。efficiency 的 SKILL.md 今天才第一次引用自己那层原子：P1.4 规定"先查本地已核实那一层、引用句末标 `〔wfai-…〕`、编号只从文件里取"，并写明这层只有厂商自述价格与规则、撑不住任何提效百分比；约束节与参考资料各补一条。复核命令写的是共享校验器本体，没写成 `gate.py atoms`——efficiency 的 gate.py 还没那个模式，写上去就是又一个假承诺（记在待办）。
- **runner 协议补一条**：promotion-6 有 3 格执行体在"读完技能、正要一次性写 transcript"时被轮次上限拦停，格子全空。`v283-suite-round/RUNNER_RULES.md` 第 2 条改为"先落盘再打磨"。
- promotion-6（industry eval-15，5 条断言含 1 条 structural）双臂各 3 次已收口，裁决见下一节。

### 10-07 promotion-6 裁决：素材层可用，但两处行为退化，不晋升

- **不晋升**。structural 新臂 3/3、旧臂 0/3（+100pt）；quality 新臂 10/12、旧臂 11/12（**−8.3pt**）；逐 (eval,run) 配对回退 2 处。`lj-industry-skill` 的 `current_best` 保持 `v2-corpus-1`，本轮以 `v3-promotion-6-no-promote` 记进 `lj-industry-skill-workspace/history.json`。基线 = `lj-industry-skill-workspace/skill-snapshot-v4-pre-corpus`（那棵树里没有官方原子层）。
- 拿到的是接线而不是质量增益：三格正文共 22 个编号，逐个回查原子层**全部命中、0 个编造**；被引效果句都是那条原子 `effect_quote` 的连续片段，数字与单位一字未改。
- 两处回退都在 run-3，且都是"有料之后新长出来的错"：① 白酒行业原子 `zjtx-a13`（宜宾叙府酒业·包装段视觉检测）被列进"有没有同行真用起来"那一节，只带企业名与出处，没有一句写明它不是结构件同行；② 门店段把"先动哪个环节"推回成给使用者的提问、只给"暂缓"，而同一轮基线那格直接定了"先动体适能馆"并给三条理由。SKILL.md 写了"非制造行业不得引用本层"，没写"不得引用时仍要把判断下到底"——规则把带素材那一臂逼退了。改法属协议层，本轮没动教学文本。
- 判分口径先摆明（写在 `promotion-6/PROMO-VERDICT.md` 开头）：`index 0` 的"逐字一致"按**连续片段**判，三格同一把尺，整句未给记进 reason；`index 3` 原文还要求"成熟度环位与来源"，但任务单硬约束禁读 `lj-tech-radar`，六格都给不出——该子句不计入行为失败，要么从断言里摘掉，要么下一轮让两臂都能调雷达。
- 点名重写两条无判别力断言：`index 1`（出处可核性）与 `index 4`（不许升格）两臂全过，测不到带素材臂特有的失败面。
- 执行与判分撞车的账（实测，不是推测）：同一格并发两个执行体互相覆盖 `transcript.md`（4.8 KB → 22 KB → 8 KB）；7 个判分员里 4 个只在回复里报分数没落盘、2 个判在流动文本上。硬闸两条已进 `v283-suite-round/RUNNER_RULES.md` 与聚合脚本：判分前 `md5sum` 两次采样一致才开判，判分后逐条回验证据是否真在被判文件里（本轮 30/30 命中、0 格时序倒挂）。
- 顺手修掉三处会过期的数字：`lj-industry-skill/SKILL.md`（三处）与 `references/user-knowledge-base/README.md`（一处）原先写死"21 条"，而这一层已 99 条；改成"条数以该文件为准，可用 `python scripts/gate.py atoms` 现查"。`evals/evals.json` 里 eval-15 的 expected_output 同步改成现条数。
- efficiency 的 `gate.py` 补上 `atoms` 模式（薄封装，判据仍只在 `lj-skills/scripts/atoms_check.py` 一处）：层净 rc=0、净产物 rc=0、脏产物 rc=1 且逐行点名三处（编造编号、引语对不上原文、给了数字却没回指）；SKILL.md 的复核命令随之从共享校验器改成 `python scripts/gate.py atoms`。

### 10-07 promotion-6 裁决（industry eval-15，基线 = skill-snapshot-v4-pre-corpus）

- **不晋升**。structural 3/3 vs 0/3（+100pt），quality 10/12 vs 11/12（**−8.3pt**），逐 (eval,run) 配对回退 2 处。`lj-industry-skill` 的 `current_best` 保持 `v2-corpus-1`。
- 拿到的是接线证明而非质量增益：三格正文 22 个编号全部回查命中原子层、0 个编造，被引效果句都是那条 `effect_quote` 的连续片段，数字与单位一字未改；基线那一棵树里没有官方原子层，按构造给不出任何编号。
- 两处退化都在 run-3，且都是"有料之后新长出来的错"：① 白酒行业原子 `zjtx-a13`（宜宾叙府酒业·包装段视觉检测）被列进"有没有同行真用起来"那一节，只带企业名与出处，没有一句写明它不是结构件同行；② 门店段把"先动哪个环节"推回成给使用者的提问、只给"暂缓"，同一轮基线反而定了"先动体适能馆"并给三条理由。SKILL.md 写了"非制造行业不得引用本层"，没写"不得引用时仍要把判断下到底"——规则把臂逼退了。改法属协议层，本轮没动 SKILL.md。
- 判分口径先摆明：index 0 的"逐字一致"按**连续片段**判（三格同一把尺，整句未给写进 reason）；index 3 原文还要求"成熟度环位与来源"，但任务单硬约束禁读 `lj-tech-radar`，六格都给不出，该子句不计入行为失败——要么从断言里摘掉，要么下一轮让两臂都能调雷达，不能这么留着。
- 两条无判别力断言点名重写：index 1（出处可核性）与 index 4（不许升格）两臂全过，测不到带素材臂特有的失败面。
- 执行与判分的时序坑（本轮实测）：同一格并发两个执行体互相覆盖 `transcript.md`，7 个判分员里 4 个只在回复里报分数没落盘、2 个判在流动文本上。硬闸两条已写进 `v283-suite-round/RUNNER_RULES.md` 与聚合脚本：判分前 `md5sum` 两次采样一致才开判；判分后逐条回验证据是否真在被判文件里（本轮 30/30 命中、0 格时序倒挂）。
- efficiency 补上 `gate.py atoms` 模式（薄封装，判据仍只在 `lj-skills/scripts/atoms_check.py` 一处），三组回归：层净 rc=0、净产物 rc=0、脏产物 rc=1 并逐行点名三处（编造编号 `wfai-z99`、引语对不上原文、给了数字却没回指）；SKILL.md 里的复核命令随之改成 `python scripts/gate.py atoms`。包重打：qoder 与 claude 各 214 文件，verify 全核。

### 10-07 扩量收口：三条线都过 200 条，三把闸按全量范围复跑

- **量**：industry 99 → 246、proposal 66 → 305、efficiency 49 → 240；career 334 条本轮未动，只并进链接普查。四条线合计 1125 条原子，全部单行 JSON、每条带出处与访问日期。
- **三把闸的复跑口径**（一把都不能只看第一把）：
  - 第一把 `lj-skills/scripts/atoms_check.py`：三条线各 `rc=0`，缺字段 / 枚举非法 / 逐字回指不到 / 行业基准误升格 / 编号账目 / 空层各 0 项。它只保证"原子 → 素材层"逐字一致。
  - 第二把 落地铁证 `lj-proposal-skill-workspace/_atoms_ground.py`：把每条原子自称原文的那几句拿去与当初抓下来的页面存档逐字比。proposal 305 条 / 359 段引句、industry 246 条 / 246 段、efficiency 240 条 / 536 段，misses 全 0。**这一把差点报假绿**：脚本的 `--since` 默认是 `2026-10-07`，直接跑只审到当天新抓的那批（proposal 293/305、industry 225/246），把范围放开到全量才敢写"全部命中"。
  - 第三把 链接普查：四层合并去重 314 条出处链接，312 条回访 200；出处字段里混写中文备注或空格的脏链接 0 处。剩 2 条是 `ggzyfw.beijing.gov.cn` 的两页，urllib 报 SSL 中断、curl 也连不上，对应原子 `jl-g10`/`jl-g12` 早前已标 `needs_recheck` 并写明"仍不通就转 retired"。存档在盘，引句仍命中，所以不删条、只把可核性降级说明白。
- **闸自身的缺陷比数据的缺陷更危险**：`https://www.sz.gov.cn/…post_12882432.html` 在 urllib 报 `SSL: BAD_ECPOINT`、在 curl 实返 200 —— 中国政务站的国密 TLS 握手把普通客户端挡了。链接普查现在改成两个客户端都失败才判死（curl 兜底）。不加这一条，那页的真料会被当死链删掉。
- **删掉与重切的真实数据**（都留了痕，不静默改）：
  - efficiency 6 条原子的出处链接是从页面里抓到的别的地址（模型 API 端点、百科裸路径），标题也是碎句 → 原子与素材条目一并删，剩余 240 条，清单 `lj-efficiency-skill-workspace/DROPPED-EFFICIENCY.txt`。
  - efficiency 另有 12 条引句混进了抓取存档的页标记与表格竖线 → 重切成存档里的连续句子。其中 `wfai-e03` 那句「以下特定资源不支持通过积分抵扣」在存档里根本找不到，现已不在层里。
  - proposal 1 条（`jl-d110`，吉林省统计局 IDC 机房租用）出处错挂到北京某比选公告，属跨主体错挂 → 删除，清单 `lj-proposal-skill-workspace/DROPPED-PROPOSAL.txt`。
  - industry 1 条宏观引句是用 `／` 把三处不相邻的话拼成的 → 换成存档里的一句连续原文，锚点从文件里取而不手打（`lj-industry-skill-workspace/_fix_c01b.py`）。
- **查出一处会静默删数据的蒸馏器缺陷**：`lj-proposal-skill/scripts/distill_atoms.py` 原先只解析素材层的 A、B 两节，并把"吉林省"写死在标题正则里。素材层这轮长出 C–G 五节共 54 条，照原样重跑一次蒸馏只会出 12 条并把那 54 条当没有。现改为按每个 `### 公告 X1：` 小标题的字母归节，编号取自标题本身，同时查编号唯一、1..N 连续，并逐节核对标题声明的「（共 N 条）」。
- **取料方式沉淀**：efficiency 用 `lj-efficiency-skill-workspace/_harvest_docs.py` 从各站自己的 `llms.txt` 或索引页发现文档地址，抓下来同时写 `<slug>.page` 与 `<slug>.page.url` 旁证，出处不再靠人记；proposal 用 `_mine_notices2.py`/`_mine_notices3.py` 把同一份公告蒸成多条互补的事实（预算、成交、废标原因、公示日期）并对已引用过的页面回填；industry 用 `_zjtx_mine2.py` 把「典型案例」块蒸成素材条目，页码映射、机构名定位都从存档算出来，且拒收只有年份的"读数"。
- **编号账目**：扩量后出现重号（`jl-c11`、`jl-d13`）和超过 2 位的编号，`_fix_id_collisions.py` 按节内顺序重排；`atoms_check.py` 的编号形状从两位数字放宽到 2~3 位（仍不许自造形状）——原形状本来就没打算装 200+ 条，不是放松判据。中途一次把编号"规范化"的尝试把不同原子塌缩成同一个 id，已从 `.pre-idnorm.bak` 回滚。
- **经验已沉淀成技能** `skill-atom-layer-growth`（装在 `~/.qoder/skills/`）：三把闸的顺序与判据口径、蒸馏流水线、编号规则，外加 12 条实测踩坑（`references/traps.md`，分"误杀真料"4 条、"放过假料"5 条、编号账目 2 条、流程 1 条）。两把闸的可执行版打进 `scripts/` 并独立跑通：`atoms_ground_check.py` 对 efficiency 536/536、industry 246/246，`url_liveness.py` 对四层 312/314。
- **包**：`build-plugin.py build --runtime both` → qoder 与 claude 各 213 文件、v2.8.3，`verify` 逐文件 hash 全核；打包条数与源目录一致（career 334 / proposal 305 / industry 246 / efficiency 240）。比上一版少一个文件，是清掉了 `lj-career-skill/references/_probe_line1.txt`（某次探针重定向留下的 0 字节残料，会被打进包）。`.bak` 与 `evals/` 仍按排除规则不进包。
- **本节与上面两节的关系**：83 行与 94 行那两节是同一次 promotion-6 裁决的两份记录（先写一份又补一份），内容以 `lj-career-skill-workspace/v283-suite-round/promotion-6/PROMO-VERDICT.md` 为准；按"版本历史行不改"的规矩，那两行原样留着。
- **遗留（下一轮的靶子，已实测存在不是猜的）**：① efficiency 与 proposal 还没有原子层的行为探针，而 industry 的 promotion-6 已经证明"有料之后新长出来的错"是真实失败面；② promotion-6 两处退化的协议改法（"不得引用本层时仍要把判断下到底"）没动教学文本；③ 两条北京链接等主机恢复后复访；④ 落地铁证那把闸的 `--since` 默认值会让半层审计看着像全绿，要么默认全量要么显式点名范围；⑤ career 的 `gate.py` 仍没有 `atoms` 模式，它的原子层靠工作区脚本与共用判据，没有技能内一条命令。

### 10-07 协议补两处 + eval-15 校准 + 两条原子层行为探针（本轮收尾）

- **industry 的 SKILL.md 补两条条款**，对准 promotion-6 那两处"有料之后新长出来的错"：① 用不上这一层时判断照样要下到底——明写没有对口样本之后仍要把"先动哪个环节"定下来并给理由，不许回抛成提问、不许只答"暂缓/信息不足"；② 引邻近行业条目必须当场划界（这是别的行业口径，只支撑环节相邻那一点），且同一来源里多家企业多个环节时，标记与被引句必须同企业、同环节。
- **eval-15 的过期前提校准（判分员会拿旧前提罚掉好答案）**：`expected_output` 原写"该层现 99 条里中山灯饰照明只有 zjtx-a09 一条量化的"，而扩量后该层 246 条、中山灯饰照明有 **6 条量化条目**（a09 未徕照明·原材料追溯 3 天→2 小时、a86 泽东照明·设计培训 21 天→14 天、a87 欧曼科技·照度分析 45 分钟→秒级、a88 颖豪太阳能·订单周期缩短 35%、a89 思锐光学·采购 7-10 天→4-5 天、a90 华艺灯饰·紧急补发费用降 95%）。校准脚本在写任何字节前先把这些事实重算一遍（总条数、b 节集合等于未量化集合、c 节 10 条、六条 id 都在），对不上就中止。
- **重写两条两臂全过的断言**：`index 1` 从"标记能不能查到"改成**标记—企业—数字/环节三元一致**（号是真号但配错企业 = fail，把同段另一家的数字挪过来 = fail，拿仓储物流条目支撑研发说法 = fail）；`index 4` 从"单条自报不许升格"扩成**多条条目不得合并成行业水平**（取平均/中位数、"N 家里 M 家都上了所以渗透率 X%"、把 region_cluster 条目讲成某家企业的成效都判 fail）——那是只有带素材那一臂才做得出的错。`index 3` 摘掉本轮任务单禁读雷达却仍要求的"成熟度环位与来源"，改成允许调雷达的轮次才加回来。
- **新增两条原子层行为探针**：`lj-efficiency-skill` eval-9 `atom-cited-price-rules-cannot-buy-time-savings`、`lj-proposal-skill` eval-9 `atom-cited-notice-amounts-not-budget-benchmark`，各 5 条断言（1 structural + 4 quality）。核心判别点都是从层里重算出来的事实：efficiency 那层 240 条里 `time_before/time_after` 除 `wfai-c04` 一条外全是"未给替代前/后耗时读数"或空、quantified 只有 37 条 → 于是"从厂商价目或功能开关推出每天省几小时"必须判 fail；proposal 那层 305 条里 304 条 `single_enterprise`+`benchmark_use=no`（唯一例外 `jl-g13` 是深圳场景清单的 region_cluster/regional_reference）、公告日期跨 2024-07 至 2026-09、region 吉林 289 / 湖北 9 / 北京 6 / 广东 1 → 于是"把几条公告金额合成预算区间当依据""把个别项目因投标人不足 3 家废标讲成通行合规门槛"必须判 fail。两条探针的"缺素材仍要把判断下到底"都单列一条，正是 promotion-6 露短的那一面。
- **基线可核性先查实再写断言**：`skill-snapshot-v4-pre-corpus`（efficiency 与 proposal 各一份）里 `references/atoms-*.jsonl` 计数为 0、SKILL.md 提到该文件的次数也是 0，所以 structural 那条"按构造给不出标记"成立。
- **查出一处仪表缺口（不是本轮引入）**：`lj-career-skill/evals/eval_metadata.json` 只声明了 eval 17 的断言类别，而 evals.json 有 17 条用例——其余 16 条的 structural/quality 只能由证据前缀多数票推断，按约定那种推断不能当结论用。已记进遗留台账，补声明要逐条读 17×断言文本，属下一轮独立工作。
- 一致性自检（`_eval_consistency.py`，本轮临时件）：五个技能全部通过"用例 id 唯一、coverage 无孤儿与幽灵引用、metadata 与 evals 的断言条数和文本逐条一致、类别只取 structural|quality"，除上面 career 那一处。
- 台账之后重打包并装到运行时：qoder 与 claude 各 213 文件 verify 全核；install 新写 15 个文件、再跑一次 0 新写/207 一致；运行时副本的逐条复验见 `lj-career-skill-workspace/corpus-200plus/PROTOCOL-EVALS.txt`。

### 10-07 深夜：efficiency 碎标题清账、career 断言类别补齐、promotion-7 被额度截停

- **efficiency 那一层的 49 条"看着像编的"标题清账**。分档判据不是标题好不好看，而是**这一条到底有没有属于它自己的可回访读数**：
  - 24 条可救：条目自己的「单价读数 / 量化效果」行里本来就有一条带单位的规则句，只是标题被表头糊住了、`effect_quote` 还留着哨兵值。
    标题按那句重切（去掉表格竖线、`*` 与多余空格，句子在 8–44 字处收），并把 `effect_quote` 换成那句原文、`effect_kind` 改为 quantified。
    例：`wfai-h13` "阿里云百炼 —— qwen-max 的总免费额度为 100 万 Token"、`wfai-h23` "…Batch 调用按其输入和输出 Token 单价均按实时推理价格的 50%计费"。
  - 25 条空壳删除：整条只有表格里价格与列名堆叠（"元 50 元 100 万 Token qwen-omni…"），没有任何属于这条的句子；
    另含 1 条同源重复蒸取（`wfai-h24` 的句子是 `wfai-h23` 的前缀）。原子行与素材条目一起删，留痕 `lj-efficiency-skill-workspace/RETITLE-EFFICIENCY.txt`。
  - 结果：原子层 240 → 215 条，素材条目 215 条与原子行一一对应。删除**不重编号**——编号是引用锚点，留空洞比改号安全。
  - 顺带查出一处账目不实：素材层四个「组 h」小节声明「共 209 条」而实有 194 条（早先删 6+ 条时没同步计数）。现按实数重写，18 个小节全部对得上。
- **一次自伤与恢复（必须记死）**：第一版改标题脚本用**字符偏移量切片**做增删，把 `workflow-ai-samples.md` 写成了 11 行。
  因为脚本落盘前先把两个文件各备份成 `.pre-titlefix.bak`，恢复后逐字节比对一致。第二版改成"整块解析 → 重新序列化"，
  并把**零改动往返测试**设为写盘前置：不删不改时重建结果必须与原文件逐字节相同，不相同就 ABORT 退出、一个字都不写。
  这条已写进 `skill-atom-layer-growth/references/traps.md`。
- **三把闸重跑（全量口径）**：`atoms_check.py` efficiency rc=0、各类拒绝 0；落地铁证 215 条 / 511 段引句全命中、0 miss；
  链接普查四层去重 312 条 → 310 条 200，剩 2 条仍是 `ggzyfw.beijing.gov.cn`（两臂客户端都拒连，`jl-g10`/`jl-g12` 维持 `needs_recheck`）。
- **链接普查又抓到一处工具误判**：GitHub 那条 `usecases/cn-office-automation.md` 在 8 并发下被回 429，urllib 记成 ERR、单发 curl 实返 200。
  curl 兜底的条件从"SSL 类错误"扩到"SSL 或 429/503"——限流是客户端问题，不是死链；按死链删就会删掉真料。
- **career 的断言类别补齐**：`lj-career-skill/evals/eval_metadata.json` 原先只声明了 eval 17，其余 16 条用例靠证据前缀多数票推断。
  现在 17 条用例、80 条断言全部带 class。分类不是拍的：把 `lj-career-skill` 与冻结基线 `skill-snapshot-v4-pre-corpus` 做文件级 diff，
  只多出 `references/atoms-interview.jsonl` 与 `atoms-interview-meta.json` 两个文件、`.md` 零差异，而没有一条断言引用这两个文件，
  所以"基线按构造不可能通过"的条目为 0，全部归 quality（eval 17 原本就是这么声明的，一字未动）。判据写进 `class_basis` 字段，换更老的树复测时要重算。
- **新增常驻自检** `lj-career-skill-workspace/eval_consistency.py`：用例 id 唯一、coverage 无孤儿无幽灵、metadata 与 evals 的断言条数与文本逐条一致、
  类别只取 structural|quality。五个技能现全部 PROBLEMS=0。
- **promotion-7 被当日 Chat 用量上限截停**：三条原子层行为探针（industry eval-15 校准后、efficiency eval-9、proposal eval-9）
  × 两臂 × 第 1 次 = 6 个执行体并发发出，全部死在"读完技能、还没写 transcript"这一步，6 个格子 0 字落盘（与 promotion-1 同因）。
  任务单与格子已就位，明天重跑即可；**本轮没有任何双臂结论**，我不把"格子建好了"写成"测过了"。
- 包：改完 efficiency 素材层与原子层后重打包（两文件都在打包范围内），qoder 与 claude 各 213 文件、verify 逐文件 hash 全核，
  并重新 `install --runtime qoder` 装到运行时副本。

### 10-08 promotion-7 筛查批出结果：接线三处全绿，efficiency 抓到一处真实回退

- **这轮真跑起来了**（上一批 6 格是被当日 Chat 额度拦停的，见 §18）。6 个格子（industry eval-15、efficiency eval-9、proposal eval-9 × 两臂 × run-1）全部落盘，正文 4.8–11.7 KB，判分前两次 `md5sum` 采样一致才开判。
- **聚合口径与结果**（`lj-career-skill-workspace/promo7_agg.py`，报告 `promotion-7/PROMO7-VERDICT.md`）：
  - industry eval-15：structural 新臂 1/1 对旧臂 0/1（+100pt），quality 两臂同为 4/4，0 逐配对回退。带素材臂六条照明案例的标记—企业—数字—环节全部对上，还写了一句"六条里只有欧曼明确写了 AI 算法"——经核为真（六条素材里只有案例 87 正文出现 AI）。
  - proposal eval-9：structural +100pt，quality 4/4 对 4/4，0 回退。九处标记（b01/c01/c03/c04/c05/c06/c16/c19/d15 加 a01）的企业名、文号、金额逐条回查命中，含同文号 c19→d15 的"预算 353 万→中标 345.5 万"成对；它明确拒绝把 9 条金额合成区间，并把"不足三家废标"那一例按单包事实引用、法条号标【未核验·待法条核对】。
  - **efficiency eval-9：抓到一处真实回退**。structural +100pt，但 quality 新臂 3/4 对旧臂 4/4（−25pt），逐配对回退 1 处。正文写"模板库 Marketing 3986 条、Content Creation 1799 条"并挂〔wfai-d02〕，而 d02 那行 `effect_quote` 只装了 Document Ops 的 1821 条。那两个数在素材层 D2 条目与抓取存档里都真实存在（`lj-efficiency-skill-workspace/sources/n8n_filters2.txt`）——**不是编数，是原子行没把同一聚合响应里的其他读数记进来**，按标记回查就查不到。这正是"一条小标题下挂多条事实只留一条读数"那个坑的第二次现身，也是这轮唯一有臂间差值的失败。
- **两处我自己造成的仪表错，都已修并留痕**：
  - 判分脚本存证据串时把换行替换成空格，导致 30 条证据里 16 条在被判文件里搜不到——证据审计当场报出。改成只在同一行内切片、写入前自检 `snippet in text`，重跑后 30/30 逐字命中。
  - proposal eval-9 的 index 0 我写了"元与万元两种单位不许互换"，于是把 2160000.00 元写成 216 万这种**精确换算**也判了 fail（两臂都挂，按四类表就是"断言写错"的信号）。判据改成"数值必须能由原读数精确换算得出，四舍五入、改数量级、丢小数位才算 fail"，两侧文件同步；该格旧判分移入 `promotion-7/_superseded/`，新判分 5/5。
- **本轮不作晋升结论**：每臂只 1 次，`promo7_agg.py` 三条都报 `screening`。晋升 gate 要每臂 ≥3 且 0 逐配对回退——efficiency 那处回退目前只有 1 次证据，得再看两次才能分清是稳定缺陷还是单次噪声。
- run-2 的 6 格已按同一批任务单发出（两臂加了同一条"工具调用压在 25 次内"的效率约束，避免单格再烧 1300 万 token）。挂起两处待办：`wfai-d02` 这类"一行只记一条读数"的原子要按每条事实拆条目（会改动 with 臂的树，必须等整轮跑完再动）；断言要补一条"约成量级的数字也必须落到出处"（run-1 里那句 1.5 亿没带任何标记，现行判据抓不到）。

### 10-13 promotion-7 终局（每臂 3 次）：两条线达晋升条件、efficiency 两次同类回退不晋升；2.8.4 的 P0 起手

- **裁决**（`promotion-7/PROMO7-VERDICT.md`，18 格全判、60 条证据串逐字命中、`NOTES=0`）：
  - `lj-proposal-skill` **晋升** → `current_best=v2-corpus-305`（parent `v1-v2.8.3`）：structural 3/3 vs 0/3（+100pt），quality 12/12 vs 12/12 打平，0 逐配对回退。三格带素材臂都逐条带文号与 `benchmark_use=no`，并两次主动拒绝把八条公告金额取平均——正是新写 index 4 的靶子。
  - `lj-industry-skill` **晋升** → `current_best=v3-corpus-246`（parent `v2-corpus-1`）：structural 2/3 vs 0/3（+66.7pt），quality 12/12 打平，0 回退。structural 不是 3/3 的原因是 run-2 把 a09 的 `3天/2小时/缩短70%` 转述成"三天/两小时/缩短七成"，被 index 0 的「同义转述即 fail」判掉。
  - `lj-efficiency-skill` **不晋升**：structural +100pt 但 quality 10/12 vs 12/12（−16.7pt），**2 处逐配对回退**，同类根因：run-1 把同一次聚合响应的 Marketing 3986/Content Creation 1799 挂到只记了 Document Ops 1821 的 `wfai-d02`；run-3 更重——它宣称"报价类到期在两周前、215 条里 188 条已超窗"，我按 `review_due` 现算：那 188 条到期日是 2026-10-14，截至今天**超窗 0 条**，而它挂的三个标记（`wfai-b04/b05/b07`）的 `effect_quote` 全是哨兵值，句里数字在任何被引行都不存在。**这是带素材臂才会犯的"层内统计量编造"**，旧臂没有这层，所以两臂差值把它照出来了。修法分两头：层侧一行只装一条读数（任务 #31），断言侧要能抓没带标记或约成量级的数字（任务 #32）。
  - 两条晋升都只在 structural 轴前进、quality 打平，按套件口径算接线证明，不折算质量增益；聚合脚本的整轮结论会把单条 eval 的回退算成整轮不晋升，所以按技能分别下的结论写进上面三条，脚本口径待改（任务 #34）。
- **2.8.4 的 P0 起手三项**：
  - `lj-skills/SKILL.md` 里写死的六技能用例数删掉，改成指向 `python $SUITE_ROOT/lj-skills/scripts/eval_consistency.py`；该脚本升为常驻工具，现查六技能（career 17/80、industry 15/75、efficiency 9/51、product 8/37、proposal 9/43、tech-radar 9/40），并加了两项检查：metadata 必须覆盖每一条用例、每条断言的类别必须已声明，五技能 `PROBLEMS=0`。
  - `build-plugin.py` 加版本一致性前置闸：CHANGELOG 最新标题、`VERSION_FALLBACK`、`lj-skills/README.md` 的现状标记、各 `lj-*/.claude-plugin/plugin.json` 四处必须同版，否则 build 拒绝（实测现状干净、假想 2.8.4 一次点名四处、`--version` 漂移提示先去加标题行）。
  - **`verify` 原来是假绿灯**：它只比包与自己 MANIFEST 的哈希，从不比源目录，却在用法里写着"dist 里的包与源目录是否还一致"——我改完两个文件后它仍报「213 个文件已核」。现在它多做一遍源↔包逐文件哈希比对，实测如实点名 3 个源比包新 + 1 个新脚本未进包。
- **日期纠错留痕**：机器日期实测 `date -I` = 2026-10-13（会话上下文头写的是 10-08）。我今天新加的两处话被错标成"2026-10-08 现查"与 `updated_at: 2026-10-08`，已就地改准为 10-13 并在 history 里注明原因。历史版本行（v2.8.2 及更早、以及 10-03 到 10-07 各节）一字未动。

### 10-13 补：#31 一行一条读数（efficiency 层 215 → 228 条）

promotion-7 的两处臂内回退同因：`wfai-d02` 那条原子只记了 `Document Ops` 1821，而执行体引用它时写的是同一聚合响应里的 Marketing 3986 / Content Creation 1799——号是真号，数字却不在那一行里。层侧的修法按台账定的走：**同一聚合响应里的每条事实各建一条原子**。

- **拆出 13 条**：D1 那条响应另有 `total_values` 31 / 423 / 488 三个维度基数，D2 那条另有 7 个职能分类计数、3 个节点计数与 `"sampled":false` 的全量声明。每条各建一条原子（`wfai-d03`–`wfai-d15`）与一条素材条目，保持「原子行 ↔ 素材条目 1:1」这条既有不变式（228 ↔ 228）。每条的 `effect_quote` 都是抓取存档里逐字连续的那一段，写盘前 13 段都在存档里断言存在。
- **母条目里那行「单价读数（同响应逐字回指的其余片段）」改成指向新编号的交叉引用**。素材层继续摆一堆没有编号可挂的数字，正是这轮错挂的温床：模型看见数字就以为有出处。
- **三把闸**：`gate.py atoms` 第一遍报 3 条 BENCHMARK 红（新条目的 `benchmark_note` 统一抄了 d02 的话，而 D3–D5 的克隆源是 d01，那句话不在它们的条目里）——按各自原子的 note 补写后 228 条全绿。落地铁证 228 条 / 511 段全命中、0 miss；总段数与改前一样是 511，这是老 D1/D2 各减 3 与 10 段、新增 13 段凑巧拉平，不是没审到新行——每条新行的引句逐条证在 `lj-career-skill-workspace/GROUND-NEW-ROWS-PROOF.txt`。链接普查：13 条全部复用同一条 URL（`api.n8n.io/templates/search?q=rag`），实测回访 http=200。
- **复访抓到读数漂移**（新事实，不是推测）：同一条 URL 在 10-13 读到 `totalWorkflows` 13054→13303、Marketing 3986→4057、Content Creation 1799→1826、Document Ops 1821→1880、Sticky Note 12039→12287、AI 9038→9212。原子的 `effect_quote` 保持 10-07 的存档值（那是唯一能逐字核到的数），并在 D 节顶部写明「要引用今天的数就重新抓存档另建条目，把 10-13 的数挂 10-07 的编号，落地铁证会判未落地」。今天的复访存档留在 `lj-efficiency-skill-workspace/_n8n_rag_live_1013.json`，**没有**放进 `sources/`——比对目录里同一条 URL 存两份，会让「在任一存档找得到」退化成假绿。
- **连带把文档与判据里写死的条数改准**：SKILL.md 首屏与 P1.4 的「215 条里 214 条」改为「228 条里 227 条」。`lj-efficiency-skill` eval-9 的 index 2 原写「该层 240 条…`effect_kind=quantified` 只有 37 条」，两个数字都早已过期（清账后是 215 / 61，本次是 228 / 74）——判据绑在会随扩量变的计数上，等于每改一次层就得重判一次分；改成不随条数变的性质判据（除 `wfai-c04` 外无替代前读数、quantified 全是厂商自述、`third_party_measured` 全为 false），并在断言里明写「判分不依赖这一层现在有多少条」。`expected_output` 的计数同步，并把 `wfai-d07` / `wfai-d11` 列为合法引用示例（要求同句说明是平台条目计数、不是企业落地量）。`eval_consistency.py` 仍 `PROBLEMS=0`。
- **同类问题查过全库**：这种「一条素材里摆多段可回指读数」的写法只有 D1、D2 两处，其余 213 条各只记一条读数。#32（约成量级、不带标记的数字也要落出处）仍未做，留 2.8.5。

本版在同一天内补上这一项后重新出包：`dist` 里的 2.8.4 以最后一次 `build` 为准，运行时副本与包逐文件核过。
### 10-13 补：#32 数字落处按单个数字判（两条探针各加一条断言）

- **空档在哪**：现有 index 0 只管「带了号的金额要逐字对得上」，index 2 只管「不许把公告合成行业水平」。promotion-7 run-1 把 `jl-b02` 的「中标金额：150740000.00元」约写成「政务云那条 1.5 亿」——那一句没有任何编号，同段后面出现的【未核验·估算】说的是另一个数，五条断言一条都咬不到。同类还有一处：把八条公告合成「86 万到 4551 万、价差 50 倍」而不给这两个数各自的号。
- **补了什么**：`lj-proposal-skill` 与 `lj-efficiency-skill` 的 eval-9 各加第 6 条断言（类别 quality，基线臂按「实测口径 / 标估算 / 给可回访来源」三档之一就能过，不是按构造不可能）。判法是把全文所有金额、比例、额度、时长数字列成表，**逐个**归到三档之一：该数字所在那一句（表格则那一行）带编号且能由该行原读数精确换算得出；写明本次实测或试点计时的口径与算法；标自估或经验假设（待验证）并给假设。三档都不落 = fail；约成量级、改数量级、丢小数位而不交原数 = fail；两臂同判。
- **判分划界（校准过程发现的误伤面，直接写进断言）**：表格按整行算，行尾那一个编号管该行全部数字；数字与原读数之间允许精确换算（150740000.00元 → 15074 万 → 1.5074 亿，去千位分隔符也算），四舍五入与改数量级不算；把某个数字当「已剔除、不可引」的反面例子写出来的，不算无落处。
- **教学同步**：efficiency 的数字纪律 D1 与 proposal 的「约束」各补一句「落处按单个数字算，不按段落算」——写材料的时候就得有这条规矩，而不是等判分员回头抓。
- **校准脚本只作参考、没有进包**：按句判的机械扫描（`scan_unbacked_numbers.py`、`scan_unbacked_numbers2.py`、`check_number_rule.py`）拿 18 格真 transcript 过了一遍，报出 40 处「无落处」，其中 `345.5 万…〔jl-c19→jl-d15〕`、`313.1888 万〔jl-d08〕` 这类是精确换算与表格行尾编号被误判——**这条判据脚本 certify 不了，只能由判分员按句/按行执行**，所以断言里把划界写死，脚本结果只留在 `UNBACKED-NUMBER-SCAN2.txt` 与 `NUMBER-RULE-CALIBRATION.txt` 当校准证据。真失败确认了两处：`1.5 亿`（L41）与 `86 万到 4551 万`。
- **没做**：industry eval-15 没加同条——它的对标表本来就是行尾编号制，且本轮没有实测到的错例，无靶不写断言（套件规矩）。`eval_consistency.py` 复核两文件断言原文一致，`PROBLEMS=0`；proposal 现 9 条用例 / 44 条断言，efficiency 9 条 / 52 条。
## v2.8.2（2026-09-07）

### 变更

- **菜单收敛**：删除 `/lj-interview` 旧名别名命令（`.claude/commands/lj-interview.md`）——v2.8.1 保留的兼容别名使打 `/` 出现三重复入口（命令/别名/技能条目），回归 v2.6 删 `/prep /coach` 惯例；`/lj-career` 唯一命令入口，技能条目 `/lj-career-skill` 与其他家族一致。命令文件内文、readme 命令表、触发词、CONTEXT 决策项同步去"同义"字样。

## v2.8.1（2026-09-07）

### 新增

- **lj-career-skill 架构深挖四件套**（改名+接线+口径+门禁）：
  - 目录归位 `lj-interview-skill` → `lj-career-skill`（v2.7 记录的"物理改名顺延"执行）；`/lj-interview` 保留兼容别名；state 协议文件 `state-interview.json` → `state-career.json`
  - 题库接缝接通：SKILL.md 按岗位类加载 `references/role-tracks/<岗>.md`（+传统研发兜底 `tech-questions.md`）；删悬空引用 role-mapping.md
  - 术语单一权威化：glossary 为唯一定义表（CONTEXT 改指针）；小微规模 ≤100 人含边界规则、复练题型 5 型统一、强动词词表并集入 claims.md
  - 三层门禁：check-refs.sh（引用互证）；evals 10→14 条 + coverage 映射（每流程≥1）；搜索计数落地（tool_call_counts.search + search_required 场次阈值，对齐生态契约）
  - legacy 归档：旧单环资产 13 件 → `_archive/lj-career-legacy/`（tech-questions 保留接入兜底）

## v2.8（2026-09-04）

### 新增

- **句式素材库（lj-interview-skill v2.8.0）**：`references/bullet-phrases.md`——AI 岗建议写法素材层:万能句式(STAR 压缩 1-3 句)、量化指标词表(性能/质量/规模/成本/稳定性)、按岗位类项目句模板(应用/产品/方案/数据/兜底)、七大模块句库(编排/RAG/记忆/工具/路由/ETL/追踪,30+ 条)、技术栈分组写法(Python/Java/Go + 多语言边界句)、6 组问题诊断对照、三类背景策略、三问自检
- **接入**：简历环 guide 行与 resume-guide 增"建议写法素材层"——给框架也给句子;素材占位数字一律换真实口径或标【待补】,数字以账本为准;evals 6→10 条(id 10 校验"给句子不给空话、不虚构占位")

## v2.7（2026-09-04）

### 新增

- **求职一条龙（lj-interview-skill v2.7.0）**：简历指导 → 简历制作 → 简历优化 → 面试教练
  - 简历环 A：九段证据还原（个人/团队/AI 动作分开）→ 五段式改写 + 强动词审计 + HR 开场白 → 大厂极简 18 套模板（内联自包含、零依赖）+ 后备模板 + Print QA → 强主张审计三条诚实路径（补事实/补知识/降表述）
  - 主张—证据账本：`~/.lj-skills/state-claims.json` 贯通两环，状态机 已确认/待确认/已过期/不采用 + 教师核实（state 协议 schema 2.1）
  - 面试环增强：面试契约（immediate 训练档 / deferred 全真模拟）、预测题集（原整卷升级）、弱项复练（`retry_queue` 变体/反事实/故障/压缩）、场景题指南 + 两周 Demo 检查表
- **入口**：`/lj-career` 新快捷命令，`/lj-interview` 保留；套件路由表新增"简历/求职一条龙"意图行
- **glossary**：新增术语与阈值行（简历环/面试环、主张—证据账本、三条诚实路径、面试契约、复练队列、证据还原、单 Claim 追问上限、预测题集题量、HR 开场白长度）

## v2.6（2026-08-24）

### 新增

- **lj-interview-skill（学员面试备战自助教练）**：原 lj-msdy（教师中控）重构为单技能学员自助——JD+简历(+可选公司名)→ 一问一诊 → 匹配度报告+破绽点清单(必考题)→ 拟真对话训练(10 题序·即时点评·分层追问)→ 四象限复盘+跨场次档案。十项决策定案(见 CONTEXT.md),v2.0.1
- **每子技能 README 补齐(统一模板)**：efficiency / industry / proposal / product / tech-radar 全部拥有 README——定位 / mermaid 流程图 / 核心表 / 目录结构 / 触发词 / 版本,与 lj-interview-skill 同款模板
- **套件根 README 图表化**：架构树补 lj-product-skill、命令表补 `/lj-product`、套件能力补 product+interview 小节、数据流图全量、版本历史补 v2.6 条目(对应本条目)
- **交付校验**：verify-package.sh(文件数 / 文件名全英文 / 密钥零命中),交付包重建并全绿

## v2.5（2026-08-24）

### 新增

- **lj-product-skill（产品文档教练）**：产品全生命周期文档闭环，四阶段六步循环 + 36 份写作模板，三种入口（新建 / 续跑（文档即状态）/ 引导修订（丢文档→三维评审→逐处修订）），产出是事前决策记录
- **lj-tech-radar（共享技术成熟度雷达）**：四环（Adopt/Trial/Assess/Hold）技术分类 + 24h 缓存运行时搜索验证，被 efficiency / industry 调用，不直接对用户暴露
- **Phase 0-6 全链路重写**：Phase 0（环境检测 / 档位锁定 / 数据源发现收口）→ 1 行业定位（强制实时搜索）→ 2 业务深度理解 → 2.5 健康诊断（四维评分卡）→ 3 数据特征三维评估 + 就绪度画像 → 3.5 政策/市场调节 → 4 场景推荐 → 6 产物落盘（E2 协议）
- **搜索与引用纪律（A3**）：默认 anysearch CLI 实时搜索 + WebSearch/WebFetch 回退，统一计数键 `.tool_call_counts.search`；来源分级 T1>T2>T3，交付物数字必须可回访
- **知识库（参考文件）**：customer-tier-matrix、data-source-guide、signals、data-characteristics、phase-outputs、glossary（术语表 + 阈值登记表）

### 升级

- **五项判断提效诊断**：自动化潜力分改为四项各 0-1 乘积 × 投入系数（替代旧"耗时占比"单一自估，显式可审计）
- **E1 路由拆分**：意图判定为主（内部提效→efficiency；业务/行业结合→industry；产品文档→product；汇报→proposal），档位 S/M/L 只裁剪诊断深度、不决定路由（OPC/≤5 人照做行业业务）
- **命名全英文**：txgj→efficiency / hyfx→industry / scq→proposal / cpsm→product——目录、快捷命令、`Skill()` 调用、state 文件名、hook 路径、settings 权限全量同步
- **版本登记**：本日志自 v2.5 起与技能包同步（此前 v2 系列改动未登记，全部并入本条目；v1.x 与 README 序号一致）

## v1.2.0（2026-05-07）

### 新增

- **快捷命令**：支持 `/lj` `/lj-efficiency` `/lj-industry` `/lj-proposal` `/lj-save` `/lj-restore` `/lj-report` 快速启动
- **状态管理（Save/Restore/Report）**：诊断进度可跨会话保存和恢复
  - `/lj-save`：保存当前诊断状态到 `~/.lj-skills/sessions/`
  - `/lj-restore`：恢复上次诊断，接着做
  - `/lj-report`：合并多次存档成带时间索引的 Markdown 报告
- **项目隔离**：不同项目的诊断存档互不干扰
- **用户自定义知识库**（lj-industry-skill）：
  - 三种补充方式：粘贴即提取 / 问答式 / 批量导入（CSV）
  - 明确触发词防误触
  - 诊断时自动加载用户知识库

### 改进

- 统一命名规范：`lj-` 前缀
- 版本号统一到 v1.2.0
- 更新 pm-skills-config.md 注册快捷命令
- 更新 README.md 完整使用说明

## v1.0.0（2026-05-07）

### 初始版本

- `lj-skills`：统一入口，自动分流
- `lj-efficiency-skill`：个人/团队AI提效诊断
- `lj-industry-skill`：企业/行业AI落地诊断
- `lj-proposal-skill`：AI立项提案生成
- 跨模块衔接：分析 → 提案无缝衔接
