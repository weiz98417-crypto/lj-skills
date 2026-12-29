# 真实追问链（素材层）

> **本层怎么用**
> 1. 题干骨架仍取 `role-tracks/*` 自己的题库；**第二层、第三层的措辞照本文件问**，不要退化成"请举例说明 X"。
> 2. 一次只压一层：问完第一层等用户答完，再用第二层顶回去；用户三层都不崩就换考点。
> 3. `面试官在听什么` 是判分锚点；`常见失分答法` 用来即时打断（"这条我们换个问法——你当时怎么发现是这一层的问题？"）。
> 4. 岗位类只标适用项：ai-application / ai-algorithm / ai-product / ai-solution / data。本层 ai-product、ai-solution 素材最薄，这两类优先复用通用问法、不硬编技术细节。
> 5. 出处只到"上游公开面经条目"级别：追问措辞按原句式压缩改写，任一来源的连续原文引用不超过一句；`score=n/a` 表示 `data/interviews.json` 未收录该条。
> 6. 本层不给标准答案；判分口径回 `scoring.md`，项目证据拆解回 `evidence-chain.md`。

**素材新鲜度口径**

- 快照：`agent-interview-hub`（MIT）pinned commit `24f8d63f10872be8fe0d95b1bc46ed38a6226c88`；`data/interviews.json` 生成于 **2026-09-11**，62 条条目、49 条带可查 URL。
- 日期取上游 `published_at`。2025 年条目照实标 2025（字节 2025-03-22 一面、牛客"Agent 面试拷打"热帖 2025-03-24、蚂蚁国际秋招 2025-09-24），不包装成 2026。
- `source_type`：interviews.json 显式标注的直接沿用；未标注的按该仓库《最新AI-Agent面经索引》口径回填——一手复盘=`first_hand`，"总结/汇总/答题解析"型=`aggregation`，题库与 GitHub 资料=`reference`。带 `aggregation`/`reference` 出处的链只当题型线索，不当事实。
- 小红书系条目在该仓库刻意不留 URL（直链易失效），因此**不单独支撑任何一条链**；其考点只在同时有牛客/博客园/知乎等带 URL 的旁证时才写入。
- 部分 2025 年牛客 feed 实录只给"链接清单"未逐条标 ID，出处会显式写明这一点。

---

### 考点：RAG 召回定位（哪一层在掉分）
- 岗位类：ai-application / data
- 第一层：「RAG 召回差的时候，你怎么定位是 query rewrite、混合检索、RRF 还是 rerank 哪个环节的问题？」
- 第二层：「召回失败和生成失败你怎么区分？各自看哪个指标，用什么数据看出来？」
- 第三层：「线上答错一条，你能不能从答案倒查到当时喂进去的是哪几个 chunk、哪一版索引？」（追问链原形还有一问：知识更新时要不要重建全部索引——留给链 2 的第三层）
- 面试官在听什么：分层指标成对出现（Recall@K/MRR/NDCG 对 Faithfulness/Answer Relevancy），不是一句"准确率提升了"；手里有检索评测集和失败样本；能报出 chunk 策略与索引版本；明确"没召到"和"召到了模型没用"是两类 bug；rerank 有截断代价。
- 常见失分答法：把 rerank 当万能药、顺序上来回只讲"多加几路召回"；说不出评测集怎么标注、有没有混进训练数据；只报 RAGAS 指标名却给不出失败样本；被问"错的那条命中了哪个 chunk"时开始讲架构。
- 出处：https://www.nowcoder.com/discuss/921444774287003648（字节 Agent 开发一面 8.12，RAG 项目深挖）｜ 2026-08-24 ｜ source_type=first_hand ｜ score=5 ；旁证 https://juejin.cn/post/7652557621874409522（RAG 大厂题汇总：混合检索/Rerank/幻觉）｜ 2026-06-18 ｜ source_type=aggregation ｜ score=5

### 考点：扫描 PDF 与跨页表格进 RAG
- 岗位类：ai-application / data
- 第一层：「扫描件 PDF、跨页表格这类内容怎么进 RAG？chunk 和元数据怎么设计的？」
- 第二层：「一张跨了三页的表切完之后还剩什么——命中的是表头还是数据行？这种 case 你是怎么发现的？」
- 第三层：「OCR 把数字认错的时候你是拦截还是照答？知识库每天在更新，不停服热更新时怎么保证检索结果前后一致？」
- 面试官在听什么：解析层被当成独立一层并有自己的失败指标；表格有结构化处理（行列元数据、表头随行携带、转 markdown 或图）；数字类字段有独立校验或降级路径；更新走双索引/版本切换而不是删库重建。
- 常见失分答法：只说"用了某某解析器"；把表格当纯文本按固定 token 切；没有"解析失败"这一层统计；热更新答成"重建索引"，被问一致性时沉默。
- 出处：https://www.nowcoder.com/discuss/876932752833077248（京东 Agent 开发暑期一面：电商 RAG 知识库、Redis 向量检索/HNSW）｜ 2026-04-23 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/878600528970735616（腾讯/百度面经总结：RAG 热更新与向量检索）｜ 2026-04-28 ｜ source_type=aggregation ｜ score=5

### 考点：上下文工程与长会话压缩
- 岗位类：ai-application
- 第一层：「长会话和上下文污染你怎么解决？哪些内容留在短期上下文，哪些沉淀到长期记忆？」
- 第二层：「压缩之后的信息损失你怎么评估？丢的是哪一类内容，哪一类任务成功率因此掉了？」
- 第三层：「一个被 max tokens 打断的任务要续跑，你靠重放消息恢复，还是读 checkpoint 重建上下文？两种各自会错在哪？」
- 面试官在听什么：Turn / Session Working State / 长期 Memory 分得开；压缩按 token 预算触发而不是每轮无脑摘要；保留证据与 Artifact 引用而非全文；压缩后用任务级回归验证失真；能说出恢复时上下文怎么重建。
- 常见失分答法：把 context engineering 答成"截断 + 摘要"；"我们窗口 200k 够用"；所有历史拼回 prompt；说得出压缩率但说不出压缩后的成功率变化。
- 出处：https://www.nowcoder.com/discuss/925342611194286080（字节 9.3 Agent 开发一面：上下文压缩信息损失、Harness）｜ 2026-09-04 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/feed/main/detail/28edcddf0c204c08b6562a3e6e6b73ae（腾讯 AI Agent 应用一面凉经：SubAgent 分层上下文与摘要质量验证）｜ 2026-04-04 ｜ source_type=first_hand ｜ score=5

### 考点：记忆写入、工具结果缓存与敏感信息
- 岗位类：ai-application / ai-solution
- 第一层：「Tool 的返回结果你缓存吗？缓存键、TTL、权限隔离怎么设计？」
- 第二层：「长期用户偏好你放在 Prompt、Memory、关系数据库还是向量库？敏感字段怎么脱敏、怎么删？」
- 第三层：「谁有权决定一条记忆写入、更新、删除？一条错信息进去之后怎么防止它永久污染？用户说"删掉关于我的一切"，你能删干净吗？」
- 面试官在听什么：缓存键里含用户/租户/权限与数据版本，不是裸 query；短期用 KV、画像类结构化用关系库的分工；记忆带来源、置信度、TTL、版本；删除链路覆盖向量库与日志副本；trace 不落敏感原文。
- 常见失分答法：所有长期信息一律 embedding 进向量库；缓存键用 query 文本忽略越权复用；把记忆当只增不改的流水账；"删除"只答删一行记录，被追问向量与日志时改口。
- 出处：https://www.nowcoder.com/discuss/925163549431742464（快手 AI 应用/Agent 开发一面：工具结果缓存、长期偏好存储、敏感信息保护）｜ 2026-09-03 ｜ source_type=first_hand ｜ score=5

### 考点：长任务恢复与 Checkpoint
- 岗位类：ai-application / ai-solution
- 第一层：「Agent 跑到一半进程退出了，会发生什么？」
- 第二层：「你的 Checkpoint 里存哪些字段？为什么不能只把聊天记录存下来？」
- 第三层：「两个 worker 同时恢复同一个任务怎么办？已经执行过的工具会不会再执行一次？人工审批等了一天之后模型和工具 schema 都换了版本，你还允许它续跑吗？」
- 面试官在听什么：Task/Run/Event/Checkpoint/Artifact 的数据关系画得出来；lease 与幂等键；FAILED、BLOCKED、WAITING_APPROVAL 是三种状态不能都记失败；checkpoint 含状态机节点、已完成步骤输出、artifact 引用与版本、已执行调用的幂等键。
- 常见失分答法：只报"用了 LangGraph 的 checkpointer"；把 checkpoint 等同于 messages 数组；把等待审批说成失败；恢复策略是"从头再跑一遍"。
- 出处：https://www.nowcoder.com/discuss/923740641878646784（阿里 Agent 开发面经汇总：Agent Trace、断点续跑、State/Memory/Checkpoint 边界）｜ 2026-08-31 ｜ source_type=aggregation ｜ score=4 ；旁证 https://www.nowcoder.com/feed/main/detail/566fa6594dcc446a82bd203f139c45c2（淘天 Agent 开发日常实习一面：状态机与 Workflow 边界）｜ 2026-04-15 ｜ source_type=first_hand ｜ score=5

### 考点：Tool / Skill / MCP 的边界与渐进式披露
- 岗位类：ai-application / ai-solution
- 第一层：「Skill、Tool、MCP、Function Calling 各自负责什么？为什么不能混着叫？」
- 第二层：「Skill 开发和一整套 Agent 工程的边界在哪——只写 prompt 为什么不算把 Agent 做完了？」
- 第三层：「你的 Skill 怎么渐进披露：manifest 里放哪些字段、什么时候才加载 instructions 和 resources？再举一个你判断不该上 MCP 的场景，替代方案是什么？」
- 面试官在听什么：Function Calling 是模型输出约定、Tool 是可执行能力、MCP 是接入协议、Skill 是可复用工作方法包这四层各自的位置；manifest 带用途/适用条件/风险等级；权限与审核边界；能说出 grep/关键词检索与 RAG 的适用差。
- 常见失分答法：把 MCP 说成"更高级的 function calling"；Skill 答成一段超长 prompt；只会列框架名；概念混用被当场卡住——面经里有面试官用"一个能做事、一个是带来源的知识库"这种一句话区分来筛人，答不出层次就归零。
- 出处：https://www.nowcoder.com/discuss/888874988554448896（蚂蚁智能体与大模型应用一面：Skills 实现、grep 与 RAG 的区别、混合召回）｜ 2026-05-20 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/926274020192841728（快手 AI 全栈二面：Skill、Tool Use、端到端交付）｜ 2026-09-07 ｜ source_type=first_hand ｜ score=4 ；旁证 阿里 AI Agent 一面/二面实录（https://www.nowcoder.com/feed/main/detail/10ba23cc70984996a6e307a8f85f7ccb ｜ https://www.nowcoder.com/feed/main/detail/c6588e2d5ce24c3195ed40413fd19753）｜ 2025-03-22 ｜ source_type=first_hand ｜ score=n/a（该实录仅给链接清单，未逐条标 ID）

### 考点：工具规模到几百个之后的路由与权限
- 岗位类：ai-application / ai-solution
- 第一层：「工具从十个涨到几百个，prompt 塞不下了，你怎么办？」
- 第二层：「候选工具检索的时候，权限过滤和把工具暴露给模型——谁先谁后？为什么这个顺序不能反？」
- 第三层：「工具 schema 升级了，跑到一半的旧任务还能恢复吗？相似工具被误选，你怎么度量、拿什么证明变好了？」
- 面试官在听什么：领域路由 → 候选检索（关键词+embedding+权限）→ schema 精排（参数匹配/风险/成本/历史成功率）→ 模型只在 Top-K 里选；先过滤后暴露，不能靠 prompt 叮嘱"这个别用"；工具注册带 risk_level、required_scopes、timeout、retry_policy、idempotency_support 与版本号。
- 常见失分答法：把全部工具描述塞进 system prompt 或改说"分几轮给"；只答"用 embedding 召回工具"没有权限层；认为模型看不到就不会调；schema 没有版本字段，升级后旧任务直接崩。
- 出处：https://www.nowcoder.com/discuss/922659050167226368（字节 Agent 面经汇总：规模化工具检索与路由、Schema 精排）｜ 2026-08-28 ｜ source_type=aggregation ｜ score=4 ；旁证 https://www.nowcoder.com/discuss/925342611194286080（同上一手：工具参数可靠性）｜ 2026-09-04 ｜ source_type=first_hand ｜ score=5

### 考点：高风险工具、幂等与人工审批
- 岗位类：ai-application / ai-solution
- 第一层：「删除、付款、发信这类高风险工具，你们是怎么管的？」
- 第二层：「调用超时了能直接重试吗？如果服务端其实已经执行、只是响应丢了，你判断得出来吗？」
- 第三层：「不能幂等的操作怎么处理？审批通过、恢复执行的时候模型或工具版本变了，还继续吗？这个副作用最后算谁的？」
- 面试官在听什么：先错误分类再决定能否重试；at-least-once + 幂等键 + 结果日志 + 补偿动作这套组合，并承认 exactly-once 做不到；高风险动作次数上限且强制审批；审计记录与回滚路径；责任边界说得清。
- 常见失分答法：答案就是"重试三次 + 指数退避"；坚称能做到 exactly-once；把审批实现成 prompt 里一句"请先跟用户确认"；把"执行成功但响应丢失"当成未执行。
- 出处：https://www.nowcoder.com/discuss/879393838081597440（阿里淘宝闪购 Agent 算法工程师实习一面：HITL、高风险工具管控、schema 校验、token 成本）｜ 2026-04-30 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/878600528970735616（腾讯/百度总结：失败重试与金融场景安全）｜ 2026-04-28 ｜ source_type=aggregation ｜ score=5

### 考点：Agent 评估与发布门禁
- 岗位类：ai-application / ai-algorithm / data
- 第一层：「你这个 Agent 的成功标准是谁定的？模型自己说完成了，算成功吗？」
- 第二层：「LLM-as-Judge 跟人工评分的一致性有多高？除了 judge，有没有规则、测试或者环境状态做独立验证？」
- 第三层：「上线门禁具体写在哪几条指标上，掉了会不会自动挡住发布？Task Success 和 Verified Success 差在哪？评测集怎么保证没混进训练数据？」
- 面试官在听什么：Outcome / Trajectory / State 三层分开判（结果对但路径不安全、答案像对但环境状态没变，都是 fail）；规则与测试先判硬约束、judge 只管开放部分、人审校准 judge；安全类一票否决；数据集版本化并记录来源与是否进过训练；shadow 模式也要管数据外泄。
- 常见失分答法：拿 LLM-as-Judge 的平均分当唯一门禁；把"demo 跑通"当上线证据；失败样本直接回灌训练集或长期记忆；只会背 benchmark 名字、答不出评测集怎么来的；用"模型自述完成"当成功判定。
- 出处：https://www.nowcoder.com/discuss/916476300372500480（米哈游 AI Agent 提前批一面：Agent 评估、AI coding 质量门禁）｜ 2026-08-09 ｜ source_type=aggregation（答题解析型）｜ score=4 ；旁证 https://www.nowcoder.com/discuss/800426409796624384（蚂蚁国际秋招面经：Agent 效果评测、NDCG、RAG vs 微调）｜ 2025-09-24 ｜ source_type=first_hand ｜ score=5

### 考点：bad case 归因与 Trace
- 岗位类：ai-application / data
- 第一层：「说一个你最近处理的 bad case，别讲顺利的那个。」
- 第二层：「当时怎么判断问题不在规划层，而是上下文、检索、工具还是模型？trace 里哪个 span 先出现异常？」
- 第三层：「修完之后怎么防止它再来一次——这条 case 有没有落成回归用例？平均指标没动的情况下，长尾变好了吗？用户失败时看到的是什么？」
- 面试官在听什么：一个可复现的分层排障顺序（输入→规划→上下文→检索→工具→模型→验证→Runtime）；span 带模型/prompt/工具版本、token、延迟、重试次数、是否产生副作用；统一的失败分类；修复带前后指标与回归用例；多 Agent 还要能说清失败传播链（谁先错、谁没拦住、谁把它变成外部副作用）。
- 常见失分答法："加了条 prompt 就好了"；只有 print 日志没有结构化 trace；归因落到"模型不行"；只报平均分不谈 worst 10%；说不出现在还有多少同类 case。
- 出处：https://www.cnblogs.com/tuaran/p/20164742（字节飞连 Agent 二面题：Tool Calling、bad case、Agentic RAG）｜ 2026-05-26 ｜ source_type=aggregation（含参考解答）｜ score=5 ；旁证 https://www.nowcoder.com/discuss/922659050167226368（bad case 五类定位：规划/检索/工具/推理/业务约束）｜ 2026-08-28 ｜ source_type=aggregation ｜ score=4

### 考点：路径震荡与失败预算
- 岗位类：ai-application
- 第一层：「Agent 在两个方案之间反复横跳的时候，你怎么知道它不是在正常探索？」
- 第二层：「你用什么信号判"无进展"——同工具同参数的重复率、连续状态摘要相似度、错误指纹，还是 artifact 到底变了没有？」
- 第三层：「判出来之后做什么？为什么不能只是把 max_iterations 调大？预算烧完时系统返回给用户的是什么？」（说明：本考点在素材里只有一条汇总级来源支撑，一手实录一般追问到第二层就转现场设计；第三层按"到此为止"处理，用户能自己给出检测+处置方案即可，不再往深压）
- 面试官在听什么：震荡与重试的区别是决策层有没有吸收失败证据；可量化的进展/震荡分数；超阈值要触发强制总结、禁止重复最近动作、请求替代计划、换模型或子 Agent、必要时转人工；失败预算是多维的（轮次、同动作次数、无进展次数、token、金额、墙钟、高风险调用次数）。
- 常见失分答法：唯一手段是调大最大轮次或加 timeout；把循环归因给 prompt 措辞；给不出 no-progress 的可计算定义；终止时只回一句"达到最大轮次"。
- 出处：https://www.nowcoder.com/discuss/922659050167226368（字节 Agent 面经汇总：路径震荡与强制重规划）｜ 2026-08-28 ｜ source_type=aggregation ｜ score=4

### 考点：多 Agent 到底是不是必需
- 岗位类：ai-application / ai-solution
- 第一层：「为什么一定要多 Agent，一个 Agent 挂一堆工具不行吗？」
- 第二层：「你跑过单 Agent 基线吗？如果把它换成固定 DAG 或 workflow，效果会掉多少——这个数字怎么来的？」
- 第三层：「多 Agent 多花了多少延迟和 token？什么条件下你会退回 workflow？两个子 Agent 并行写同一份状态时，怎么保证不互相覆盖？」
- 面试官在听什么：理由是上下文隔离、权限分域、可并行、失败可局部重试，而不是"角色更像真实团队"；有单 Agent 基线与消融数据；说得出通信与一致性成本、失败传播；不用 Multi-Agent 的条件；状态存储与竞争控制。
- 常见失分答法：用 planner/coder/reviewer 三个角色来回答架构问题；把 A2A 当多 Agent 的前置必选项；没跑过单 Agent 基线；被问延迟与 token 增量时给不出数量级。
- 出处：https://www.nowcoder.com/discuss/877151327091027968（阿里/蚂蚁/字节 Agent 开发面经总结：多 Agent 通信与质量保障）｜ 2026-04-24 ｜ source_type=aggregation ｜ score=5 ；旁证 https://www.nowcoder.com/feed/main/detail/e5e9311a623940eead6ec98c65e7f9e8（小红书大模型平台 Agentic 全栈一面凉经：编排层、意图分流、LangGraph 与自研取舍）｜ 2026-08-07 ｜ source_type=first_hand ｜ score=5

### 考点：什么时候该 SFT，什么时候只做模型路由
- 岗位类：ai-algorithm / ai-application
- 第一层：「Prompt 调到什么程度，你会停手去做 SFT？」
- 第二层：「那次到底是模型不知道，还是不会写？你在设计上怎么把这两种失败分开证明？」
- 第三层：「SFT 之后你怎么证明线上真的变好，而不是评测集本身偏了？为什么不先把简单 query 路由到小模型——成本和质量的边界谁拍的？」
- 面试官在听什么：判断顺序（先 RAG/路由/缓存，再谈训练）；数据从哪来、规模与质量怎么控、多样性与去重；灾难性遗忘与 replay；训练指标与线上成功分开；路由方案要带质量回归和成本对照，不是只说"换小模型"。
- 常见失分答法：为了"稳定"直接上 SFT 却给不出数据来源与条数；用微调去记会过期的事实；把 rank、epoch 当答案主体；说不清 SFT 后拿什么回归集复核；把 LoRA 效果不佳归因成单一超参。
- 出处：https://www.nowcoder.com/discuss/909920471301226496（淘天 Agent 社招一面：多任务冲突、DPO/GRPO、多步轨迹奖励）｜ 2026-07-22 ｜ source_type=aggregation（答题解析型）｜ score=4 ；旁证 https://www.nowcoder.com/feed/main/detail/78d6c8c30f1741e6b0a1a02d7b4bbfab（阿里淘天大模型 Agent 校招面经：SFT、RAG 评估、工具调度与延迟优化）｜ 2026-02-27 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/feed/main/detail/e810608338be4eb9bff23db1b7ed2472（牛客高赞"Agent 面试拷打"热帖：RAG 与微调取舍）｜ 2025-03-24 ｜ source_type=aggregation ｜ score=n/a

### 考点：结构化输出与回归
- 岗位类：ai-application / data
- 第一层：「让模型输出 1–5 分这种结构化评分，你怎么保证格式合法、理由和分数不打架、还能回归测试？」
- 第二层：「过了 JSON schema，但值在业务上非法——枚举里没有、分数超出范围、理由写的是 4 分却给 2 分，这层谁拦？」
- 第三层：「你改了一次 prompt，输出分布悄悄漂了，你怎么发现？失败那次的原始输出留不留，多久之后再也不会被回看？」
- 面试官在听什么：schema 校验之上还有语义与一致性校验；约束解码 + 带错误信息回喂的有限次修复重试 + 兜底降级；prompt 有版本 ID 且与评测结果关联可回滚；关注尾部 case 而非只看均分；保留原始输出用于审计。
- 常见失分答法：把 JSON mode 当正确性保证；解析失败就 except 掉或无限重试；只说"温度调低"；没有回归集、每次改 prompt 靠肉眼看三条样例；格式合法就当业务合法。
- 出处：https://www.nowcoder.com/discuss/925342611194286080（字节 9.3 一面：结构化评分输出、工具参数可靠性）｜ 2026-09-04 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/879393838081597440（淘宝闪购：schema 校验与高风险工具管控）｜ 2026-04-30 ｜ source_type=first_hand ｜ score=5 ；旁证 牛客"Agent 面试拷打"热帖（同上 URL）｜ 2025-03-24 ｜ source_type=aggregation ｜ score=n/a

### 考点：幻觉治理（事实性与忠实度分开治）
- 岗位类：ai-application / ai-product / data
- 第一层：「你这个系统里的幻觉，你怎么定义、怎么量出来？」
- 第二层：「事实性（答的东西对不对）和忠实度（有没有照检索到的内容答）你分开治吗？在金融或支付这类场景里，怎么保证一条答案能追溯到证据？」
- 第三层：「置信度低的时候是拒答、说不知道，还是转人工？这个阈值谁定的？用户最后拿到的那句话，他能照着往下做吗？」
- 面试官在听什么：分层治理（检索给证据、生成加约束、后处理做校验、必要时独立核查）；引用粒度到 chunk 且可点开核对；faithfulness 指标与人审一致性；拒答/转人工是有产品决策的（体验代价、谁承担后果）；关键实体走 grounding 或规则校验；不把未经审查的生产数据回灌。
- 常见失分答法："prompt 里写了不要编造"；引用只到文档级且从没校验过对不对；把 temperature=0 当解法；报"幻觉率下降"却说不清分母、样本量与统计窗口；低置信度时既不拒答也不转人工，硬答。
- 出处：https://www.nowcoder.com/discuss/888874988554448896（蚂蚁智能体与大模型应用一面：幻觉治理、混合检索）｜ 2026-05-20 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/916476300372500480（米哈游一面：幻觉、事实性与忠实度分层治理）｜ 2026-08-09 ｜ source_type=aggregation ｜ score=4

### 考点：项目个人贡献归因
- 岗位类：ai-application / ai-algorithm / ai-product / ai-solution / data（全类通用）
- 第一层：「RAG 加 MCP 这块是你做的吗？怎么做的、RAG 又是怎么构建起来的？」
- 第二层：「项目里 AI 贡献的代码占比大概多少？剩下的哪部分是你自己写的？」
- 第三层：「这个东西现在是什么状态、上线了吗？如果把 AI 工具全部拿掉，你还能交付哪一部分——你的不可替代之处具体在哪个模块？」（说明：2025 年一手实录里追问到这一层之后就转向"架构是什么、用什么框架、遇到什么困难"这类通用题，不再回到个人贡献；教练同理——第三层答不清就转基础题，答得清才继续压技术细节）
- 面试官在听什么：贡献边界能报到模块和文件级别；交付状态与效果口径分开说（生产落地 / 内部试点 / 原型验证 / 仅计划；实测结果 / 技术验证 / 估算）；"我用 AI 做完了"与"我设计并验证了"两件事分得开；数字有样本量与测量方式。
- 常见失分答法：把团队、框架或 AI 生成的东西整体说成个人产出；被问占比时含糊（"差不多都是我写的"却给不出模块名与提交记录）；简历写成技术名词清单，一句话概括成"用 LangGraph + RAG + MCP 搭了个问答系统"；说不明白业务逻辑（该候选人自己的复盘原话就是这一条）；用"效果不错"代替证据。
- 出处：https://www.nowcoder.com/feed/main/detail/5b4751ec41104a40b513738125a03ffd（字节 AI Agent 一面 16 题实录，含"是否你做的""AI 贡献代码占比"追问）｜ 2025-03-22 ｜ source_type=first_hand ｜ score=n/a（该实录仅给链接清单、未逐条标 ID）；旁证 https://www.nowcoder.com/feed/main/detail/91c5394e57c14927841d7a86bfe427c2（字节 Agent 一面 90 分钟凉经：代码 Agent、查询改写、上下文工程的项目追问）｜ 2026-04-09 ｜ source_type=first_hand ｜ score=5

### 考点：AI Coding 的质量验证
- 岗位类：ai-application / ai-solution
- 第一层：「AI 写的代码你怎么验证，而不是直接接受结果？」
- 第二层：「覆盖率是插桩算出来的还是你估的？哪些代码你根本生成不出有效单测，那部分怎么兜？」
- 第三层：「merge 成功等于任务成功吗？你提交给 reviewer 的证据是什么？多个 agent 并行改同一个仓库时，工作区怎么隔离、补丁怎么合、合完要不要重跑验证？」
- 面试官在听什么：区分"生成"和"交付"；静态检查、单元与属性测试、安全扫描、diff 审查、运行时验证、回滚这条链各自谁负责；测试盲区讲得出来（断言只覆盖 happy path、mock 掉真实副作用、自测自评）；每个子任务独立 worktree + 限制可改路径 + 补丁与验证证据、集成者按依赖合并后重跑全量；共享 artifact 不共享可变工作区。
- 常见失分答法："跑通测试就行"但答不出测试是谁写的；用覆盖率代替有效性；让同一个 agent 自己 review 自己；自研 Coding Agent 却说不出相对 Claude Code 的真实差异；并行改文件只说"最后 git 合一下"。
- 出处：https://www.nowcoder.com/feed/main/detail/91c5394e57c14927841d7a86bfe427c2（字节 90 分钟一面：代码 Agent 与覆盖率、插桩追问）｜ 2026-04-09 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/925163549431742464（快手一面：AI 代码质量兜底）｜ 2026-09-03 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/feed/main/detail/28edcddf0c204c08b6562a3e6e6b73ae（腾讯一面：自研 Coding Agent 与 Claude Code 持续追问）｜ 2026-04-04 ｜ source_type=first_hand ｜ score=5

### 考点：规模化、降级与"这套架构值不值"
- 岗位类：ai-solution / ai-application / data / ai-product
- 第一层：「日请求十几万次的时候，你这套东西先崩在哪一环？当时是怎么判断出来的？」
- 第二层：「为什么用 SQLite？换成 PG 要付出什么？为什么自研编排而不直接用 LangGraph——Harness 层和编排层的边界你怎么划？」
- 第三层：「真上量之后限流、排队、降级分别降的是什么？降完用户拿到什么？再往前一步：一个内部员工在用的工具，需要这么复杂的架构吗，成本谁付？」
- 面试官在听什么：瓶颈按层拆（模型、rerank、embedding、向量库、工具阻塞、重试风暴）并给 P50/P95；选型带着代价与迁移成本；降级链有优先级并管理用户预期；用任务成功率、首次成功率、延迟、成本、人工接管率证明这套东西值得；能把应用层延迟和 KV Cache、continuous batching、模型路由串起来讲。
- 常见失分答法：架构答案就是"我们用了 LangGraph、MCP 和向量数据库"；扩容=加机器；降级=报错；只会讲流程讲不清业务约束（2025 年一手复盘里候选人自评"说不明白业务逻辑"，同场面试官反馈也是这一条）；内部工具答不出成本归属与替代方案；被问 SQLite 时只说"轻"。
- 出处：https://www.nowcoder.com/feed/main/detail/e5e9311a623940eead6ec98c65e7f9e8（小红书大模型平台 Agentic 全栈一面凉经：十几万次请求扩容、SQLite 选型、LangGraph 与自研取舍）｜ 2026-08-07 ｜ source_type=first_hand ｜ score=5 ；旁证 https://www.nowcoder.com/discuss/926274020192841728（快手 AI 全栈二面：端到端交付与项目持续深挖）｜ 2026-09-07 ｜ source_type=first_hand ｜ score=4


---

## 2026 Q4 补盲追问链（suite-owned 自建，日期 2026-12-29）

### 考点：作品集与线上 Demo 现场质询
- 岗位类：ai-product / ai-application / ai-solution
- 第一层：「打开你最满意的在线 Demo 或仓库，如果我把最慢的外部接口断掉 10 秒，系统现在会怎么反应？」
- 第二层：「刚才展示的准确率或提速数字，评测集样本数是多少？分母里有没有排除超时和人工接管的请求？」
- 第三层：「这个项目里哪一段代码或设计文档是 AI 帮你生成的，你改掉了它哪一个原本会在线上出错的坑？」
- 面试官在听什么：故障注入下的真实降级路径、带分母与时间窗的指标口径、AI 协作贡献边界与可复现验证记录。
- 常见失分答法：现场只演示理想路径；说不清指标分母或只报单次跑通体验；无法解释 AI 生成逻辑中的关键取舍与边界测试。
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### 考点：AI 产品评测集校准与离线/线上指标背离归因
- 岗位类：ai-product / data
- 第一层：「你们用模型给输出打分时，怎么证明这个裁判模型自己的判分跟业务专家是一致的？」
- 第二层：「如果离线评测平均分涨了 8%，但上线后用户点踩率和转人工率反而上升，你按什么顺序查？」
- 第三层：「样本量不够跑显著 A/B 时，你用什么机制拦截版本回退并向老板交代上线风险？」
- 面试官在听什么：人审黄金集与裁判模型一致性（如 Cohen's Kappa/精确率/位置偏差校准）、离线样本分布偏移与入口摩擦排查、小流量灰度加人工抽检的发布护栏。
- 常见失分答法：直接信单一 LLM 打分无人工校准；离线涨分就全量发布；背离后只会继续堆提示词而不检查评测集是否污染或过时。
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### 考点：政企私有化算力账与 90 天分期防烂尾
- 岗位类：ai-solution
- 第一层：「客户说必须内网私有化上 DeepSeek/Qwen，除了买卡钱，你方案里还必须列出哪些成本项？」
- 第二层：「业务部门希望一口气签一年大单，但他们连可用数据目录都没理清，你怎么设计前 90 天的里程碑和验收退场线？」
- 第三层：「面对集团审计，如何证明这套多 Agent 方案不会让财务部门问出HR部门的内部制度原文？」
- 面试官在听什么：Full TCO（算力、部署运维、向量库、评测与人工复核、安全审计）、分期拨款敞口与量化验收阈值、检索/工具层前置 ACL 与日志审计。
- 常见失分答法：漏算人工接管和长期运维；无条件迎合客户大包大揽；依赖提示词做数据隔离而没有系统级权限过滤。
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored

### 考点：推理模型思考档位、Prompt Caching 与实时延迟治理
- 岗位类：ai-application / ai-algorithm
- 第一层：「同样一个客服或分析请求，你怎么决定走快模型还是高思考档位的推理模型？」
- 第二层：「开了前缀缓存后命中率依然很低，你首先会检查提示词拼接和工具列表里的什么位置？」
- 第三层：「老板要求单次任务成本压掉 40% 但关键指标不能掉，你按什么顺序动刀、拿什么门禁证明没降质？」
- 面试官在听什么：复杂度路由规则与置信度升级、固定前缀与动态变量分离（避免时间戳破坏缓存）、缓存+批量+路由+降思考档位的分步消融与质量门禁。
- 常见失分答法：所有请求一刀切走高推理档位；盲目改小模型不做回归集校验；不清楚动态字段位置会击穿前缀缓存。
- 出处：suite-owned 自建补盲（非外部一手面经）｜ 2026-12-29 ｜ source_type=self_authored
