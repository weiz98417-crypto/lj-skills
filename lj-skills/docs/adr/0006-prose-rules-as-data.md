# ADR 0006 · 措辞规则进数据，但只进能精确表达的那三条

状态：accepted（2026-10-14，v2.9.0）
相关：`lj-skills/scripts/prose_lint.py`、`lj-skills/references/prose-rules.json`、
`lj-career-skill-workspace/plant_prose_violations.py`（植入电池）、ADR 0002（不适用与不合格要分档）

## 背景

四条措辞规则（不写标签式与自夸式括号、术语保留但首处解释、不自造行话、人称对着执行者说）一直只存在于
对话记忆里。这一轮我自己就飘过三次：同一处「学员」口径被指出三轮、`（…最强）`这类括号反复出现、
一个新写的段落里冒出「抓手」这种官话。靠自觉的规则在长会话里必然漂，而漂了没人报警。

## 决策

1. **规则进数据，判法只有两种。** 清单写在 `lj-skills/references/prose-rules.json`，`prose_lint.py`
   只认 `literal`（字面串）与 `regex`（正则）两种 `kind`，且 `kind` 决定读哪一份清单——混着写会出现
   「标着 literal 却带着从不编译的正则」这种暗坑。规则文件过四道契约：键白名单、`schema` 版本比对、
   每条规则必须带 `why`、清单不许为空（空清单的规则等于空转）。正则编不过直接拒绝加载，不静默少判。
2. **第一版只做三条：自夸式括号、人称错位、自造行话。** 「术语首现要解释」不做成闸——什么算术语、
   什么算解释都要人判，写成机器判据只会逼人往句子里塞一句假解释。这条与「闸不能逼模型编造事实」
   是同一条底线。
3. **引语与素材层不进检查范围。** `workflow-ai-samples.md`、`cases-official-samples.md`、
   `scenario-library.md`、`real-interviews/`、`role-tracks/`、`user-knowledge-base/` 全部排除：
   那些文本被逐字回指闸锁着，改一个字就断掉证据链；而且里面出现的「学员答疑」「学员完课率」是行业
   内容，不是本文的执行者。排除是显式写在 `scope.exclude` 里的，电池里有一格专门证明它真的挡着。
4. **清单只列点名过的具体串，不列词族。** 实测：把「括号里出现评价词」写成词族正则，在 63 份被检文件里
   打中 39 处，其中 3 处是提前替读者下判断（`（终端AI编程最强）`、`（效果最好）`、标题里的
   `最简单（30分钟）`），另外 36 处带的是真实信息——口径限定（「搜索起点，非推荐清单」）、模板占位
   （`{一句话定义}`）、领域术语（`（最高限价）`）、优先级说明（「最小可用/推荐/完整」）。
   92% 误判率的闸等于教人忽略它，所以规则宁可窄：它拦的是「这个形状已经纠正过，不许再回来」。
   其中两处属于判断而非事实，记在这里供复核：`lj-skills/SKILL.md` 入口表标题的 `（推荐）` 与
   `proposal-templates.md` 里的 `（不做什么比做什么更重要）`。本次判为保留——它们在给路线，
   不在夸质量；若使用者认为该去掉，就改掉文本再把串加进清单，别让清单与文本互相装看不见。

## 后果

- 这一行红了只有一种解释：清单里点过名的形状回来了。修法是改文本，不是把规则删掉——删规则等于
  承认纠正没发生。
- 加一条新口径是改数据（一行 JSON），不用动代码；改判法（新增 `kind`）才动代码，并要同时补自检夹具。
- 被检文本里已经清掉的四处（`（终端AI编程最强）`、`（效果最好）`、`#### 方案B1：最简单（30分钟）`
  这一族的估时上标题、以及一段新写文本里的「抓手」）都进了清单当回归锚点。
- 电池 `plant_prose_violations.py` 用真规则文件在临时小树里植入三处坏样本，要求三条各自被自己的规则
  抓到（`killed=3/3 survived=0`），且干净样本零命中、排除层零命中。它挂在 `audit.py --deep`。

## 验收

```
python lj-skills/scripts/prose_lint.py --selfcheck          # 15 格夹具，misses=0
python lj-skills/scripts/prose_lint.py --report <out.txt>   # files=63 rules=3 hits=0，退出码 0
python lj-career-skill-workspace/plant_prose_violations.py  # CONTROL rc=0，三条全杀
python lj-skills/scripts/audit.py --quick                   # 多两行：措辞规则自检 + 措辞规则普查
```
