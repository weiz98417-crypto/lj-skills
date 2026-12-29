# lj-proposal-skill — 立项汇报与提案生成

技术方案已经想明白了，但要拿去向老板申请预算或拍板时，帮你把「技术语言」翻译成「领导关心的业务账」。

## 适合什么情况

- 刚做完提效诊断或行业分析，想整理成一份拿得出手的汇报材料
- 要面向 CEO、CFO、CTO 或业务负责人讲清楚花多少钱、省多少、多久回本、什么时候止损
- 国企或事业单位项目，需要同时算清楚经营指标与合规/政策口径
- 担心进会议室被领导追问预算、风险、替代方案时答不上来

## 能帮你做什么

- **自动承接上游结果**：前面在 `/lj-efficiency`、`/lj-industry` 或 `/lj-radar` 里确认好的数据和成本，可以直接带进来，不用重新复制粘贴，前后数字一致。
- **按汇报对象切换重点**：给 CEO 看回报与不做的代价，给 CFO 看现金流、总拥有成本与分阶段拨款风险，给 CTO 看架构与运维边界。
- **先出一页决策摘要，再出完整报告**：先给你一页能 30 秒看完拍板的摘要，确认后再展开成完整立项报告，并附上一份最可能被问到的反对问题与应对话术。
- **导出直接能打印的 PDF**：一键生成干净的 A4 高管看板版决策摘要 PDF，不用自己调排版。

## 怎么用

输入 `/lj-proposal`，或直接说「把刚才的分析整理成一份给领导看的立项提案」「帮我写一份申请 20 万预算做 AI 客服的汇报」。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-proposal-skill/
├── SKILL.md                  # 汇报定向、双账模式、一页纸与完整报告流程
├── scripts/
│   ├── proposal_cli.py       # 无损承接 handoff.json、国企双账与经验库联动
│   ├── roi_calc.py           # 统一分母 ROI、NPV/IRR、Agent Full TCO 与 90 天分期拨款敞口
│   ├── export_pdf.py         # A4 高管看板版 / 简洁版 HTML 与 PDF 导出
│   ├── gate.py               # 文档校验、原子检索与经验库入口
│   ├── distill_atoms.py      # 素材原子化
│   └── validate.sh           # bash 校验脚本
└── references/               # 读者话术、反对预案、国企清单、模板与行业对标
```

常用命令：

```bash
python scripts/proposal_cli.py --help
python scripts/roi_calc.py --help
python scripts/export_pdf.py --help
python scripts/gate.py doc "<一页纸路径>"
python scripts/gate.py lessons list
```

</details>
