# lj-efficiency-skill — 提效诊断与自动化交付

感觉每天工作很忙、重复劳动很多，但说不清哪个环节最值得交给 AI、也不想看一堆空泛建议再自己从零搭时用它。

## 适合什么情况

- 个人或团队每天重复写材料、整理表格、筛选信息、回消息，耗时高
- 不确定该买现成 SaaS 工具，还是自己搭工作流或写小脚本
- 希望直接拿到能导入平台或本机运行的现成工具包，而不是只拿一份建议书

## 能帮你做什么

- **拆解工作流，挑出真正省时的环节**：把日常工作拆到具体动作，标出哪些适合先改造、哪些错误成本高不适合硬上 AI。
- **匹配最合适的做法**：从单点小工具、可视化流程、个人知识库，一直到自动协作流程和部门级基础设施，按你的技术水平与数据安全要求推荐「买现成」还是「自己搭」。
- **工具先核验再推荐**：涉及工具、平台和价格的建议都会先过技术雷达查最新状态和价格，避免推荐过期清单。
- **直接生成可运行交付包**：确认方案后，直接按你真实使用的平台生成对应模板、脚本、效果评测表和改造前后耗时记录表，本周就能开跑。

## 支持直接生成的平台

- **飞书** / **钉钉**
- **扣子（Coze）** / **Dify** / **n8n**
- **Python 脚本** / **通用 Agent 技能包**

## 怎么用

输入 `/lj-efficiency`，或直接说「我每天做 XX 很耗时，能不能用 AI 省点时间」「帮我们团队规划一套 AI 提效流程」。

想把结果拿去申请预算时，可以直接衔接 `/lj-proposal` 生成给领导看的立项汇报。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-efficiency-skill/
├── SKILL.md                  # 诊断 → 架构 → 编译交付流程
├── scripts/
│   ├── scaffold_gen.py       # 多宿主交付包编译器（含 Eval 与基线追踪表）
│   ├── gate.py               # 门禁校验、原子检索与经验库入口
│   └── validate.sh           # bash 校验脚本
└── references/
    ├── tech-stack-guide.md
    ├── workflow-templates.md
    ├── implementation-templates.md
    └── atoms-workflow-ai.jsonl
```

常用命令：

```bash
python scripts/scaffold_gen.py compile --host agent|feishu|dingtalk|coze|dify|n8n|python
python scripts/gate.py query search --q "<关键词>" --limit 5
python scripts/gate.py atoms "<产物路径>"
python scripts/gate.py lessons list
```

</details>
