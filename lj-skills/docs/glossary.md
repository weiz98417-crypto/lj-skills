# lj-skills 生态术语表

> CONTEXT 式词汇表：生态内关键术语的唯一权威定义。术语被哪个机制引入，就在哪条记源（阶段编号）。
> 修改术语时必须同步更新本表——词汇漂移是低估的表现。
> 别名约定：子技能（如 lj-career-skill）的 CONTEXT.md 只记录"决策经过"与 `_Avoid_` 约束,**定义一律以本表为准**（v2.8.1 起执行）。

| 术语 | 定义 | 引入 | 出处 |
|------|------|------|------|
| 数据特征三维 | industry 评估数据的三维：数据量（小/中/大/海量）× 数据复杂度（简单/中等/复杂）× 结构化程度（高/中/低）。三维取值决定技术路径映射。 | v2.x | industry `references/data-characteristics.md` |
| 就绪度画像 | industry Phase 3 输出的结构：5 维×4 级（数据/技术基础设施/人才/治理合规/组织战略，各 L1-L4）→ 加权均分得总分档位 A-D → 最低维标"短板维"。呈现为"画像→短板→路径"三段。 | C1 | industry `references/framework.md`、`phase-outputs.md#phase-3` |
| 短板维 | 就绪度画像中得分最低的维度。它是推荐路径的主导因素（如短板在数据 → 先治理；短板在人才 → 先招人/买方案），也是"暂缓 AI 落地"的判断依据。 | C1 | 同上 |
| 自动化潜力分 | efficiency 五项测试的量化分：四项（输入可描述/输出可验证/有参考样板/错误成本可控）各 0-1 分，潜力分 = 四项乘积 × 投入系数（业界 automation potential ≈ structure×frequency×error-cost 的乘积式；投入系数由频率×单次耗时查表，替代旧"耗时占比"单一自估——拆分后显式可审计）。阈值：≥0.5 立即改造 / 0.25-0.5 计划改造 / <0.25 观望。 | C3 | efficiency SKILL.md P1.5 |
| 客户档位（S/M/L） | 客户分层档位：S=个人/小团队（≤5 人）；M=中小企业（小团队~部门级，有领导层决策）；L=大企业·体制内（国企/事业单位/政府机关/大型民企）。**只裁剪诊断深度，不决定路由**（S 档做业务/行业结合问题照走 industry，S 深度=文件+口述+实时搜索；L 档组织维度全开）。路由只由意图判定（内部提效→efficiency；业务/行业结合→industry；产品文档→product；汇报→proposal）。基于现成问题判定（efficiency P1.1 三约束 + industry 机构性质），零新增访谈负担。 | E1 | customer-tier-matrix.md；各 skill state 的 `customer_tier` |
| 搜索计数键 `.tool_call_counts.search` | state-{skill}.json 中记录实时搜索次数的键（按插件安装时由 hook 累加，否则由教练检索后写回）：anysearch CLI（Bash 调用）/WebSearch/WebFetch 一律计入 `search`；雷达调用计入 `Skill(lj-tech-radar)`。各 skill validate.sh 的强制阈值基于这两个键。 | A3 | 各 skill `scripts/validate.sh` |
| 实时搜索 | 官方协议名（统一替代旧术语 web_search）：默认 `python3 $SUITE_ROOT/anysearch/scripts/anysearch_cli.py search "<关键词>" --max_results 5`（批量 `batch_search`、全文 `extract`、接口 `doc`）；python3 优先、无 python3 的机器用 python 回退；CLI 不可用时回退 WebSearch/WebFetch。两种方式均计入搜索计数。 | A3 | 各 skill SKILL.md 协议段 |
| 数字纪律 | 交付纪律（D1）：一切 %（提效%/渗透率/ROI/对标数字）必须标注来源（搜索/基准文献/行业报告）或"经验假设（待验证）"；效果给区间不给单点，禁止无来源精确数字；用户自估数据标"自估/实测"。与 product"事实/假设分离"同源。 | D1 | industry/efficiency SKILL.md 约束区 |
| 阈值登记纪律 | D2：所有阈值/常数/口径必须在本表登记并标注依据状态（文献/内部/结构），无支撑的为"内部校准值·假设（待验证）"，禁止散落无标注常数；新增阈值先入本表再写入使用点。 | D2 | 生态阈值与 Magic Number 登记表 |
| 方向档 | 面试方向分级：大厂/中小/小微（特例公司按 company-profiles 覆盖；第四档国企留口不启用），只决定轮次/侧重/题型配比/追问强度/评分权重，不决定岗位类。 | INT | lj-career-skill `references/direction-profiles.md` |
| 小微规模信号 | 小微档上界 = ≤100 人且早期创业/AI 孵化团队；边界规则：≤100 人但 B 轮以上或稳定盈利 → 落中小档。判定规则以 direction-profiles「判定规则表」为唯一权威。 | INT v2.8.1 | lj-career-skill `references/direction-profiles.md`、`entrance.md` |
| 岗位类（Role Track） | 题库按岗位分五类+通用兜底：AI 算法 / AI 应用（LLM·RAG·Agent）/ AI 产品 / AI 方案（企业落地·售前）/ 数据；传统研发岗走 tech-questions 兜底。 | INT | lj-career-skill `references/role-tracks/` |
| 破绽点清单 | 入场诊断产物：简历弱点（项目无数字/技能断层/时间线断档/跳槽频率/单薄个体/用例失真）六类信号，全部标记为本场必考题。 | INT | lj-career-skill `references/entrance.md` |
| 追问死亡记录 | 复盘时记录用户答崩的追问类型（技术深挖/行为倒逼/陷阱挑战/资源预算）+ 层级，跨场次聚合为死亡热区（state-interview.json `death_chains`）。 | INT | lj-career-skill `references/retro.md`、`profile.md` |
| 简历环 / 面试环 | 求职教练双环：简历环 A（证据还原→指导→制作→优化）+ 面试环 B（入场诊断→训练→复盘）。入场先判用户状态给路线，可任选一段；全流程=先 A 后 B。 | INT v2.7 | lj-career-skill `references/resume-guide.md` 等 |
| 主张—证据账本 | `~/.lj-skills/state-claims.json`。逐条强主张的事实基线：原始事实/候选表述/责任级/证据/确认状态/追问展开点/个人边界/风险；状态机=已确认/待确认/已过期/不采用。简历环审计它、面试环从它出追问、外部核实可翻状态；"待确认"不进成稿。 | INT v2.7 | lj-career-skill `references/claims.md` |
| 三条诚实路径 | 发现"简历写得比实际掌握更强"只给三条：补事实 / 补知识 / 降表述。外部核实是可选的第 0 条前置；无美化路径。 | INT v2.7 | lj-career-skill `references/claims.md`、`resume-guide.md` |
| 面试契约 | 开训一句话：轮次+题量+反馈策略（训练档 immediate 即时点评 / 全真档 deferred 零点评）+提示策略（仅应求）+单 Claim 追问上限。契约是边界不是表单。 | INT v2.7 | lj-career-skill `references/session-contract.md` |
| 复练队列 | 复盘输出尾部给复练队列（claim_id+下一题型：变体/反事实/故障/压缩/证据），写入档案；下次进场优先出变体题。只覆盖 partial/unverified/矛盾项，不机械重问原题。 | INT v2.7 | lj-career-skill `references/retry.md`、`profile.md` |
| 证据还原 | 用户贴 AI 编程对话/项目记录 → 九段链（背景/决策/个人动作与 AI 分开/交付状态/落地范围/效果证据/边界/待补/追问）→ 写回账本。教学反注水入口。 | INT v2.7 | lj-career-skill `references/evidence-chain.md` |

---

## 术语交叉约定

- "实时搜索验证" vs "搜索计数"：前者指行为纪律（必须搜），后者指 state 里的计数键（搜没搜）。
- "客户档位" vs "诊断深度 L2/L3/L4"：前者是客户侧分层（仅决定深度裁剪），后者是数据源能力层（决定可分析深度），互不替代；两者都不参与路由。
- "就绪度档位 A-D" 与 "数字化成熟度 L0-L4"（Phase 3 输出格式中的分项）：前者是综合分档（加权聚合后），后者是单维度分级（公司数据能力这一类），不可混淆。

---

## 生态阈值与 Magic Number 登记表

> D2 口径：所有阈值/常数必须在此登记并标注依据状态。**无来源支撑的为"内部校准值·假设（待验证）"，有文献/惯例支撑的注明出处。** 禁止散落无标注常数。新增阈值先入本表，再写入使用点。
> 依据状态：文献 = 有 C0 核实文献/惯例支撑；内部 = 内部校准值（假设（待验证），随样本校准）；结构 = 结构判据（产物完整性，非业务假设）。

| 常数/公式 | 值 | 用途 | 依据状态 |
|-----------|-----|------|---------|
| 就绪度聚合权重 | 数据 0.3 / 技术基础设施 0.2 / 人才 0.15 / 治理合规 0.15 / 组织战略 0.2 | industry C1 就绪度加权均分 | 内部（框架内为经验权重，其中数据/技术权重呼应"数据特征决定技术路径"主张） |
| 就绪度分带 | A ≥3.5 / B 2.5-3.49 / C 1.5-2.49 / D <1.5 | industry 就绪度档位 | 内部 |
| 场景权重 | 业务价值 0.3 / 数据可行性 0.25 / 技术可行性 0.2 / 实施成本 0.15 / 合规风险 0.1 | industry 场景综合得分 | 内部（ROI×Feasibility 矩阵惯例方向，见 C2 注脚） |
| 场景三档 | 速赢 ≥4.0 / 核心 3.0-3.9 / 前沿 <3.0 | industry 场景分类 | 内部 |
| 同案例背书加成 | +0.3 分 | industry 知识库匹配案例 | 内部 |
| 政策/市场调节系数 | 政策鼓励 业务价值+1 / 合规红线 合规风险-1 / 市场饱和 实施成本-1 / 蓝海 业务价值+0.5 | industry Phase 3.5→4 | 内部 |
| 自动化潜力分 | 四项（输入可描述/输出可验证/参考样板/错误成本）各 0-1 × 投入系数（每天多次或每天≥1h 1 / 每周多次或每周≥2h 0.7 / 每周一次单次<2h 0.4 / 每月及以下 0.1）；纯乘积式，任何弱因子拉低整体 | efficiency 自动化诊断 | 文献（乘积式结构参照 ADR 0001 的 automation potential 变体；各档系数为内部刻度） |
| 潜力分阈值 | ≥0.5 立即改造 / 0.25-0.5 计划改造 / <0.25 观望 | efficiency 改造优先级 | 内部 |
| 场景敏感性系数 | 保守 ×0.7 / 乐观 ×1.3 | proposal 三场景校验 | 内部（±30% 为敏感性分析惯例区间） |
| proposal 结构校验阈值 | 回收期≥3 处·验证日期≥2 处·退出条件含量化 | proposal validate.sh 产物结构校验 | 结构 |
| 搜索/雷达计数阈值 | search≥1-2 / radar≥1（按 phase 要求）；lj-career 口径：场次带 `search_required=true`（命中公司特例/预测题集）时 search≥1，其余场次零强制 | 各 skill validate.sh 行为校验 | 结构 |
| 数据时效 TTL | 政策/价格 7 天 · 宏观/行业 31 天 · 案例/效果 90 天 · 年度报告 365 天 | 交付物数据过期即重搜（radar 24h 缓存口径放宽版） | 内部（发布节奏近似：月度/年度/项目周期） |
| 来源可信度 | high=≥2 独立源（T1/T2）· medium=1 个 T1/T2 · low=无源/仅 T3/有数字无 url | 知识库原子 + 交付物数字标注 | 结构 |
| 面试题序 | 10 题 = 破冰 1 + 基础 2-3 + 项目深挖 3-4 + 行为 1-2 + 反问 1 | lj-career 单场训练骨架 | 内部 |
| 主题库题量 | 每岗 15-20 题（10 题序从主题库按档位选取） | lj-career role-tracks 主题库 | 内部 |
| 追问深度分档 | 大厂追到底（3 层+，第 3 层须落数字/权衡）；中小 2 层；小微 1 层 + "你一个人能不能做" | lj-career 追问强度 | 内部 |
| 评分权重（方向档） | 大厂 40/25/20/15（深度/韧性/具体/表达）· 中小 40/30/20/10（项目真实/技术/表达/商业）· 小微 40/20/20/20（一人扛/落地/技术/学习力） | lj-career scoring.md | 内部 |
| 通用四维评分 | 结构 3 + 具体性 3 + 说服 2 + 表达 2 = X/10 | lj-career 通用评分卡 | 内部（继承旧 interview-coach rubric） |
| 全站搜数 | 492 题 / 16 章（ai-engineering-interview-questions, Apache-2.0），逐字引用需注明来源+章节 | lj-career 题库池 | 文献（外部仓库，详见 0a-licenses.md） |
| 单 Claim 追问上限 | 每 Claim 追问 ≤4（默认 3），预算先到为准 | lj-career session-contract | 内部 |
| 预测题集题量 | 15-20 题/套，题源=破绽点+JD 高频词+能力矩阵 | lj-career 预测模式 | 内部 |
| HR 开场白长度 | Boss/微信短版 80-160 字 | lj-career resume-guide | 内部 |
| 建议写法素材 | 句式素材库 bullet-phrases.md：X/Y/Z 为虚构占位，落地必须换真实口径或标【待补】 | lj-career resume-guide | 内部 |
| 不适用（NOT-SHIPPED） | 一条检查在**当前环境缺少它要读的输入**时的判定：既不算不合格，也不算通过，必须逐行点名并计入末行的不适用计数。与「跳过」的区别是：跳过是主动不跑，不适用是跑不了且说了为什么。 | v2.8.7 ADR 0002 | lj-skills/scripts/audit.py |
| 机判断言 | eval 断言的一种形状：断言自带一条可执行判据，判定结果就是那条命令的退出码。它的文本只允许描述脚本真正判的那件事，语义那一半必须拆成独立的质量断言——一条断言不许半机判半人判。 | v2.9.0 ADR 0003 | lj-skills/scripts/machine_checks.py |
| 级联判据 | 按「便宜的先跑、能定论就结掉这一格」的顺序组织判据，模型判分只处理前面没定论的残余。借的是顺序不是某个库。目的：让能机械核定的部分不再花模型的钱，也不再靠印象。 | v2.9.0 ADR 0003 | lj-skills/docs/adr/0003 |
| 行内豁免 | 把「这一项已核实不适用/已知失效」记在被豁免对象自己的那一行上（带复核日、状态码、试过哪几个客户端，理由写在该行自己的失效条件里），而不是记进全局排除清单。豁免不等于删除，也不等于降级。 | v2.9.0 | lj-skills/references/material-review.md |
| 判别力闸 | 两臂都通过的断言按失效测试处理，必须当场重写。这条对机判断言同样成立且更要紧——脚本判的绿灯自带可信外观，没人会回头查它其实两臂都过。 | v2.9.0 ADR 0003 | lj-skills/docs/adr/0003 |
| 类别继承 | 一种默认不成立的假设：某条断言在旧快照上当基线时算 `structural`，换一棵更新的基线后仍算。实际不成立——语料层与门禁模式会进交付件，基线越新，按构造不可通过越难成立。每次审计重核。 | v2.9.3 ADR 0007 | lj-skills/docs/adr/0007 |
| 行为判据 | 核定一件事靠真跑一遍看退出码与真实 stdout，不靠在工作区文本里搜关键词。文本判据会两头出错：格式化拼出的字符串搜不到就误判「没有」，常用词到处出现就误判「有」。 | v2.9.3 ADR 0007 | lj-skills/docs/adr/0007 |
