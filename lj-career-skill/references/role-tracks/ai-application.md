# AI 应用岗题库(LLM·RAG·Agent)

> 来源:ai-engineering-interview-questions(Apache-2.0)+ 蒸馏加工 2026-08-24
> 岗位定位:AI 应用工程师(LLM·RAG·Agent 方向)。主池 = Prompt Engineering / RAG / AI Agents / LLMOps / AI System Design / Evaluation / AI Infrastructure / Coding,LLM Fundamentals 作基础层,Safety 仅作概念层引用。岗位类映射规则以 `entrance.md` 判定为唯一来源。
> 题目全部逐字引自素材池(492 题/16 章),每题标注来源章节;自建题为零,如出现以 `[自建]` 标注。

## 部分一:10 题序(破冰 → 基础 → 项目深挖 → 行为 → 反问)

### Q1 【破冰】 What is AI Engineering, and how does it differ from Machine Learning Engineering?(来源:Behavioral and Scenario-Based Questions)
**考察点**: 能否说清 AI 工程与 ML 工程的边界差异——从"训练模型"转向"提示工程/检索/编排/评测"的组合工程,以及他把自己放在哪一段。
**追问链**: 原题 → **追问1(知识下沉)**: 一个业务问题进来,你怎么判断该走 prompt 工程、RAG 还是微调?三个手段的分工判据是什么?(对应素材:When should you choose fine-tuning over RAG over prompt engineering?) → **追问2(真实场景矛盾)**: 你刚才说"先 RAG 后微调",那接手一个"标注数据只有 200 条但领域术语极多"的新项目,你会推翻自己的判断吗? → **追问3(大厂档特有·极限条件/权衡)**: 在一个 1000+ 工程师的平台上,AI 工程师和 MLE 的边界会切在哪?prompt、评测、网关归谁?当另一个部门改走了你最稳定的 prompts,你怎么把变更权规范下来?

### Q2 【基础-LLM】 What is a Large Language Model (LLM), and how does it work?(来源:LLM Fundamentals)
**考察点**: 是否真懂生成原理——token 化、自回归逐 token 生成、注意力与 KV cache,而非背定义。
**追问链**: 原题 → **追问1(知识下沉)**: 为什么第一个 token 比后面的慢?(对应素材:Why is the first token slower than the rest in an LLM?)这背后是 prefill 与 decode 的什么差异? → **追问2(真实场景矛盾)**: 流式输出时 LLM 并没有重看前文,那"生成一致性"靠什么保证?客户端拿到一半断开重试,会产生什么不一致? → **追问3(大厂档特有·极限条件/权衡)**: 上下文按 20 个并发请求算,KV cache 内存就吃满,你如何设计"请求并发 × 上下文长度 × KV cache 预算"的容量关系?连续批处理、Paged Attention 各自解决哪一层?

### Q3 【基础-RAG】 What is Retrieval-Augmented Generation (RAG), and why is it important?(来源:RAG)
**考察点**: 能否讲清"检索-增强-生成"三段结构与它相对裸提示词/微调的价值坐标(知识可更新、可溯源)。
**追问链**: 原题 → **追问1(知识下沉)**: RAG 管线的关键组件有哪些?检索质量和生成质量分别由哪一段决定、怎么归因?(对应素材:What are the key components of a RAG pipeline?) → **追问2(真实场景矛盾)**: 两条文档互相打架,检索都命中了,系统该答哪条?你靠什么机制裁决,而不是模型自由发挥?(对应素材:Your enterprise RAG system returns contradictory answers from different source documents) → **追问3(大厂档特有·极限条件/权衡)**: 知识库百万级文档、每天 10% 增量更新,你的索引与向量库更新策略是什么?检索一致性 vs 更新延迟,你怎么定线上 SLO?

### Q4 【基础-Agent】 What is an AI agent, and how does it differ from a simple LLM call?(来源:AI Agents)
**考察点**: 判别式回答——能区分"一次补全"与"带循环/工具/状态的执行体",并说清 agent 是工程产物而非模型特性。
**追问链**: 原题 → **追问1(知识下沉)**: agent loop 什么时候停?停不下来的判断信号是什么?(对应素材:What is an agent loop, and how does it decide when to stop?) → **追问2(真实场景矛盾)**: 代理第一次调工具成功、第二次失败,中间状态怎么恢复?你生产上真恢复过吗,还是直接重跑?(对应素材:How do you handle agent failures and implement error recovery?) → **追问3(大厂档特有·极限条件/权衡)**: 多 agent 并行同时改同一份外部资源(订单库/代码仓),你怎么防死锁与重复副作用?幂等键怎么设计?

### Q5 【深挖-系统设计】 Design a RAG System (Chat with Your Documents)(来源:AI System Design)
**考察点**: 端到端设计能力——先问需求(文档类型/规模/延迟/权限)再定切分、嵌入、检索、重排、生成、评测闭环,而不是报菜名。
**追问链**: 原题 → **追问1(知识下沉)**: 文档里有表格、多栏 PDF,只做纯文本抽取会漏什么?版式信息怎么保留?(对应素材:Your RAG system struggles with PDF documents containing tables and layouts) → **追问2(真实场景矛盾)**: 有人说"切片调参太琐碎,长文直接整段塞上下文就行",你用哪条实验或成本证据回应他?什么时候他可能是对的? → **追问3(大厂档特有·极限条件/权衡)**: 给 2000 人内部用、权限到文档级,你选"检索前过滤"还是"检索后过滤"?在高并发下两者的延迟、索引成本、漏检风险怎么权衡?

### Q6 【深挖-排障】 Your RAG system is hallucinating despite having the right context. How do you fix it?(来源:RAG)
**考察点**: 归因排障能力——按"检索段→提示段→解码参数→模型段"逐层隔离,而不是一上来换模型。
**追问链**: 原题 → **追问1(知识下沉)**: 怎么先区分幻觉发生在检索段还是生成段?faithfulness 和 relevance 两个指标分别抓住哪一段? → **追问2(真实场景矛盾)**: 检索给了正确片段、模型就是不引用,你是改提示、调 temperature、换 rerank 还是换模型?你的判据和实验顺序是什么? → **追问3(大厂档特有·极限条件/权衡)**: 这类幻觉线上占 2%,老板要求压到 0.5% 才放行,你花 3 周搭建的评测集与回归门禁长什么样?怎么证明你压是对的而不是过拟合了 50 个样例?

### Q7 【深挖-Agent 工程】 Your AI agent is stuck in an infinite loop. How do you detect and break the cycle?(来源:AI Agents)
**考察点**: 落地而不是概念——循环定义、检测信号、预算上限、中止后的状态恢复与用户交代。
**追问链**: 原题 → **追问1(知识下沉)**: "循环"的工程定义是什么?同一工具调用重复 3 次算不算?你靠什么信号检测(重复输出/步数上限/成本阈值)? → **追问2(真实场景矛盾)**: 检测到循环触发中止后,任务没完成——你回滚到哪一步?转人工还是降级成单次 LLM?产品上怎么对用户交代? → **追问3(大厂档特有·极限条件/权衡)**: 无状态微服务架构里,一个 agent 跑 200 步、每步都有中间状态,崩溃恢复的成本怎么设计才最低?检查点(状态快照)该存哪些、省哪些?

### Q8 【深挖-LLMOps】 Your LLM costs are too high in production. How do you reduce costs without degrading quality?(来源:LLMOps)
**考察点**: 降本手段全景与量化——模型路由/降档、缓存、上下文压缩、批量、推理优化,每项能答出收益与风险。
**追问链**: 原题 → **追问1(知识下沉)**: 先算账:你从哪些指标看出钱花在哪?Prompt 缓存命中率、token 单价、向量库成本、失败重试,各自怎么拆?(对应素材:How do you estimate the cost of running an AI-powered feature in production?) → **追问2(真实场景矛盾)**: 方案是"换便宜模型",质量一测掉 8%,业务方不认。你用什么 A/B 指标体系说服他?没有基线评测集时你敢换吗? → **追问3(大厂档特有·极限条件/权衡)**: 预算 30 万/月锁死、业务量翻倍、团队 3 个人,你排降本优先级(路由→缓存→蒸馏→自建推理)的节奏是什么?哪个收益最快、哪个风险最大?

### Q9 【行为】 Describe a time when you had to choose between model accuracy and latency. How did you make the decision?(来源:Behavioral and Scenario-Based Questions)
**考察点**: 决策框架——是否有量化指标、是否权衡过业务上下文、是否止损复盘(STAR 结构)。
**追问链**: 原题 → **追问1(知识下沉)**: 当时两个方向的具体数字是多少?P95 延迟、准确率、成本各自怎么测、怎么定可信阈值? → **追问2(真实场景矛盾)**: 换到医疗/金融判断类场景(错判代价不可逆),你还敢"延迟优先"吗?业务上下文是怎么改变你的权衡曲线的? → **追问3(大厂档特有·极限条件/权衡)**: 上线后实际数据和你预估差多少?偏差超多少算你判断失误?如果再选一次,哪个步骤你会改?

### Q10 【反问】 Where do you see AI engineering heading in the next 3-5 years?(来源:Behavioral and Scenario-Based Questions;角色复用为候选人反问面试官)
**考察点**: 用反问撬动信息——判断面试公司处于"降本落地"还是"前沿探索"阶段,反推岗位真实工作内容。
**追问链**: 原题 → **追问1(知识下沉)**: 面试官答"Agent 化/端到端评估"后,追问一句"目前贵司这条路最大的阻塞是什么?"——阻塞点是缺数据、缺基建还是缺业务场景? → **追问2(真实场景矛盾)**: 若对方答"我们在做 deep research agent",实时追问"单个任务成本大概做到多少、多长?"——把反问变成对团队落地深度的探测。 → **追问3(大厂档特有·极限条件/权衡)**: 对大厂追加"贵司判断大模型推理成本与质量问题的最优解是什么?"——听对方是信模型厂商迭代,还是自己做路由/蒸馏/自建推理,判断团队实力与岗位天花板。

---

## 部分二:主题库 20 题

### 主题一:Prompt 工程(4 题)

### Q11 What is chain-of-thought (CoT) prompting, and when should you use it?(来源:Prompt Engineering)
**考察点**: CoT 的适用边界——推理类任务增益明显,事实检索/简单分类可能无益甚至有害。
**追问链**: 原题 → **追问1(知识下沉)**: CoT 与 self-consistency 的区别是什么?什么场景下自我一致性比单次 CoT 更值(收益 vs N 次调用成本)? → **追问2(真实场景矛盾)**: 你的 CoT 在数学题上提了 20 分,但产品要求 200ms 出结果,你方案怎么改?若裁掉 CoT,用什么兜住质量?

### Q12 What is prompt injection, and how do you defend against it?(来源:Prompt Engineering)
**考察点**: 区分直接/间接注入,防御是分层体系(输入清洗、输出过滤、权限隔离、工具白名单),而非"给模型加一句不要听用户的"。
**追问链**: 原题 → **追问1(知识下沉)**: 间接注入(藏在文档/网页里的指令)的攻击路径是什么?RAG 场景下注入面为什么比纯 chat 更大? → **追问2(真实场景矛盾)**: 你做了输出过滤,结果用户抱怨"正常回答也被拦了"——误杀率多高可接受?什么场景下你会放弃语义过滤、改用"可控工具+权限"兜底?

### Q13 How do you structure prompts for consistent structured output (JSON, XML)?(来源:Prompt Engineering)
**考察点**: 结构化输出的工程层次——格式约束(JSON mode/schema)、采样温度控制、解析失败兜底,知道提示词不是唯一保险。
**追问链**: 原题 → **追问1(知识下沉)**: 为什么写了"return JSON"生产上仍会出现坏格式?除提示词外你上哪几道保险?(对应素材:How do you implement structured output from LLMs reliably in production?) → **追问2(真实场景矛盾)**: 解析失败重试 2 次后仍坏,你选降级输出原文给用户,还是后台静默用更强模型重试?失败链路怎么观测?

### Q14 Your few-shot prompting gives inconsistent results across similar inputs. How do you stabilize it?(来源:Prompt Engineering)
**考察点**: 提示敏感度归因——区分"例子的覆盖度/顺序问题"与"模型本身神经敏感",以及何时该换手段(检索式样例/RAG 化/微调)。
**追问链**: 原题 → **追问1(知识下沉)**: "不稳定"怎么量化?你能设计一个实验把"例子选择不当"和"模型方差"分开吗? → **追问2(真实场景矛盾)**: 改了 5 版 few-shot 仍然波动,你是上示例库检索(RAG 化的动态 few-shot)、做 prompt 版本回归,还是转微调?判据是什么、周期多长?

### 主题二:RAG 五点抽样与重排(6 题)

> 五点链:切片(Q15)→ 嵌入(Q16)→ 抽样/混合检索(Q17)+ 查询改写(Q19)→ 重排(Q18)→ 评估(Q20)。

### Q15 What are chunking strategies, and how do you choose the right chunk size?(来源:RAG)
**考察点**: 切片是检索质量的根——粒度与"语义完整单元"的匹配,以及结构感知(parent-child)策略何时值得。
**追问链**: 原题 → **追问1(知识下沉)**: 固定大小、递归、语义切片各自的失败模式是什么?为什么固定 512 token 对表格和长文档都会翻车? → **追问2(真实场景矛盾)**: 你的库是"合同条款 + 年报表格 + 聊天记录"混载,单一切片策略在哪一步破?多策略按文档类型路由的维护成本你算得过账吗? → **(大厂档第三层)**: 上线 parent-child 两级索引后,检索命中率升了但向量库成本涨 40%,你怎么量化"命中率涨幅 × 成本涨幅"并决定回滚?

### Q16 How do you choose an embedding model for your RAG system?(来源:RAG)
**考察点**: 选型维度——领域术语、多语言、维度/成本、有无自带 rerank,以及标准化评测集 vs 自己建评测集。
**追问链**: 原题 → **追问1(知识下沉)**: 你判断领域嵌入效果差,怎么定位是词表/分词问题还是语义对齐问题?换模型前先做什么? → **追问2(真实场景矛盾)**: 新模型效果好但维度/分布变了,线上百万存量向量怎么无感迁移?(对应素材:Your new embedding model has different dimensions from the existing vectors in production / You deployed a new embedding model, and search quality crashed overnight)双写灰度期的排序一致性怎么保证?

### Q17 What is hybrid search, and why is it better than pure vector search?(来源:RAG)
**考察点**: 向量检索对精确匹配(型号、编号、人名、专有名词)的天然弱点,BM25 互补与融合打分(加权/RRF)。
**追问链**: 原题 → **追问1(知识下沉)**: 举一个"相似度 0.95 但完全跑题"和"相似度 0.3 但正是用户要的"的真实案例,各说明召回设计里缺了什么? → **追问2(真实场景矛盾)**: RRF 与加权融合、各切一半召回,你怎么决定?上线后如何证明"确实比纯向量好"而不仅是感觉?(对应素材:Your vector search returns irrelevant results despite high similarity scores)

### Q18 What is re-ranking, and how does it improve RAG retrieval quality?(来源:RAG)
**考察点**: 粗排-精排两段式的价值:top-k 大召回后精排,以及 reranker 的延迟/成本与收益的性价比判断。
**追问链**: 原题 → **追问1(知识下沉)**: 为什么"把 top-k 从 50 砍到 5"常常解决不了"前五条都不对"?砍小 vs 重排各解决什么不同问题? → **追问2(真实场景矛盾)**: 加 reranker 延迟 +300ms、命中率 +8%,业务阈值是什么?你怎么测出这 8% 且不是过拟合了评测集? → **(大厂档第三层)**: 大库(千万级)下两级 rerank(粗排全量→精排 20→再精排 5)的延迟预算怎么分?跨语言、表格类文档 reranker 失效怎么办?

### Q19 What is query transformation in RAG (HyDE, query decomposition, step-back prompting)?(来源:RAG)
**考察点**: "先想好怎么问再答"的工程化:查询改写适配检索表达,分解适配多跳问题,知道每次改写都是成本。
**追问链**: 原题 → **追问1(知识下沉)**: HyDE 的原理和已知失效模式是什么?为什么多跳问题要分解而不是全局改写一遍? → **追问2(真实场景矛盾)**: 每次改写多一次 LLM 调用,p99 延迟与成本涨多少?改写失败时你降级为原始查询还是放弃回答?(对应素材:Your RAG system fails on multi-hop questions that require combining multiple facts)

### Q20 How do you evaluate a RAG system? Explain faithfulness, relevance, and context precision/recall.(来源:RAG)
**考察点**: 检索段指标(context precision/recall)与生成段指标(faithfulness/relevance)分离的评测口径,以及"改哪一段"的决策映射。
**追问链**: 原题 → **追问1(知识下沉)**: "检索很好但生成差"与"生成很好但检索差",两组指标各自怎么说?你分别去改哪段? → **追问2(真实场景矛盾)**: 四个指标人工标注成本如何?你用什么自动化近似(LLM-as-judge 打标),接近率多少你才敢在回归里自动判卡? → **(大厂档第三层)**: 线上每天数据回流,你如何把用户反馈(点踩/追问)折算成这四个指标的线上版本,形成离线-在线闭环?(对应素材:How do you evaluate a RAG system end-to-end? / How do you implement continuous evaluation for production AI systems?)

### 主题三:Agent 编排(3 题)

### Q21 Explain the ReAct (Reasoning + Acting) agent architecture.(来源:AI Agents)
**考察点**: 思考-行动-观察循环的结构与停止条件,以及 ReAct 与单纯 CoT、Plan-and-Execute 的适用差异。
**追问链**: 原题 → **追问1(知识下沉)**: ReAct 在什么任务上会退化成"自说自话的一大堆输出"?判断信号是什么? → **追问2(真实场景矛盾)**: 一个要 30 步的单线程 ReAct,你改成 Plan-and-Execute 或并行子代理,收益在哪、代价在哪?测试样例怎么分层?

### Q22 What is agent orchestration, and how do you implement it?(来源:AI Agents)
**考察点**: 编排层的职责——任务拆分、状态流转、错误恢复、中断重试;是否真写过图/状态机类框架而非只用编排库默认链。
**追问链**: 原题 → **追问1(知识下沉)**: 单 Agent 与多 Agent 的边界在哪?什么功能"越拆越坏"?(对应素材:What is the difference between single-agent and multi-agent systems?) → **追问2(真实场景矛盾)**: 两个子 agent 给出互相矛盾的结果,谁裁决?裁决错了,你怎么从 trace 里定位是哪一步污染的? → **(大厂档第三层)**: 线上长任务(百步级)编排器的状态存 Redis 还是 DB?中断恢复的语义是"重跑本步"还是"回滚全局"?副作用已发生(已发邮件/已扣费)怎么补偿?

### Q23 Your AI agent has many tools, but keeps picking the wrong one. How do you improve tool selection?(来源:AI Agents)
**考察点**: 工具选择的工程手段:收窄工具面、重写描述、语义路由、工具检索(工具太多先搜工具),以及"选对工具却传错参数"的区分处理。
**追问链**: 原题 → **追问1(知识下沉)**: 工具描述怎么写才让模型选对?举例:相似工具(查订单 vs 查物流)怎么消歧? → **追问2(真实场景矛盾)**: "选错工具"和"选对工具但参数提取错"(对应素材:Your LLM selects the right tool but extracts the wrong parameters)是同一层问题吗?分别由哪层修复字段/约束/校验兜?校验失败后重试策略怎么定?

### 主题四:LLMOps 降本与监控(3 题)

### Q24 How does Prompt Caching work?(来源:LLMOps)
**考察点**: prefill 缓存原理、严格前缀命中规则、多轮对话与动态参数的缓存编排,以及命中率的度量。
**追问链**: 原题 → **追问1(知识下沉)**: 为什么要求"前缀完全一致"?系统提示词里动态拼用户名/时间戳,是怎么把缓存打废的?变量的放置顺序有什么讲究? → **追问2(真实场景矛盾)**: 命中率 40%,公司要求再砍一半成本。除缓存外,降档路由、上下文压缩、语义缓存(对应素材:Implement semantic caching for LLM queries)你按什么顺序上?每项预期省多少?

### Q25 What is LLM observability?(来源:LLMOps)
**考察点**: 观测面的完整性——延迟分解(prefill/decode)、token 成本、调用错误、质量退化、端到端 trace,以及"没报错但变差"怎么查。
**追问链**: 原题 → **追问1(知识下沉)**: 你观测到"回答质量下降"但系统零报错,按什么顺序定位是提示词改动、模型升级、还是检索退化?(对应素材:Your AI pipeline has zero visibility into which step is failing) → **追问2(真实场景矛盾)**: 日志里被抓到 PII——全量记录和合规怎么平衡?(对应素材:How do you handle PII and sensitive data in LLM inputs and outputs)脱敏与复现排障的取舍你选哪边、为什么?

### Q26 What is semantic routing, and how do you implement it in a multi-model system?(来源:LLMOps)
**考察点**: 模型分流——路由判据(复杂度/语言/成本/权限)、路由准确性监控,以及"错误进小模型"的代价闭环。
**追问链**: 原题 → **追问1(知识下沉)**: 路由判据用什么实现(嵌入相似度、小分类器、规则)?各自上线成本与维护成本如何比较? → **追问2(真实场景矛盾)**: 路由把难题错分给便宜模型,用户体验投诉上来——你用什么指标监控误路由率?误路由样本怎么回流重建路由策?(对应素材:How do you implement fallback strategies / What is model routing at the infrastructure level)

### 主题五:系统设计(2 题)

### Q27 Design a Deep Research Agent(来源:AI System Design)
**考察点**: 研究型 agent 的架构要素:问题拆解、检索规划、多源交叉验证、引用合成、预算与时间控制;是 RAG+Agent 的缝合题。
**追问链**: 原题 → **追问1(知识下沉)**: 任务预算 3 分钟 vs 30 分钟,设计会怎么变形?收敛条件(何时停止继续检索)怎么定? → **追问2(真实场景矛盾)**: 不同来源互相矛盾时,合成回答的规则是什么?宁可说"有分歧"还是替用户做裁决?(对应素材:How do you design a RAG system that handles conflicting information across sources?) → **(大厂档第三层)**: 千级并发 deep research、单任务 100+ 次模型调用,你的成本上限、调度优先级与排队策略怎么设计?用户取消任务后已发生成本怎么结算?

### Q28 Design Memory for a Personal AI Assistant(来源:AI System Design)
**考察点**: 记忆分层(短期上下文/长期向量记忆/结构化档案)与生命周期,以及记忆写入的时机选择与污染控制。
**追问链**: 原题 → **追问1(知识下沉)**: 增量写入 vs 定时总结(compaction),各自在什么时间尺度失真?上下文压缩的取舍是什么?(对应素材:How does context compaction work? / How do you handle long contexts efficiently in production) → **追问2(真实场景矛盾)**: 用户说"忘掉关于 X 的一切",但 X 已在向量库、摘要里、且在模型上下文里——删除的一致性与成本怎么处理?(对应素材:A user invokes the right to be forgotten, but their data is in your model weights. How do you comply?)

### 主题六:评测(2 题)

### Q29 What is LLM-as-a-judge evaluation, and what are its limitations?(来源:Evaluation)
**考察点**: 判分机制(打分/成对偏好)、已知偏差(位置偏差、冗长偏好、自我偏好),以及用人工抽样校准的方法。
**追问链**: 原题 → **追问1(知识下沉)**: 缓解位置偏差、冗长偏好你能说出哪些具体机制?它们各自引入什么新偏差? → **追问2(真实场景矛盾)**: 用同代模型评同代输出(如 GPT-4 评 GPT-4),老板怀疑"自卖自夸"——你怎么设计一组对照实验让结论可信? → **(大厂档第三层)**: Judge 本身会漂移(模型升级/版本切换),跨版本评测一致性怎么维护?评审回归的拒绝率阈值怎么定,避免"评测系统变成新的单点"?

### Q30 How do you evaluate the quality of AI agents?(来源:Evaluation)
**考察点**: 从端到端结果到过程痕迹的分层评测——任务完成率、终态正确性、步骤有效性、工具调用正确率、成本约束。
**追问链**: 原题 → **追问1(知识下沉)**: 为什么不能只看"最终答案对不对"?路径绕远、无效工具调用、不可复现,分别用什么指标抓住? → **追问2(真实场景矛盾)**: 线上用户反馈样本稀疏且有偏(差的人更爱骂),你怎么把稀疏口碑折算成离线可回归的指标?新 agent 版本上线前,评测的门槛划线(通过率)你从哪定?(对应素材:How do you implement continuous evaluation for production AI systems?)

---

## 部分三:追问深度分档规则

- **大厂档(3 层追到底)**: 走完 知识下沉 → 真实场景矛盾 → 极限条件/权衡 全链,第三层必须逼到量化(具体延迟/token 成本/并发与故障边界)与真实权衡(成本×质量×风险),答不到不降级,不换浅题。
- **中小档(2 层)**: 固定问 知识下沉 + 真实场景矛盾 两层;第三层只"点"不"追"(口头问一句"线上百万级会怎样"即止),不进分布式实现与推理内核。
- **小微档(追到"你一个人能不能做")**: 收敛到独立交付验证——从 0 到 1 完整闭环(数据→切分→建库→接口→监控→排障)是否亲手做过、出问题自己能不能查,不考评测体系与规模化;认知面弱但执行闭环强,可补偿给过。


---

## 部分四：2026 Q4 补盲题（suite-owned 自建，日期 2026-12-29）

### Q31 [自建] 面试官现场打开你的 GitHub 作品集或在线 Demo，你怎么讲清架构边界、实测数据与 AI 协作代码质控？
**考察点**: 作品集现场拆解、指标诚实性与代码质量兜底
**追问链**: 追问1：如何用一页数据流图在 60 秒内说清核心模块、外部依赖和失败回退？ → 追问2：哪些测试或门禁证明 AI 辅助生成的代码在边界输入下不会静默出错？ → 追问3：如果面试官现场改一个约束（如断网或超长文档），你打算从哪一层开始改？

### Q32 [自建] 面对多模态或语音实时 Agent，如何把端到端首字延迟压进可接受阈值并控制缓存成本？
**考察点**: 流式链路延迟拆分与缓存优化
**追问链**: 追问1：ASR、检索、推理、TTS 各自耗时怎么打点拆分？哪个环节最适合做并行与预热？ → 追问2：系统提示词、工具定义与动态对话历史怎么排序才能最大化前缀缓存命中？ → 追问3：高峰期上游模型限流抖动时，如何做无感切流与降级提示而不丢失会话状态？
