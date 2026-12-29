# lj-skills (v3.0.0)

一套帮你**用 AI 提效、做产品、写立项、做选型、找工作、审界面**的实战技能包。

装好后直接用自然语言提问，或者敲对应的斜杠命令就行——不确定用哪个，直接输 `/lj` 说出你的问题，它会自动帮你转到对应的工具。

## 你能用它做什么

| 遇到什么事 | 输入命令 | 它帮你交付什么 |
|---|---|---|
| **每天重复工作太耗时，想用 AI 省时间** | `/lj-efficiency` | 帮你拆解工作流、挑出最值得改造的环节，直接生成可导入**飞书、钉钉、扣子、Dify、n8n** 或本机运行的现成模板和脚本，不用对着建议自己从零搭 |
| **公司想上 AI，但怕踩坑、花冤枉钱** | `/lj-industry` | 先摸清业务和数据底子，直接告诉你哪个场景值得先做、哪个千万别碰；帮你算清「买 API」和「私有化部署」的成本账，同时给出一套权限边界与上线验收清单 |
| **有产品想法，想快速出原型或成套文档** | `/lj-product` | 两种模式自由切换：**直接交付**（出可点击的网页原型 + 开发能直接照着做的规格文档 + 验收标准），或者**边做边教**带你一步步写完整套产品文档 |
| **方案想好了，要写材料找领导要预算** | `/lj-proposal` | 把技术方案翻译成老板关心的业务账（花多少、省多少、多久回本、什么时候止损），先导出一页 **A4 决策汇报 PDF**，再附完整立项报告和领导最可能挑刺的应对话术（支持国企口径） |
| **要改简历、准备 AI 岗位面试** | `/lj-career` | 一份个人经历底稿，按不同岗位 JD 自动裁剪成精简一页版、深度两页版或项目说明书；支持扫描代码仓库挖亮点、逐条核实数字不注水、自动查排版和招聘系统解析；面试按简历薄弱点出题，支持点评训练、全真模拟和错题变式复练 |
| **大模型和工具天天变，纠结选 A 还是选 B** | `/lj-radar` | 实时核查开源活跃度、官方文档与国内主流模型最新价格，算出不同用法下的真实月度成本，给出一份带止损线的选型对比表、试用验收单和技术决策记录 |
| **AI 写的前端界面废话小字太多** | `/lj-ui-copy` | 逐条审查多余的解释小字、重复提示和凑数标题，精简文案的同时用浏览器核对确保键盘操作和无障碍语义不丢，还能一键把规范写进项目的 `AGENTS.md` 防止以后再乱加 |
| **不确定用哪个 / 想更新套件** | `/lj` · `/lj-upgrade` | `/lj` 按你的问题自动分流；`/lj-upgrade` 检查新版、安全更新或一键回滚 |

## 为什么和一般提示词不太一样

- **不靠拍脑袋编数据**：主流模型价格、开源工具活跃度和行业资料都会联网核验，查不到的会直接标明「待核实」，不硬编数字。
- **能直接交付成品**：不止给文字建议，而是尽量输出能直接用的文件——可运行的自动化脚本、可点击的网页原型、可直接打印的 A4 汇报 PDF、排版验收通过的简历 PDF。
- **跨环节不用重复粘贴**：前面做完的诊断和选型结果，切到写立项提案或写产品文档时可以直接带过去，数据口径前后一致。
- **越用越顺手**：在不同项目里踩过的坑会单独存成经验记录，下一次遇到同类场景自动提醒避坑。

## 快速安装与更新

只需要本机有 Python 3，核心功能不依赖第三方包（导出 PDF 或检查网页界面时会自动调用本机 Edge/Chrome）。

```bash
# 同步最新技能包和斜杠命令到本机（自动校验文件完整性，失败自动回滚）
python lj-skills/scripts/upgrade.py apply --no-pull

# 检查本机安装状态是否一致
python lj-skills/scripts/upgrade.py verify-lock
```

更多安装细节（如开启自动拦截规则）见 [安装说明](lj-skills/docs/INSTALL.md)，每个技能的详细用法见 [套件使用手册](lj-skills/README.md)，各版本改动见 [更新日志](lj-skills/CHANGELOG.md)。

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
