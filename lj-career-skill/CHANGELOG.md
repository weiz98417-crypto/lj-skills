# lj-career-skill 更新日志

## v2.8.3(2026-10-03)

### 门禁从"文档承诺"变成"运行时事实"

- **`scripts/gate.py`(新增)**:Python 版机械门禁,`prewrite` / `count` / `state` / `claims` 四模式。`prewrite` 在 state 或账本**落盘前**校验即将写入的正文(Write 取正文、Edit 在内存里套用 old→new 后校验),不合法就 deny 并点名缺哪个字段;显式 `state` 模式才要求 `search_required=true` 时计数 ≥1,避免把"凑计数"变成编造检索的理由。判定口径与 `validate.sh` 逐案互校(净/脏 33 例全一致);门禁自身异常一律 0 退出,坏了也不拦使用者的活。
- **frontmatter `hooks:` 块(删除)**:v2.8.1 起声明的 PreToolUse/PostToolUse 从未被执行——两个运行时都不读技能 frontmatter 的 hooks,那句"三层机械门禁"里只有脚本能力是真的、自动触发是空的。改由插件包的 `hooks/hooks.json` 承担(见套件 `lj-skills/scripts/build-plugin.py` 与 `docs/INSTALL.md`)。
- **`references/profile.md`**:检索计数累加口径改写成"装了插件才有自动闸;散装安装手工 +1,且不要为凑数空跑检索"。
- **README**:脚本清单补 `gate.py` / `print_clean.py`,eval 计数 14→16(与 `evals/evals.json` 实况对齐)。
- **实测留痕**:deny 在 `permission_mode=yolo` 下照样拦得住;缺 `boundary` 的账本写入被拦、补齐即放行;`gate.py` 曾因 `sys.stdin.read()` 走 cp936 而对含中文的载荷静默放行,已按字节读+显式 UTF-8 解修掉并补回归。证据与复现步骤见 `lj-career-skill-workspace/SESSION-CLOSEOUT.md` 第 8-10 节。
- **触发轨复跑(结掉一条挂账)**:description 改写后用原有 20 条盲测集重判,第一轮 17/20——其中 1 条是我标准答案写错(事业单位结构化面试属本技能域外分支,该由它接),另 2 条是**真实越界**:并进来的触发语把漏斗放宽,连"把简历项目翻译成英文""替我给 HR 写封问未通过原因的邮件"都被接走。已在 description 补边界(明确不做翻译、代写 HR 沟通、招聘方出题),并重跑验证。

## v2.8.2(2026-09-07)

### 变更:菜单收敛

- **旧名别名命令删除**:v2.8.1 保留的 `/lj-interview` 兼容别名实测使 `/` 菜单出现三重复入口(命令/别名/技能条目),按 v2.6 删 `/prep /coach` 同惯例删除——入口形态 = `/lj-career` 命令 + `/lj-career-skill` 技能条目(同套件其他家族);触发词去旧名,CONTEXT 决策项更新

## v2.8.1(2026-09-07)

### 架构深挖四件套(接缝接通 / 口径统一 / 机械门禁 / 改名归位)

1. **改名归位**:目录名 `lj-interview-skill` → `lj-career-skill`(v2.7 记账"物理改名因进程锁定顺延"执行落地);frontmatter、hook 路径、plugin.json、state 协议(`state-interview.json` → `state-career.json`)、`Skill()` 路由、glossary 出处、命令文件同步;`/lj-interview` 保留兼容别名(历史档案条目保留旧名)
2. **题库接缝接通**:删除悬空引用 `role-mapping.md`(岗位类判定唯一权威 = `entrance.md`);SKILL.md 面试环 B 入场新增"加载题库"步——按判定读 `references/role-tracks/<岗>.md` 五选一,传统研发兜底读 `references/tech-questions.md`;出题必须从题库选,不即兴编题
3. **术语单一权威化**:以 `lj-skills/docs/glossary.md` 为唯一定义表(CONTEXT 只记决策经过+指针);清四漂移——小微规模统一 ≤100 人(边界:≤100 但 B 轮以上/稳定盈利→中小)、复练题型统一 5 型(补"证据题")、强动词词表并集入 `claims.md` 唯一权威、样例 B(30-100 人稳盈非创业)按边界规则归中小
4. **机械门禁三层**:`scripts/check-refs.sh`(加载表↔references 互证,断链即败);`evals.json` 加 `coverage` 映射 + eval 10→14 条(补 make/predict/retry/scenario 覆盖率),validate.sh 断言"每流程 ≥1 eval";搜索计数落地(pretool 写 `tool_call_counts.search`,命中公司特例/预测题集场次 `search_required=true` 时 search≥1——对齐套件契约,旧"只 echo 不落地"纠正)
5. **legacy 归档**:旧 interview-coach 单环资产 13 件(11 个 references + 2 个 PLAN)→ `_archive/lj-career-legacy/`;技术栈兜底 `tech-questions.md` 保留并接入;旧库存内容已被 role-tracks/scoring/retro/entrance 吸收,不再双维护
6. **附录修复**:retry.md `parial` typo、`current_phase` 枚举对齐四模式、claims 分支补 `.skill` 字段检查、README eval 计数 9→14、0a-licenses 记账说明、套件 eval 介绍句补 lj-career

## v2.8.0(2026-09-04)

### 升级:简历环增加"建议写法素材层"

新增 `references/bullet-phrases.md`(AI 岗句式素材库),简历环指导/优化环节从此"给框架也给句子":

- **万能句式**:STAR 压缩成 1-3 句的骨架(场景+规模 → 目标指标 → 方案+技术名 → 你的动作 → 量化对比)+ 深浅对照
- **量化指标词表**:性能/质量/规模/效率成本/稳定性 五类可写数字 + 无线上数据的诚实写法
- **项目句模板**:按 5 岗位类(AI 应用 / 产品运营设计 / 方案售前 / 数据 / 研发兜底)的母句
- **七大模块句库**:Agent 编排 / RAG / 记忆 / 工具系统 / 模型路由容错 / ETL / 全链路追踪,共 30+ 条可改数字
- **技术栈写法**:Python/Java/Go 分组模板 + 一句话技术栈 + 多语言边界句 + 小白诚实备注行
- **常见问题诊断**:太笼统/无量化/技术栈罗列/像说明文档 等 6 组 修改前→修改后
- **三类背景策略**:应届 / 1-3 年 / 转行 + 投递前三问自检
- 红线:素材中 `X/Y/Z` 为虚构占位,建议写法一律换学员真实口径或标【待补】,数字以账本为准(三条诚实路径不变)

**接入**:SKILL 简历环 guide 行 + resume-guide 新增"建议写法素材层"一节;evals 6→10 条(id 10 校验"给句子不给空话+不虚构占位")。

### 变更记录

- 2026-09-04:v2.8.0 句式素材库上线;v2.7.0 求职一条龙;`/lj-career` 新命令,`/lj-interview` 保留。

## v2.7.0(2026-09-04)

### 升级:面试教练 → 求职一条龙(简历环 + 面试环)

参照开源简历/面试方法论(以本地语体重写;方法与结构仅借鉴,内容全部落地为 lj 语体),单技能扩展,目录名保持不变(物理锁定顺延),语义升级为"求职教练"。

- **简历环 A(新增)**:evidence 证据还原(九段链,个人/AI/团队动作分开,教学反注水)→ guide 简历指导(五段式改写+强动词审计+HR 开场白)→ make 简历制作(**大厂极简 18 套模板库**,内联自包含,零依赖后备模板 + Print QA)→ polish 简历优化(强主张审计,只给三条诚实路径:补事实/补知识/降表述)
- **主张—证据账本(新增)**:`~/.lj-skills/state-claims.json` 贯通两环——简历环审计强主张、面试环从 `interview_details`/`boundary` 生成追问;状态机 已确认/待确认/已过期/不采用 + 教师核实(教师侧翻状态)
- **面试环 B(增强)**:
  - 面试契约 `session-contract.md`:训练档(即时点评)/ 全真档(deferred 零点评)一键切换,提示仅应求,单 Claim 追问上限
  - 预测题集(原整卷升级):题源=破绽点+JD 高频词+能力矩阵,每题标 来源/考察意图/应覆盖事实/下一层追问
  - 弱项复练 `retry.md`:档案新增 `retry_queue`,下次进场优先出 变体/反事实/故障/压缩 题,不机械重问
  - 场景题指南 `scenario-interviews.md`:业务结果→最小范围→失败处理→评测→验收门禁 + 两周 Demo 检查表,AI 应用/方案岗深挖
- **工程**:plugin.json v2.7.0(+`/lj-career` 别名);evals 6→9 条;validate.sh 增加 `claims` 校验模式
- **不变**:方向档三档/公司特例/五类题库/破绽点清单/四象限复盘/跨场次档案/教师侧翼;不做投递策略与 offer 谈判

### 变更记录

- 2026-09-04:v2.7.0 求职一条龙;`/lj-career` 新命令,`/lj-interview` 保留。

## v2.0.1(2026-08-24)

### 重构:教师中控 → 学员自助

原 lj-msdy(教师中控:菜单 A-J 调度 proposal-reviewer / interview-coach / case-library)重构为单 skill 学员自助拟真对话面试教练。

- **一拳定位**:学员给 JD+简历(+可选公司名)→ 一问一诊(方向档+岗位类)→ 匹配度报告+破绽点清单(=必考题)→ 拟真对话训练(逐题点评+分层追问)→ 四象限复盘+跨场次档案
- **十项决策落地** 见 CONTEXT.md:学员自助 / 只做面试环 / 三档+公司特例 / 五类岗位+通用兜底 / 拟真对话为主+整卷可选 / 一问一诊 / 文本+语音扩展点 / 侧翼待命 / 单 skill 化 / 单场复盘+跨场档案
- **references 全套**:direction-profiles(三档画像)/ company-profiles(字节·阿里·腾讯·美团·百度+中小样例)/ entrance / scoring(四维+分型+方向权重)/ retro(四象限+追问死亡记录)/ profile(state 协议)+ role-tracks 五类题库(10 题序+15-20 题+追问链)
- **题源**:ai-engineering-interview-questions(Apache-2.0,492 题全量蒸馏,参考答案为外部链接不搬运)+ 旧 interview-coach 13 资产全保留并入 + 自建补位(产品/方案/数据岗)
- **生态并入**:lj-skills 路由表 / `/lj-interview` 快捷命令(替代旧 /prep /coach)/ glossary 术语+阈值 D2 登记 / git 跟踪 / README 图表化
- **行为校验**:evals.json 6 条(方向选择题/字节特例/小微一人扛/跳过换题/复盘档案/方案岗侧翼)+ validate.sh(state 协议:存在性/schema/必填字段)+ hooks 同款注册
- **合规**:素材许可全部核实(0a-licenses.md);APACHE-2.0 来源标注;交付包零未许可内容;学员档案只存训练数据不存身份

### 变更记录

- 2026-08-24:lj-msdy → lj-interview-skill(目录改名);旧 /prep /coach 命令删除,由 /lj-interview 替代;plugin.json v2.0.1
