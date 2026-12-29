# lj-industry-skill — 行业与企业落地诊断

公司想做 AI 落地，但不知道从哪个业务切入、担心买了算力或工具却用不起来时用它。

## 适合什么情况

- 企业想找真正能赚钱或降本增效的 AI 业务场景，而不是跟风做演示项目
- 手头有业务表格或文档，想知道当前数据底子够不够支撑落地
- 需要算清楚「调云端 API」和「私有化部署」到底哪个划算、多少调用量才回本
- 上线前需要一份给业务、法务和技术一起核对的权限边界与验收清单

## 能帮你做什么

- **按目标选节奏**：想先挑一个见效快的单点突破，直接走快速通道；要做公司或部门级规划，走完整诊断。
- **把行业和家底查清楚**：联网核查行业趋势、政策红线与先行案例；直接探查你的样例数据或 PDF 文档复杂度，评估团队和数据准备度。
- **敢劝退伪场景**：对场景做优先级排序，明确告诉你哪个值得马上试、哪个现在条件不成熟先别做。
- **算清人民币成本账**：给出分项投入估算和「API 调用 vs 私有化部署」的盈亏平衡点。
- **补齐上线前安全底线**：生成权限分级、工具调用留痕、高风险操作禁区和验收测试用例清单，方便内部过审。

## 怎么用

输入 `/lj-industry`，或直接说「我们是 XX 行业，想看适合做什么 AI」「公司内部业务系统怎么稳妥接 AI」。

诊断完成后，可以无缝衔接 `/lj-proposal` 输出给管理层拍板的立项材料。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-industry-skill/
├── SKILL.md                    # 快轨单场景破局与全轨企业规划主流程
├── scripts/
│   ├── readiness_calc.py       # CSV/JSON/PDF 探针、评分与人民币成本拐点
│   ├── governance_pack.py      # 权限矩阵、MCP 审计、操作禁区与对抗验收包
│   ├── gate.py                 # 门禁校验、原子检索与经验库入口
│   ├── distill_atoms.py        # 素材原子化脚本
│   ├── validate_atoms.py       # 原子回指校验
│   └── validate.sh             # bash 校验脚本
└── references/                 # 行业场景库、框架、健康诊断与用户自定义知识库
```

常用命令：

```bash
python scripts/readiness_calc.py probe|doc-probe|score|unit-econ
python scripts/governance_pack.py generate|validate
python scripts/gate.py query search --q "<关键词>" --limit 5
python scripts/gate.py atoms "<产物路径>"
python scripts/gate.py lessons list
```

</details>
