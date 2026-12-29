# AI 算法岗(role-track)题库草稿

来源:ai-engineering-interview-questions(Apache-2.0)+ 蒸馏加工 2026-08-24

- 主池:LLM Fundamentals / Fine-Tuning / Vector DBs / Multimodal / Evaluation / Safety(红线)/ Coding(手写),另取 Must Know、Behavioral(主池)。
- 结构:部分一 10 题序(面试主流程);部分二主题库 20 题(备选/加面);部分三追问深度分档规则。
- 题目均为素材池逐字引用(标注章节);仅反问件与算法岗特有手写题标注 [自建]。
- 追问链层级约定:①=知识下沉,②=真实场景矛盾,③=大厂档特有(极限条件/权衡)。深度按部分三档位裁剪。

---

## 部分一:10 题序(破冰 1 + 基础 3 + 项目深挖 4 + 行为 1 + 反问 1)

### Q1(破冰) What is AI Engineering, and how does it differ from Machine Learning Engineering?(来源:Behavioral)
**考察点**:能否讲清「算法岗」与 MLE/应用开发的分界——LLM 工程的重心在上下文、评测与护栏,而不只是模型训练。
**追问链**: Q→追问1(知识下沉):你参与的项目里哪些环节属 AI Engineering(提示/评测/编排)、哪些属传统 ML(特征+分类器),判断依据是什么?→追问2(真实场景矛盾):业务方说"这个需求上个 XGBoost 就行",你还坚持上 LLM 吗,边界怎么定?→追问3(大厂档特有:极限条件/权衡):GPU 管够但标注贫瘠的环境里,你的第一步投入选数据、评测还是基建?为什么?

### Q2(基础) What is a Large Language Model (LLM), and how does it work?(来源:LLM Fundamentals)
**考察点**:能否在最短闭环内讲清 tokenization→Transformer→自回归逐词生成的全链路。
**追问链**: Q→追问1(知识下沉):预训练目标具体是什么(下一 token 的 cross-entropy),loss 的数学形式与梯度反传路径?→追问2(真实场景矛盾):模型遇到词表外领域新词、术语被分词切碎的词,生成劣化的机理是什么,怎么修?→追问3(大厂档特有):为什么首 token 慢而后续 token 快?batch=1000 的 decode,瓶颈在 attention、softmax 还是访存?

### Q3(基础) What is self-attention, and how does it work in Transformers?(来源:LLM Fundamentals)
**考察点**:QKV 投影、缩放点积、softmax、加权求和的计算图能否手推。
**追问链**: Q→追问1(知识下沉):为什么除以 √dk?dk 变大不缩放,softmax 会退化到什么状态(梯度消失/数值不稳定)?→追问2(真实场景矛盾):你的项目长文档输入 O(n²) 显存爆了,不换模型怎么处理(分块/滑动窗口/重排)?→追问3(大厂档特有):causal mask 下注意力要显存/计算量多少;Flash Attention 如何同时省显存与控制访存;训练 128K 序列的显存预算怎么估?

### Q4(基础) What is KV cache, and how does it speed up inference?(来源:LLM Fundamentals)
**考察点**:prefill/decode 两阶段、KV 缓存的对象与形状、加速原理与显存代价。
**追问链**: Q→追问1(知识下沉):decode 阶段每层每头缓存的张量形状;RoPE 与 KV cache 配合时先旋转再缓存,为什么?→追问2(真实场景矛盾):长上下文时 KV 显存失控,你用哪几招(窗口化/KV 量化/Paged Attention),实际省多少?→追问3(大厂档特有):GQA/MQA 把 KV 压缩到 1/8 后,TTFT 与吞吐各变多少;16K 上下文 70B 模型的 KV 预算怎么算?

### Q5(项目深挖) Your fine-tuned LLM forgot its general capabilities after domain-specific fine-tuning. How do you fix catastrophic forgetting?(来源:Fine-Tuning)
**考察点**:遗忘成因与对策(数据混合、冻结、低秩、replay),能否给出可落地配方。
**追问链**: Q→追问1(知识下沉):为什么全参微调比 LoRA 更容易遗忘,低秩约束如何限制参数漂移空间?→追问2(真实场景矛盾):客户下季度还要用同一模型继续微调 v2,遗忘持续累积怎么控制,历史数据怎么编排?→追问3(大厂档特有):通用/领域数据按什么比例混合,用什么评测集证明"通用能力没掉",遗忘红线定在哪个点?

### Q6(项目深挖) How do you fine-tune an embedding model for a specific domain?(来源:Vector DBs)
**考察点**:训练目标(对比学习)、正负样本与难负例构造、域内离线评测。
**追问链**: Q→追问1(知识下沉):InfoNCE 损失函数与 batch 内负采样;hard negative 从哪来(检索 top-k 伪负例/挖矿)?→追问2(真实场景矛盾):旧向量已入库千万级,新模型维度与分布全变,线上怎么平滑迁移(双索引/分批重嵌入/回滚点)?→追问3(大厂档特有):embedding 漂移监控体系——离线召回评测集、线上指标回流、灰度放量与自动回滚怎么设计?

### Q7(项目深挖) What is LLM-as-a-judge evaluation, and what are its limitations?(来源:Evaluation)
**考察点**:判官模型打分机制,以及位置偏差、自我偏好、长度偏差等缺陷与人工评测的配合。
**追问链**: Q→追问1(知识下沉):G-Eval 的 rubric+CoT 打分与直接 judge 的差别;哪些任务该换 BERTScore/ROUGE?→追问2(真实场景矛盾):判官与人工一致性只有 60%,这个数能进发布门禁吗,你怎么校准?→追问3(大厂档特有):持续评测流水线怎么搭(回归集、线上抽检、judge 模型换代管理),机器与人工评测的成本如何分配?

### Q8(项目深挖) Your VLM answers single-image questions but fails on multi-page documents. How do you fix it?(来源:Multimodal)
**考察点**:VLM 图像编码与文档理解限制、多页 PDF 的切图+位置信息+检索修补方案。
**追问链**: Q→追问1(知识下沉):VLM 如何把图变 token(patches/图像塔/投影层),CLIP 式对比模型与生成式 VLM 的差异?→追问2(真实场景矛盾):答案跨页、页码/坐标信息丢失,检索+裁剪能修到什么程度,什么情况必须重训/换模型?→追问3(大厂档特有):多模态评测如何抓到"只看文本不看图"的偷懒模型(诚实性/反文本偏见测试),跨模态对抗输入怎么测?

### Q9(行为) Describe a time when you had to choose between model accuracy and latency. How did you make the decision?(来源:Behavioral)
**考察点**:延迟/精度权衡的决策链完整度,与业务口径(谁能拍板)意识。
**追问链**: Q→追问1(知识下沉):那次差了多少点,用什么手段找回来(蒸馏/量化/缓存/Top-k 截断)?→追问2(真实场景矛盾):业务说"两个都要",你给出什么分期方案与风险说明?→追问3(大厂档特有):延迟预算按什么分位值定,尾延迟与吞吐冲突时的排队/优先级策略,谁拍板?

### Q10(反问)[自建] 反问 1:关于评测与训练基础设施的两问
**考察点**:反问质量暴露候选人最关心什么——算法岗应问评测/数据/算力与模型演进节奏,而非虚泛问题。
**追问链**: Q→追问1(知识下沉):"现有评测集与回归流水线谁维护、规模多大、badcase 怎么回流"?→追问2(真实场景矛盾):"最近一次换 base model 是什么时候,升级时数据与对齐方案怎么迁移"?→追问3(大厂档特有):"我入职第一年的目标和考核口径是什么,算法迭代与工程上线如何分工"?

(注:Q10 为流程结构件,素材池无对应题目,故标注 [自建];可替换为候选人拟定向面试官提的任何真实疑问。)

---

## 部分二:主题库 20 题(按主题分节)

> 取材规则:主体为素材池真实题目(标注章节);手写代码与算法岗特有题标注 [自建]。LLM Fundamentals 中未单列的 √dk 缩放、MoE、位置编码、温度/Top-p 采样、Cross-Entropy、模型蒸馏等高频单点题,已作为上述问题的追问链素材收录;若面试官单独点题,按对应追问层作答。Safety 为红线层,已在 Q9 行为题与 EV-3 中挂钩(偏误输出、幻觉),不单列。

### Transformer 核心(TR,4 题)

#### TR-1 What are the key components of the Transformer architecture?(来源:LLM Fundamentals)
**考察点**:embedding、多头注意力、FFN、LayerNorm、残差、位置编码全栈组件,能否讲清每一层"干嘛用的"。
**追问链**: Q→①(知识下沉):LayerNorm 与 RMSNorm 的公式差异,为何 RMSNorm 收敛更快、更省显存?→②(真实场景矛盾):为什么 GPT 系选 decoder-only 而不是 encoder-decoder,做文本分类你的选择是什么?→③(大厂档特有):pre-norm 与 post-norm 在深层堆叠下的稳定性差异,千亿模型归一化位置怎么定?

#### TR-2 What is Grouped-Query Attention (GQA), and how does it differ from Multi-Head Attention (MHA)?(来源:LLM Fundamentals)
**考察点**:KV 头分组压缩原理、显存/带宽节省,为何长上下文与高吞吐场景收益大。
**追问链**: Q→①(知识下沉):MHA→GQA→MQA 的 KV 显存各自缩到多少,精度典型损失多少?→②(真实场景矛盾):权重已训练完、线上显存吃紧,转 GQA 可行吗(需重训/热插拔的成本)?→③(大厂档特有):GQA 与 KV cache 量化、Paged Attention 三者叠用,单卡显存预算如何估算?

#### TR-3 How does Rotary Position Embedding (RoPE) work, and why is it preferred over learned positional embeddings?(来源:LLM Fundamentals)
**考察点**:旋转矩阵注入相对位置、外推性差;与绝对/学习式位置编码的取舍。
**追问链**: Q→①(知识下沉):为什么旋转矩阵只改变 QK 点积的相对角度;RoPE、ALiBi、学习式编码的外推表现对比?→②(真实场景矛盾):训练长度 4K、上线要 128K,外推失效怎么修(NTK-aware/线性插值/加长训练)?→③(大厂档特有):长上下文训练数据配比与位置编码版本迁移路线怎么规划,兼容旧 checkpoint 吗?

#### TR-4 What is Flash Attention?(来源:LLM Fundamentals)
**考察点**:IO 感知、分块 tiling、online softmax,显存从 O(n²) 降到 O(n) 的机理。
**追问链**: Q→①(知识下沉):online softmax 为什么能免二次前向,和经典 softmax 数值等价吗?→②(真实场景矛盾):Flash Attention 2/3 在长上下文推理与训练中的实际加速比,什么数据形状下失效?→③(大厂档特有):与序列并行、MoE、张量并行的显存/通信取舍,端到端 serving 方案里 Flash Attention 处于哪层?

### 训练与微调(FT,4 题)

#### FT-1 What is LoRA (Low-Rank Adaptation), and how does it work?(来源:Fine-Tuning)
**考察点**:低秩近似原理、r/alpha 与可训练参数占比、训练/合并成本。
**追问链**: Q→①(知识下沉):注入矩阵初始化为 0 的原因;LoRA、Prefix Tuning、Adapter 的参数量与行为差异?→②(真实场景矛盾):多业务共享一个 base、多版本 LoRA 并存,线上是动态 swap 还是合并,怎么管理?→③(大厂档特有):SFT+RLHF 全链路上 LoRA 排布,精度、显存与迭代速度的取舍怎么定?

#### FT-2 What is QLoRA, and how does it enable fine-tuning on consumer hardware?(来源:Fine-Tuning)
**考察点**:NF4 量化、双重量化、paged optimizer,量化传给 BF16 计算图时在何处反量化。
**追问链**: Q→①(知识下沉):4bit 权重如何被反量化参与 BF16 运算,信息损失在哪一步?→②(真实场景矛盾):单卡 24GB 实际能训多大的 LoRA,训练时长与稳定性(NaN/梯度)经验?→③(大厂档特有):QLoRA 与全精度 LoRA 的效果差,什么时候宁可租卡全精度?

#### FT-3 What is RLHF (Reinforcement Learning from Human Feedback), and how is it used to align LLMs?(来源:Fine-Tuning)
**考察点**:reward model+PPO 三阶段,理解 DPO/GRPO 为何取代/简化它。
**追问链**: Q→①(知识下沉):PPO 的 advantage 怎么算、GRPO 去掉 critic 的动机;DPO 的隐式奖励推导?→②(真实场景矛盾):偏好标注一致性低、标注者互相打架(见 Fine-Tuning 章 "Your RLHF preference data has low annotator agreement"),数据怎么清洗?→③(大厂档特有):对齐税与奖励黑客(见 LLM Fundamentals 章 "alignment tax""reward hacking")——安全提升带来能力回退,离线+在线评测怎么盯?

#### FT-4 What is catastrophic forgetting, and how do you prevent it during fine-tuning?(来源:Fine-Tuning)
**考察点**:遗忘成因(参数漂移/数据覆盖),对策(混合比例、冻结、replay、EPOCH 控制)。
**追问链**: Q→①(知识下沉):SFT 阶段遗忘与对齐阶段遗忘的机制差异,低秩训练为什么更稳?→②(真实场景矛盾):客户连续多期微调、业务数据越增越偏,历史通用数据要不要回灌,有没有上限?→③(大厂档特有):通用/领域配比如何搜索(如 1:1 到 1:100),用什么回归评测集定义"通用不回退",指标门禁怎么设?

### 向量与嵌入(VE,3 题)

#### VE-1 Explain cosine similarity, dot product, and Euclidean distance for vector search.(来源:Vector DBs)
**考察点**:三种度量与归一化、embedding 归一化训练惯例、对 ANN 索引参数的影响。
**追问链**: Q→①(知识下沉):向量未归一化时 cosine 与 dot 的结果排序一致吗;距离度量选错对检索的影响?→②(真实场景矛盾):高维向量分数普遍接近(距离饱和),相关性排序失真怎么调(重排/校准)?→③(大厂档特有):归一化后 INT8 量化内积与 top-k 召回损失怎么定量评估?

#### VE-2 How does Approximate Nearest Neighbor (ANN) search work?(来源:Vector DBs)
**考察点**:HNSW/IVF 原理、recall-latency 权衡、构建与查询参数。
**追问链**: Q→①(知识下沉):HNSW 为何既能建图又能多尺度跳层,IVF 的 nlist/probe 与召回关系?→②(真实场景矛盾):数据日增百万、频繁更新,增量插入与索引重建策略,删除怎么处理?→③(大厂档特有):十亿级向量的内存成本与分片、压缩方案,量化召回损失与吞吐预算怎么权衡?

#### VE-3 How do you handle embedding drift when the embedding model is updated?(来源:Vector DBs)
**考察点**:模型换代引发的分布漂移、维度不匹配、回滚与灰度机制。
**追问链**: Q→①(知识下沉):新旧模型分布的漂移在检索指标上如何归因(向量空间不对齐、重排序?);→②(真实场景矛盾):旧向量全量重嵌入成本不可行,双索引并行、按批次迁移的可行路径?→③(大厂档特有):漂移监控(线上 recall 采样、badcase 回流)与自动回滚阈值,灰度放量比例怎么定?

### 评测(EV,3 题)

#### EV-1 Explain BLEU, ROUGE, and BERTScore. When would you use each?(来源:Evaluation)
**考察点**:n-gram 匹配与语义相似的区别,翻译/摘要/通用生成的适用域。
**追问链**: Q→①(知识下沉):BERTScore 的 F1/Recall 取法对语义召回评价的意义;ROUGE-L 对摘要的优势?→②(真实场景矛盾):生成任务上这些指标与人类感知明显不一致,业务验收用哪层指标守门?→③(大厂档特有):BLEU/ROUGE、语言模型 judge、人工标注的分层使用,谁做回归门禁、谁做抽查,迭代成本怎么配?

#### EV-2 What are benchmark suites (MMLU, HumanEval, GSM8K), and how do you interpret them?(来源:Evaluation)
**考察点**:能力域划分(知识/代码/数学推理)、数据污染与分数解释、业务外推注意。
**追问链**: Q→①(知识下沉):MMLU 测什么、HumanEval 通过率和 pass@1 怎么算、GSM8K 的效果上限受制于什么?→②(真实场景矛盾):bench 领先但业务翻车,常见原因(分布不匹配、污染、分数虚高)怎么排查?→③(大厂档特有):公开 bench 与自建业务评测集的线上配比,持续评测流水线与新版模型准入机制怎么设计?

#### EV-3 How do you detect and measure hallucinations in LLM outputs?(来源:Evaluation)
**考察点**:幻觉定义(忠实度/事实性)、检测手段(NLI、引用核验、judge、人工)、量化指标。
**追问链**: Q→①(知识下沉):QA 与摘要的幻觉检测分别怎么做(蕴含/事实三元组/引用覆盖),指标怎么算?→②(真实场景矛盾):检测召回不足但业务必须上线,护栏怎么设(引用+置信度+低风险降级),误伤率接受多少?→③(大厂档特有):与 Safety 红线联动——幻觉事件的止损、重试、告警、审计链路怎么跑,责任归属怎么定?

### 多模态(MM,2 题)

#### MM-1 How does CLIP work, and why is it important for multi-modal AI?(来源:Multimodal)
**考察点**:图文对比预训练、InfoNCE/对称 cross-entropy、零样本能力与嵌入空间对齐。
**追问链**: Q→①(知识下沉):CLIP 的 loss 怎么构造正负样本,双塔与单塔(fusion)预训练差异?→②(真实场景矛盾):细粒度需求(车灯型号/商标)CLIP 检索失败,难负例与改进族(SigLIP/ImageBind)怎么选?→③(大厂档特有):多模态 embedding 是否与文本共用向量库,跨模态检索与评测指标(Recall@k、R-Precision)怎么定?

#### MM-2 Explain Multimodal Fusion Techniques: Early Fusion vs Late Fusion.(来源:Multimodal)
**考察点**:融合时机与实现(tok 级拼接 vs 表示级),代表架构与训练成本。
**追问链**: Q→①(知识下沉):LLaVA/CLIP 类 VLM 的投影层属于哪种融合;音频/视频拼接的 token 预算?→②(真实场景矛盾):多路输入+token 超限,抽取哪帧、留给文本多少,依据什么(重要性/时延)?→③(大厂档特有):视频理解中帧级/片段级/全局级融合的粒度选择与训练成本,端到端评测怎么设计?

### 手写代码(CC,2 题)

#### CC-1 Implement cosine similarity, dot product, and Euclidean distance functions from scratch.(来源:Coding)
**考察点**:向量化实现、归一化对排序的影响、大批量计算的数值技巧。
**追问链**: Q→①(知识下沉):未归一化输入下 cos 与 dot 结果是否同序;平方和溢出怎么防(先归一化/标度)?→②(真实场景矛盾):百万级向量内存放不下,分批矩阵块(逐块归一化)怎么组织,复杂度多少?→③(大厂档特有):何时必须精确 top-k、何时改用 HNSW/IVF 有损检索,召回率与延迟的权衡怎么量化?

#### CC-2 [自建] 用 NumPy 实现单头 self-attention 前向:QKV 投影→缩放点积→掩码→softmax→加权求和
**考察点**:算法岗特有手写题——注意力公式、矩阵广播、因果掩码与数值稳定,10 分钟内完成。
**追问链**: Q→(知识下沉):先 mask 后 softmax 与先 softmax 后 mask 的区别;负无穷与数值安全的处理(减最大值)?→②(真实场景矛盾):改成增量 decode(复用 KV)后,你的实现哪部分要变成"取 KV 再拼",复杂度变多少?→③(大厂档特有):要 Flash Attention 化,分块后 online softmax 和 Max 怎么增量维护,与你的完整实现怎么验证一致?

(注:手写代码节取 1 道素材池题(CC-1)+ 1 道算法岗特有自建题;Coding 章另有 chunking、streaming、retry、re-ranker、function calling handler、"Build a simple vector similarity search from scratch" 等题可按岗替换。)

### 行为(BH,2 题)

#### BH-1 How do you decide whether a problem needs AI or a traditional software solution?(来源:Behavioral)
**考察点**:决策框架——数据规模、错误成本、确定性、可维护性、ROI。
**追问链**: Q→①(知识下沉):判定要素排序:规则/检索兜底行不行、误判成本多高、可解释性需求?→②(真实场景矛盾):老板点名要上 LLM,但数据显示规则更稳更便宜,你怎么办?→③(大厂档特有):AI 方案的技术债、合规风险与治理成本如何进入决策模型,谁对结果负责?

#### BH-2 How do you balance innovation with reliability in AI systems?(来源:Behavioral)
**考察点**:工程机制意识——灰度、回滚、评测回归、风险预算。
**追问链**: Q→①(知识下沉):可靠性抓手有哪些(离线回归、影子流量、灰度、fallback 链)?→②(真实场景矛盾):新模型 15% 指标提升但延迟翻倍、成本+40%,排期与上线口径怎么谈?→③(大厂档特有):组织机制——创新实验与生产系统隔离、SLA 责任与架构评审的权责划分,你经历过什么?

---

## 部分三:追问深度分档规则(面试官执行口径)

1. **大厂档(追到底)**:每道核心题按「①知识下沉→②真实场景矛盾→③极限条件/权衡」追满 3 层,第 3 层必须落到数字(显存、时延、召回差多少)与取舍理由,追到答不出来为止,答不出的层就是定薪锚点。
2. **中小档(追 2 层)**:只追到 ①②——以「知识下沉」验证真懂,以「场景矛盾」验证落地,不碰架构级与大规模算力权衡;答不上就换下一题,避免整场冷场扣分。
3. **小微档(追到"你一个人能不能做")**:忽略 ③,把 ② 改造成「从数据、训练到部署上线,你一个人能不能独立扛下来,卡壳时谁来兜底」;技术深度点到为止,独立性与兜底方案作为一票评估项。


---

## 部分四：2026 Q4 补盲题（suite-owned 自建，日期 2026-12-29）

### Q29 [自建] 在基于可验证奖励的后训练（如 RLVR/GRPO）中，如何防止奖励作弊与评测集污染？
**考察点**: 后训练验证器设计与防污染纪律
**追问链**: 追问1：当规则验证器存在漏洞时，模型最容易钻哪类空子？怎么用反向对抗样本压测？ → 追问2：如何做严格的数据去重与时间切片隔离，证明涨分不是背住了测试集？ → 追问3：如果验证器能打分但和真实用户体验背离，你怎么引入人工抽检校准？

### Q30 [自建] 推理模型做 FP8/AWQ 量化部署后，如果长文本或工具调用准确率回退，怎么定位与补救？
**考察点**: 量化精度回退排查与混合精度策略
**追问链**: 追问1：如何设计对比评测区分是短对话退化、长上下文退化还是 JSON 参数格式崩坏？ → 追问2：哪些敏感层（如注意力/输出层/路由门控）更适合保持高精度或用校准集重标定？ → 追问3：吞吐提升和精度损失怎么换算成业务可接受的上线门禁阈值？
