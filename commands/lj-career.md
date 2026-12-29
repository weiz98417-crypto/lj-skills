---
description: 求职自助教练入口（简历 + 面试一条龙）
---

# lj-career — 求职自助教练入口（简历 + 面试一条龙）

用法：`/lj-career`，后面直接跟材料；也可以不带命令，直接说"帮我准备面试""还有 4 天要面试""帮我把这段经历写成简历"。

这个文件只是入口，真正干活的是技能 `lj-career-skill`。命令的作用是把你的材料一次性交齐，并按下面这条链路走：

1. 你给：① 目标 JD（文本或文件）② 你的简历（没有就给一段项目/经历描述）③ 目标公司名（可选）。
2. 判路线：只给简历走简历环，只给 JD 走面试环，两个都给先补事实基线再训练。
3. 简历环：证据还原（分清你做的、团队做的、AI 做的）→ 指导（五段式改写 + 强主张审计）→ 制作（模板副本 + 打印检查）→ 优化（只给三条诚实路径：补事实、补知识、降表述）。
4. 面试环：一问一诊定方向档与岗位类 → 匹配度报告 + 破绽点清单（破绽点就是必考题）→ 拟真对话训练（即时点评 / 全真模拟零点评 / 预测题集 / 弱项复练）→ 四象限复盘 + 复练队列 + 跨场次档案。
5. 全程共读一份主张—证据账本（`~/.lj-skills/state-claims.json`）：简历上写的每个强主张，面试时会被从哪里追问。

细节见技能 `SKILL.md`。方案岗评审参照、真题库注入、外部核实都是侧翼，只在对应场景按需唤起，不作为入口。确定性工作台命令见 `lj-career-skill/scripts/career_cli.py`（`jd-audit`、`scan-project`、`benchmark-numbers`、`tailor-resume`、`render-resume`、`import-handoff`、`render-portfolio`、`render-battlecard`），终稿用 `resume_qa.py --profile compact-1p|deep-2p|dossier --jd <JD> --record-lessons` 做 Print + ATS 联合验收，跨项目避坑经验通过 `gate.py lessons` 管理，复练优先级由 `retry_scheduler.py --record-lessons` 计算。
