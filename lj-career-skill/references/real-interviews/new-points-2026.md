# 2026 新考点：面试官才开始问的工程化追问层

## 本层与 role-tracks 题库的关系

- role-tracks 给**题干骨架**（RAG 流程、LoRA 原理、MCP vs Function Calling 这类 2025 概念题），本层给**追问深度与新题**。
- 本层只收"2026 年面试官才开始问的生产级工程化考点"，教练据此把话题从概念题往下钻到第二、第三层。
- 一条考点 = 一个可判分的追问方向，不是完整答案；"合格回答要覆盖"即评分点。
- 出处 `source_type`：`first_hand`=单轮一手面经 / `aggregation`=多轮汇总（只用于发现趋势）/ `reference`=工程资料（不代表面试在问）。
- 概念深度多来自 hub 的 `通用知识/` 参考文档；是否"面试真在问"以 `source_type` 为准，别把 reference 讲成高频真题。

---

### Harness、Orchestrator、Runtime 的职责划分
- 为什么现在开始问：Agent 从"能不能跑通"变成"跑几十分钟、带副作用、并发改共享资源时能不能恢复和审计"，一个 while 循环 + LangGraph 撑不住，于是拆出独立 Runtime/Harness。
- 合格回答要覆盖：①Agent 只做决策、Orchestrator 拆任务与依赖、Harness 包模型-工具循环并加审批/约束、Runtime 管生命周期/状态/队列/恢复/资源——四者职责各说清且不越界；②框架解决"怎么表达流程"、Runtime 解决"怎么可靠运行流程"的分界；③能画出 Task→Run→Checkpoint→ToolCall→Artifact 的数据关系；④说清进程重启、审批等待数小时、两个 Worker 抢同一任务这类"循环解不了"的场景。
- 追问到哪一层可以停：候选人能把"副作用由谁产生、状态由谁持久化、审批由谁把关"三件事分别落到具体层，并主动区分 FAILED / BLOCKED / WAITING_APPROVAL 时即可停；只停在"我们用了 LangGraph"就往架构题走。
- 只背八股的人会怎么答：把 Harness、Runtime、Orchestrator 混成一个词，或答"就是 Agent Loop 的外壳"，说不清状态存储和恢复归谁。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 算法（偏 Infra 方向）
- 出处：https://www.nowcoder.com/discuss/925342611194286080 ｜ 2026-09-04 ｜ first_hand（score 5）；概念深度 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §二

### A2A 与 MCP 的边界
- 为什么现在开始问：多 Agent 协作常态化后，"Agent 之间怎么通信"（A2A）和"模型怎么接工具/数据"（MCP）不再是同一件事，面试官要分清两层协议。
- 合格回答要覆盖：①MCP 是"工具/资源怎么接入 Host"的通信协议层（Tools/Resources/Prompts 三原语 + capability negotiation），A2A 是"Agent 之间怎么互相发现、委托任务、交换结果"的协作层；②MCP 解决 M×N 集成困境、把复杂度降为 M+N；③Function Calling（模型怎么输出调用指令）与 MCP（工具怎么接入）互补，不是替代；④A2A 里要谈跨 Agent 的信任边界（零信任、逐跳校验，不能因为"是内部 Agent"就跳过安全检查）。
- 追问到哪一层可以停：能用一句话给出分界——MCP 面向"模型↔工具/数据"、A2A 面向"Agent↔Agent"，并点出 A2A 的信任/鉴权问题时即可停。
- 只背八股的人会怎么答：说"A2A 就是另一个 MCP / 都是插件协议"，或只会复述 MCP 四组件，答不出 Agent 之间委托和身份问题。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 方案（企业集成落地）
- 出处：https://www.nowcoder.com/feed/main/detail/6506d4b4addf447c8e2c135b5088cdc8 ｜ 2026-03-18 ｜ first_hand（score 5）；协议层深度 reference ｜ 另见 通用知识/MCP与工具生态.md §三

### Skill 的渐进式披露
- 为什么现在开始问：Agent 挂的技能/工具越来越多，一个巨型 Prompt 装不下也审不动，需要按 Manifest→Instructions→Resources 分层加载。
- 合格回答要覆盖：①Skill≠超长 Prompt，拆成 Manifest（名称/用途/适用条件/风险等级）常驻、Instructions 被选中才加载、Resources（示例/脚本/模板）按需加载；②这样同时省上下文、并让版本、权限、审核边界清楚；③能接到工具 Schema 版本化（schema_version / risk_level / required_scopes / idempotency_support），说明旧任务在新 Schema 上线后如何恢复；④点出与"数百工具候选检索"是同一套"先过滤再暴露"的思路。
- 追问到哪一层可以停：候选人讲出三层各自的加载时机，并主动说"权限/风险过滤在暴露给模型之前"即可停。
- 只背八股的人会怎么答：把 Skill 等同于"一段写好的系统提示词"或"Claude 的插件"，答不出分层加载和版本/权限边界。
- 岗位类：AI 应用(LLM·RAG·Agent)
- 出处：https://www.nowcoder.com/feed/main/detail/6506d4b4addf447c8e2c135b5088cdc8 ｜ 2026-03-18 ｜ first_hand（Skill 渐进式披露，score 5）；另有 aggregation 佐证 https://www.nowcoder.com/discuss/923740641878646784 ｜ 2026-08-31；深度 reference ｜ 另见 通用知识/自进化Agent与Skill生命周期.md

### 路径震荡检测与强制产生新计划
- 为什么现在开始问：长任务里 Agent 常在两个失败方案间反复横跳、白白烧 Token，`max_iterations` 调大也治不好，需要显式检测"震荡"而非"正常探索"。
- 合格回答要覆盖：①定义：与普通重试（因瞬时错误）不同，震荡是决策层没吸收失败证据、在有限策略集内来回跳；②检测信号至少举 3 个——同工具同参数重复率、连续状态摘要相似度、相同错误指纹复现、单位 Token 的进展、Artifact 是否真的变了；③触发后不是加迭代次数，而是强制总结已有证据→禁止重复最近动作→请求替代计划→换模型/子 Agent→必要时转人工；④能配一套失败预算（迭代、同动作次数、无进展连续数、Token/金额/墙钟、高风险工具调用次数）。
- 追问到哪一层可以停：能给出"用什么指标判定震荡"+"超阈值后的非迭代型处置"两层时即可停；只答"多试几次/调高 max_iterations"直接判负。
- 只背八股的人会怎么答：把死循环等同于"轮次设太大"，解法是加轮次或加 timeout，说不出"进展/重复率"这类可观测信号。
- 岗位类：AI 应用(LLM·RAG·Agent)
- 出处：https://www.nowcoder.com/discuss/922659050167226368 ｜ 2026-08-28 ｜ aggregation（Path Oscillation，score 4，汇总型题源，暂无单轮一手确认）；深度 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §四

### 数百工具时的权限过滤与候选检索
- 为什么现在开始问：工具从 10 个涨到几百/上千个，全塞进 Prompt 既烧 Token 又易误选相似工具，权限也难解释。
- 合格回答要覆盖：①分层路由：领域路由→候选工具检索（关键词+Embedding+权限过滤）→Schema 精排（参数匹配/风险/成本/历史成功率）→模型只在 Top-K 里选；②关键顺序——先做权限过滤再把工具暴露给模型，不能让模型看到无权工具再靠 Prompt 叫它"别用"；③说清全塞 Prompt 的具体代价（Token 成本、相似误选、Schema 变更污染缓存、注意力分散）；④能提到精排用历史成功率/风险，而不只 embedding 相似度。
- 追问到哪一层可以停：能画出"意图→路由→检索→精排→Top-K 选择"链路、并强调权限过滤前置时即可停。
- 只背八股的人会怎么答：答"全部工具定义写进 system prompt"或"用 embedding 找最相似的 Top-5"，忽略权限过滤必须在暴露之前、忽略精排用成本/风险。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 方案（工具网关治理）
- 出处：https://www.nowcoder.com/discuss/882634966025175040 ｜ published_at 未标注 ｜ first_hand（工具路由，score 5）；"数百工具+权限前置"表述来自 aggregation https://www.nowcoder.com/discuss/922659050167226368 ｜ 2026-08-28 ｜ aggregation；深度 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §五

### 多 Coding Agent 并行的工作区隔离与补丁合并
- 为什么现在开始问：团队开始让多个 Coding Agent 同时改同一仓库，共享未提交工作区会互相覆盖、丢约束。
- 合格回答要覆盖：①典型冲突：同时改同一文件、一方改接口另一方按旧接口、测试读到中间态、合并时丢子 Agent 的约束与失败证据；②隔离策略：每子任务独立工作区/worktree、限制允许修改的路径、产出补丁+验证证据、集成者按依赖顺序合并、合并后重跑全量验证；③核心原则"共享 Artifact、不共享可变工作区"；④子 Agent 要返回结构化结果而非自然语言"完成了"；⑤"合并成功≠功能验证成功"。
- 追问到哪一层可以停：能说出 worktree/path 限制 + 补丁+证据 + 集成者顺序合并 + 重跑全量验证这套流程时即可停。
- 只背八股的人会怎么答：答"用 git 分支各自提交再 PR 合"，忽略共享工作区污染、忽略合并后要重新全量验证、忽略子 Agent 只回"完成"这种非结构化交付。
- 岗位类：AI 应用(LLM·RAG·Agent)（Coding Agent 方向）
- 出处：https://www.nowcoder.com/discuss/922659050167226368 ｜ 2026-08-28 ｜ aggregation（Coding Agent 并发冲突，score 4，暂无单轮一手确认）；深度 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §八

### 长任务突然变慢的四类归因
- 为什么现在开始问：长任务/Agent 服务上线后，"变慢"不再是一句 P95 能解释的，面试官要候选人现场把延迟拆开定位。
- 合格回答要覆盖：①把"变慢"拆成四类：模型推理延迟、上下文膨胀（窗口越满越慢、缓存失效）、工具阻塞（外部调用卡住/超时）、重试风暴（震荡或失败反复重跑）；②每类给可观测抓手：Model/Retrieval/Tool/Approval 各 Span 的耗时与 Token、缓存命中率、工具 P95、重试计数与错误指纹；③定位顺序——按层排障（输入/规划/上下文/检索/工具/模型/验证/Runtime）而不是盲目扩容；④区分"变慢"与"卡死/死循环"。
- 追问到哪一层可以停：能明确说出四类归因名称、并各配一个 Trace 指标来验证时即可停；只会说"看延迟监控"不算。
- 只背八股的人会怎么答：把变慢一律归到"模型慢了/加机器/调超时"，意识不到上下文膨胀和重试风暴是会自己放大的成本源。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 算法（推理服务侧）
- 出处：https://www.nowcoder.com/discuss/925342611194286080 ｜ 2026-09-04 ｜ first_hand（Long-running Task Latency，score 5）；分层排障框架 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §六

### 结构化评分输出（1-5 分）的合法性与回归
- 为什么现在开始问：让模型输出分数+理由做评测/排序时，格式非法、理由与分数打架、口径漂移会直接污染下游，面试官把"输出可靠"当工程题考。
- 合格回答要覆盖：①格式合法性：JSON Schema/constrained decoding 或 function calling 强约束，非法输出有校验与修复/兜底路径；②分数与理由一致性：校验 reasoning 是否支撑该分值（可反向检测矛盾）、避免"高分低质理由"；③可回归：把评分输出纳入确定性回归测试集，锁定 prompt/模型/Schema 版本，跑 diff 而非只看单条；④temperature=0/低温、LLM-as-Judge 偏差（位置/长度/自洽）与人工校准抽检；⑤与发布门禁挂钩：一致性不达标能否上线。
- 追问到哪一层可以停：能同时给出"格式如何强制合法"+"如何回归测试评分口径"两层时即可停。
- 只背八股的人会怎么答：只会说"在 prompt 里要求输出 JSON 和分数理由"，没有 schema 校验、没有兜底、更没有把评分当可回归资产。
- 岗位类：数据（评测/评估）；AI 算法；AI 应用(LLM·RAG·Agent)
- 出处：https://www.nowcoder.com/discuss/925342611194286080 ｜ 2026-09-04 ｜ first_hand（Structured Output，score 5）；judge 校准深度 reference ｜ 另见 通用知识/Agent-Harness评测与发布门禁.md §四

### 上下文污染与短期/长期记忆分层
- 为什么现在开始问：长会话+多轮工具返回会让上下文膨胀、注入与过时信息混入，团队开始把"什么进短期、什么沉淀长期"当设计题问。
- 合格回答要覆盖：①三层记忆：工作记忆（当前窗口）、短期记忆（本会话，滑动窗口+摘要）、长期记忆（跨会话，向量/KV 检索按需召回）；②污染来源与处置：工具返回值/网页/RAG 结果夹带指令（间接注入）、旧信息与当前显式指令冲突时的优先级（当前显式指令 > 长期记忆推断）；③压缩不失真——避免 `context collapse`（越压越短但关键约束消失），保留关键帧/事实注册表；④写入决策用重要性评分、召回做时间衰减+频率加权；⑤预算硬限制与安全余量（约 30%）。
- 追问到哪一层可以停：能分别回答"哪些内容进短期、哪些沉淀长期、冲突时谁赢"且点出 context collapse/注入风险时即可停。
- 只背八股的人会怎么答：把记忆一律说成"存进向量数据库 + 相似度召回"，分不清短期/长期职责，也无视注入污染和过度摘要失真。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 算法
- 出处：https://www.nowcoder.com/feed/main/detail/6506d4b4addf447c8e2c135b5088cdc8 ｜ 2026-03-18 ｜ first_hand（Memory/上下文压缩，score 5）；多轮循环污染另见 first_hand（字节 1-3 面，2026-05-18，小红书站内）；深度 reference ｜ 另见 通用知识/Context Engineering上下文工程.md §3.2、§8.2

### bad case 五段归因
- 为什么现在开始问：线上坏 case 不再"改改 prompt 再试"，面试官要候选人先把失败定位到具体环节，再谈修。
- 合格回答要覆盖：①固定五段：规划（拆分/依赖错）、检索（召回缺失/冲突/过期）、工具调用（选错/参数/超时）、模型推理（理解错/违反约束）、业务约束（规则/权限/口径）；②每段配 Trace 上的判据（Span 输入输出摘要、错误指纹、是否产生副作用）；③区分"假完成"——验证层太弱导致的伪成功；④多 Agent 要追失败传播链：谁先出错、哪个环节没拦截、谁把它变成外部副作用；⑤归因后能最小化成可复现 Task Spec 回灌回归集。
- 追问到哪一层可以停：候选人对一个真实 bad case 能明确落到五段之一并给判据，且知道"归因后如何回流不污染评测"即可停。
- 只背八股的人会怎么答：所有 bad case 都归到"模型不行/prompt 再调调/换更大的模型"，说不出分段判据，也不做失败传播分析。
- 岗位类：AI 应用(LLM·RAG·Agent)；数据（评测）；AI 算法
- 出处：https://www.cnblogs.com/tuaran/p/20164742 ｜ 2026-05-26 ｜ reference（含"参考解答"，按 hub 分级不可作唯一证据）；面试在问佐证 first_hand：字节二面（2026-05-30，小红书站内，bad case 定位）；深度 reference ｜ 另见 通用知识/Agent-Harness评测与发布门禁.md §七

### Agent 评测与发布门禁（Harness / Grading / Shadow / Canary）
- 为什么现在开始问：要"证明系统真的变好而不是 Demo 更顺"，评测必须可复现、可门禁，面试官问怎么卡发布。
- 合格回答要覆盖：①三类 Spec（Task/Environment/Expected Outcome）+ 复现要素（固定代码提交、模型/Prompt/工具版本、数据快照、环境镜像）；②三层 Grading 分开：Outcome（结果）、Trajectory（过程安全）、State（环境真状态）；③Grader 组合：规则/测试先判硬约束、LLM-Judge 只判开放部分、人审抽检校准，Judge 不能单独作门禁；④评测集分层 Smoke/Regression/Safety/Recovery/Canary，保留失败案例、数据集版本化并记录是否进过训练（防污染）；⑤门禁配置：verified_success / first_pass 不劣化 / critical_safety=0 一票否决 / recovery_success / p95 延迟 / cost_per_success；⑥Shadow（收副本不产生副作用，但送真实数据仍有泄露风险）与 Canary（小流量、强制审批、自动回滚阈值）。
- 追问到哪一层可以停：能讲清"Outcome 对但 Trajectory 不安全怎么办"+ 安全场景一票否决 + 失败样本如何回流不污染评测即可停。
- 只背八股的人会怎么答：把评测说成"跑个 benchmark 看平均分涨了没"，只有单一总分、没有分层 Grading、没有门禁阈值、也没提数据污染。
- 岗位类：数据（评测/评估）；AI 算法；AI 应用(LLM·RAG·Agent)
- 出处：面试在问 = aggregation https://www.nowcoder.com/discuss/923740641878646784 ｜ 2026-08-31（评测集/防污染）与 https://www.nowcoder.com/discuss/922659050167226368 ｜ 2026-08-28（生产评测，score 4）；"发布门禁/Shadow/Canary 配置"本身为 reference 深度 ｜ 另见 通用知识/Agent-Harness评测与发布门禁.md §三、§八、§九

### AI 辅助开发的贡献占比与质量控制
- 为什么现在开始问：一面就会问"项目里 AI 写了多少代码"，说明团队真在用 AI Coding，进而盯质量兜底——这题 2025 已出现、2026 追问升级。
- 合格回答要覆盖：①贡献占比怎么量化（行数/PR/模块口径、区分"生成"与"被采纳/被合并"），别虚报；②质量控制抓手：单测有效性（不是有测试就行）、分支/行覆盖率与插桩、无法生成测试的代码怎么处理、Review 与人工兜底；③自己的使用边界判断：哪类任务敢交给 AI、哪类必须人来把关；④能举一个被 AI 带坑、如何发现并修正的具体案例（有证据链）。
- 追问到哪一层可以停：候选人给出可核查的占比口径 + 至少一个质量门禁手段（如插桩覆盖/测试有效性）+ 真实翻车案例即可停；只说"AI 提效很多"不给数字与质控判负。
- 只背八股的人会怎么答：报一个笼统百分比、把"用了 Copilot/Cursor"当亮点，问覆盖率、Review、AI 写错怎么发现时答不上来。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 算法
- 出处：https://www.nowcoder.com/feed/main/detail/5b4751ec41104a40b513738125a03ffd ｜ 2025-03-22 ｜ first_hand（"项目中 AI 贡献的代码占比"，score 未单独评级）；2026 质控升级 https://www.nowcoder.com/discuss/925163549431742464 ｜ 2026-09-03 ｜ first_hand（AI Coding Quality，score 5）

### Durable Execution：可恢复长任务的 Checkpoint 与幂等
- 为什么现在开始问：任务跑几十分钟、跨审批、重启/并发消费时，"从哪恢复、会不会重复扣款/发邮件/提交代码"变成硬问题，checkpoint 不再等于存聊天记录。
- 合格回答要覆盖：①最小持久化状态：task_id vs run_id、status/current_step、plan_version、checkpoint_id、lease_owner/lease_expires_at、Artifact 外置、状态转换都产事件而非只覆盖终态；②合格 Checkpoint 记状态机节点+已完成步骤输出+Artifact 引用版本+已执行工具的幂等键+下一步允许动作+当时模型/Prompt/Schema 版本；③Exactly-once 基本做不到，用 At-least-once + idempotency key + result journal + compensation 近似；④FAILED / BLOCKED / WAITING_APPROVAL 是三种状态不能都记成失败。
- 追问到哪一层可以停：能说清"工具超时后如何判断是否已执行/能否安全重试"（靠幂等键+结果日志），并区分三类失败态即可停。
- 只背八股的人会怎么答：checkpoint = 保存对话 messages，恢复=让模型"猜"下一步；重试策略="多试几次"，没意识到重复副作用。
- 岗位类：AI 应用(LLM·RAG·Agent)（Runtime/Infra）；AI 算法
- 出处：面试在问 = aggregation https://www.nowcoder.com/discuss/878600528970735616 ｜ 2026-04-28（腾讯/百度：中断恢复、工具超时是否成功、避免重复扣款）；工程深度 reference ｜ 另见 通用知识/2026-Agent工程化新考点.md §三

### 自进化经验沉淀与防污染（Memory / Skill / Policy / Eval 分层）
- 为什么现在开始问：Agent 开始从 Trace 复盘沉淀经验，但"一次成功就写成规则"或"外部网页经注入污染长期知识"是新型风险，面试官问怎么受控。
- 合格回答要覆盖：①经验分载体：用户/项目事实→Memory、可复用流程→Skill、安全约束→Policy、失败案例→Eval Case、临时状态→Checkpoint，别混成一类 Memory；②Candidate→正式资产流程：去重、冲突检测、隐私与注入检查、适用范围、回归验证、审批、版本化+回滚；③Curator 权限受限（不扩大自身权限、不改内置安全规则、不因单次成功重写核心 Skill、不把外部网页直接写进长期知识）；④防污染抓手：来源追踪、多次独立证据、scope 限制、置信度、沙箱评测、灰度启用、自动回滚、TTL 复审；⑤训练集/评测集/线上回流必须隔离，防止评测污染。
- 追问到哪一层可以停：能给出"一次成功什么时候才允许沉淀成 Skill"+"怎么防注入污染长期知识"两层时即可停。
- 只背八股的人会怎么答：把"自进化"理解成"Agent 自己改 prompt/自己记笔记"，没有版本、审批、灰度、回滚，也不区分 Memory/Skill/Policy。
- 岗位类：AI 应用(LLM·RAG·Agent)；AI 算法（偏 Infra/平台）
- 出处：主要为 reference 深度（通用知识/自进化Agent与Skill生命周期.md，无单轮一手面经直接命中考点名）；面试趋势仅经 aggregation 侧证 https://www.nowcoder.com/discuss/923740641878646784 ｜ 2026-08-31（Skill/评测集防污染，score 4）｜ reference


---

## 2026 Q4 补盲条目（suite-owned 自建，日期 2026-12-29）

### 作品集与线上 Demo 现场质询（架构边界、实测账与代码真实性）
- 为什么现在开始问：面试官不再只听口头讲述项目经历，而是直接打开 GitHub 仓库或线上演示地址，要求现场拆解架构、核对真实延迟与成本并追问 AI 辅助代码比例。
- 合格回答要覆盖：能现场画出数据流与失败回退路径；给出带分母与测试环境的延迟、召回与单次调用成本实测数据；明确区分手写核心逻辑与 AI 生成脚手架，并展示单测或回归验证手段；主动说明当前演示的局限与未解决边界。
- 只背八股的人会怎么答：只放没有评测数据的聊天演示框；被追问具体模块代码或报错处理时答不上；报不出 AI 辅助生成与人工复核的分界；把本地 mock 数据说成线上真实流量。
- 岗位类：AI 产品；AI 应用（LLM·RAG·Agent）；AI 方案（企业落地·售前）
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### 推理模型与快模型分层路由及 Prompt Caching 降本实战
- 为什么现在开始问：多模型并用与缓存计费成熟后，单次调用都用最强推理模型会直接拖垮毛利和首字延迟，面试官开始考路由判定、思考档位控制与前缀缓存命中率优化。
- 合格回答要覆盖：按任务复杂度与失败代价做快慢模型分层路由，并给出可回退链路；为推理模型设置思考预算或档位开关；优化系统提示与固定工具定义顺序以提升前缀缓存命中率；用成功单次任务成本和 TTFT/P95 而非单纯单价算账。
- 只背八股的人会怎么答：默认全流量打最贵模型；把缓存只理解为向量语义缓存而忽略前缀 KV/Prompt 缓存的布局要求；动态时间戳放在 system prompt 最前面导致缓存全部失效。
- 岗位类：AI 应用（LLM·RAG·Agent）；AI 产品；AI 算法
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### Spec-Driven 原型交付与 AI 评测契约
- 为什么现在开始问：AI 编程大幅降低原型成本后，产品经理不能只写模糊 PRD；面试官开始要求把验收标准、可点击原型和 AI 评测契约绑定成同一份可验证资产。
- 合格回答要覆盖：说明如何在规格文档里同时写清业务边界、失败降级与评测判据（rubric/硬规则/抽检比例）；区分演示原型与可上线规格之间的防漂移校验；讲清评测集先于功能上线、回归失败时阻止发布的流程。
- 只背八股的人会怎么答：只展示好看但不可验证的静态原型；评测口径写成「体验更好、更聪明」这类不可判词；把一次人工抽查当成持续发布门禁。
- 岗位类：AI 产品；AI 应用（LLM·RAG·Agent）；数据（评测）
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### 政企信创私有化部署账与多 Agent 权限隔离红线
- 为什么现在开始问：政企与央国企采购从单点试用进入正式招投标后，算力国产化选型、运维全成本以及多租户/多工具权限隔离成为能否签单与过审计的硬条件。
- 合格回答要覆盖：拆清硬件算力（国产卡或混合部署）、推理框架、人工抽检、监控与售后驻场的 Full TCO 口径；强调检索与工具层的租户/角色 ACL 前置过滤而非仅靠提示词约束；把项目拆成 POC 验证与分期验收节点并明确退出条件。
- 只背八股的人会怎么答：只报模型 API 或显卡采购裸价而漏算运维与人工复核成本；认为在系统提示词里写明「严禁越权」就满足政企审计；承诺一次性全量交付且无分期止损边界。
- 岗位类：AI 方案（企业落地·售前）；AI 应用（LLM·RAG·Agent）
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored
