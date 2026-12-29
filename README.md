<div align="center">

# lj-skills

**别再让 AI 只给你写漂亮废话了。**

一套装给 AI 助手的实战技能包——覆盖**工作流提效、企业 AI 落地、产品原型与文档、立项汇报、简历面试、技术选型、界面文案审查**，把“提建议”变成**直接交付能用的成品**。

![version](https://img.shields.io/badge/version-v3.0.0-111827?style=flat-square)
![python](https://img.shields.io/badge/Python-3.x-2563eb?style=flat-square)
![skills](https://img.shields.io/badge/skills-8%20个目录-0f766e?style=flat-square)
![deps](https://img.shields.io/badge/依赖-零强制第三方包-16a34a?style=flat-square)

[能做什么](#你能用它做什么) · [快速上手](#装完第一句怎么说) · [安装与更新](#快速安装与更新) · [完整手册](lj-skills/README.md) · [更新日志](lj-skills/CHANGELOG.md)

</div>

---

## 普通问 AI vs 装上 lj-skills

| 场景 | 直接问 AI | 装上 lj-skills |
|---|---|---|
| **工作流提效** | 给一段“你可以用飞书/Dify 试试”的空泛清单 | 直接生成可导入**飞书、钉钉、扣子、Dify、n8n** 的模板或本机 Python 脚本，附评测表与耗时记录表 |
| **立项汇报** | 帮你堆一堆“赋能/降本增效”的PPT大纲 | 承接前面分析好的真实数据，按 CEO/CFO/CTO 或国企口径算出投入与回本周期，导出**一页 A4 决策摘要 PDF** 和追问应对话术 |
| **改简历与面试** | 套模板润色成千篇一律的“主导了、提升了 30%” | 扫描本地项目仓库挖真实细节，数字缺依据就列确认单绝不瞎编，自动查排版与招聘系统解析，再拿简历薄弱点做变式模拟面试 |
| **技术选型与查价** | 凭旧记忆瞎推荐，甚至推一个已经停更的库 | 联网核查开源活跃度、官方文档和国内主流模型最新价格，缺实测直接标“待核实”，算出月度开销与私有化拐点 |

---

## 你能用它做什么

装好后直接用自然语言提问，或者敲对应的斜杠命令就行——不确定用哪个，直接输 `/lj` 说出你的问题，它会自动转到对应工具。

| 遇到什么事 | 输入命令 | 它帮你交付什么 |
|---|---|---|
| **每天重复工作太耗时，想用 AI 省时间** | `/lj-efficiency` | 拆解工作流、挑出最值得改造的环节，直接生成可导入**飞书、钉钉、扣子、Dify、n8n** 或本机运行的现成模板和脚本 |
| **公司想上 AI，但怕踩坑、花冤枉钱** | `/lj-industry` | 摸清业务和数据底子，直接说出哪个场景值得先做、哪个别碰；算清“买 API”和“私有化部署”的成本账，附权限边界与上线验收清单 |
| **有产品想法，想快速出原型或成套文档** | `/lj-product` | 支持**直接交付**（可点击网页原型 + 开发规格文档 + 验收标准），也支持**边做边教**带你一步步写完整套产品文档 |
| **方案想好了，要写材料找领导要预算** | `/lj-proposal` | 翻译成老板关心的业务账（花多少、省多少、多久回本、什么时候止损），导出一页 **A4 决策汇报 PDF**、完整立项报告和应对话术 |
| **要改简历、准备 AI 岗位面试** | `/lj-career` | 一份经历底稿按岗位自动裁剪成精简一页版、深度两页版或项目说明书；支持扫代码仓库、核实数字、检查排版与招聘系统解析、模拟面试与错题复练 |
| **大模型和工具天天变，纠结选 A 还是 B** | `/lj-radar` | 实时核查开源活跃度、官方文档与国内主流模型最新价格，算出真实月度成本，给带止损线的选型对比表、试用验收单与决策记录 |
| **AI 写的前端界面废话小字太多** | `/lj-ui-copy` | 精简多余解释小字、重复提示和凑数标题，同时用浏览器核对确保键盘操作与无障碍语义不丢，还能一键把规范写进项目的 `AGENTS.md` |
| **不确定用哪个 / 想更新套件** | `/lj` · `/lj-upgrade` | `/lj` 按你的问题自动分流；`/lj-upgrade` 检查新版、安全更新或一键回滚 |

---

## 装完第一句怎么说

```text
/lj-efficiency 我每天要把 20 份周报整理成部门汇总，能做成自动化吗？

/lj-proposal 把刚才的分析整理成给 CFO 看的一页纸立项汇报，导出 PDF

/lj-career 扫一下我这个项目仓库，再按这份 JD 帮我出一版不注水的简历

/lj-radar 每天 2 万次调用，用国产主流模型 API 和私有化部署哪个更划算？
```

---

## 为什么不容易翻车

- **能查证就不靠猜**：模型价格、开源活跃度和关键行业资料都会联网核验，查不到或过期了直接标明“待核实”，不硬编数字。
- **前后口径能接上**：在提效、行业或选型里确认好的数据与成本，切到写立项提案或产品文档时会自动带过去，不用重复粘贴。
- **不止给文字，能拿成品**：自动化脚本、可点击网页原型、可直接打印的 A4 汇报 PDF、排版验收通过的简历 PDF。
- **越用越顺手**：不同项目里踩过的坑会单独沉淀下来，下次遇到同类场景自动提醒避坑。

---

## 快速安装与更新

只需要本机有 **Python 3**，核心功能不依赖第三方包（导出 PDF 或检查网页界面时会自动调用本机 Edge/Chrome）。

```bash
git clone https://github.com/weiz98417-crypto/lj-skills.git
cd lj-skills

# 同步技能包和斜杠命令到本机（自动校验文件完整性，失败自动回滚）
python lj-skills/scripts/upgrade.py apply --no-pull

# 检查本机安装状态是否一致
python lj-skills/scripts/upgrade.py verify-lock
```

安装细节与自动拦截配置见 [安装说明](lj-skills/docs/INSTALL.md)，各技能详尽用法见 [套件使用手册](lj-skills/README.md)，版本变化见 [更新日志](lj-skills/CHANGELOG.md)。

---

<details>
<summary>开发者与维护者：底层脚本与体检命令</summary>

- **全量体检**：`python lj-skills/scripts/audit.py`（42 项自检、原文回指、规范与措辞核查）
- **双运行时打包与核验**：`python lj-skills/scripts/build-plugin.py build --runtime both` 与 `verify`
- **各线确定性 CLI**：
  - 检索与保鲜：`atoms_query.py` / `atoms_refresh.py` / `auto_refresh.py` / `grounding.py` / `handoff.py` / `lessons_store.py`
  - 提效：`lj-efficiency-skill/scripts/scaffold_gen.py`
  - 行业：`lj-industry-skill/scripts/readiness_calc.py`、`governance_pack.py`
  - 产品：`lj-product-skill/scripts/product_cli.py`
  - 提案：`lj-proposal-skill/scripts/proposal_cli.py`、`roi_calc.py`、`export_pdf.py`
  - 求职：`lj-career-skill/scripts/career_cli.py`、`resume_qa.py`、`retry_scheduler.py`
  - 雷达：`lj-tech-radar/scripts/stack_sync.py`、`radar_cli.py`、`data_sources.py`
  - UI 审查：`lj-ui-copy-skill/scripts/gate.py`

</details>
