# lj-tech-radar — 技术选型雷达

大模型、Agent 框架、知识库和网关更新太快，不确定某个工具「现在能不能上生产、会不会踩坑、到底值多少钱」时用它。

既可以作为**独立选型工作台**直接敲 `/lj-radar` 使用，也会在你用提效、行业、提案等技能时默默完成实时核查。

## 适合什么情况

- 纠结两个工具、框架或模型怎么选（比如 A vs B）
- 担心某个开源项目已经停更、变收费或协议受限
- 想按真实用量算清「调云端 API」和「自己私有化部署」哪个更划算
- 需要给团队或老板一份带验收标准和止损线的试用单

## 能帮你做什么

- **查活态与真实出处**：联网核对开源项目活跃度、官方文档更新情况、已停止维护预警和国内主流模型最新价格，每条结论都附来源链接与核验日期。
- **做诚实对比表**：按你的场景权重给候选方案打分；没拿到真实实测数据的维度直接标「待补实测」，绝不凑假分。
- **算真实月度开销**：对比不同缓存命中率、大小模型混合调用下的月度成本，并算出API vs 私有化部署的日调用量盈亏平衡点。
- **给验收与决策成品**：生成带一票否决红线的试用验收卡（支持打印 A4 PDF）和一份带重评条件的技术决策记录。

## 怎么用

直接输入 `/lj-radar`，跟上你想评估的工具名或二选一问题就行。例如：

- `/lj-radar 帮我对比 LangGraph 和 PydanticAI，做企业内部审批 Agent`
- `/lj-radar 算一下每天 2 万次调用，用国产主流模型 API 和私有化哪个划算`
- `/lj-radar 这个工具现在上生产成熟吗？有没有停维护风险？`

## 档位判断口径

| 档位 | 含义 | 建议动作 |
|---|---|---|
| **Adopt（可落地）** | 已有成熟产品与公开落地案例，周期短 | 优先推荐直接使用 |
| **Trial（谨慎跟进）** | 方向可行但工程化或稳定性仍在演进 | 先做小范围试用验收，再决定铺开 |
| **Assess（先观望）** | 公开案例少或主要停留在演示阶段 | 不建议直接上生产，持续观察 |
| **Hold（已过时）** | 已有更稳更省的替代方案 | 不建议新投入，考虑迁移替代 |

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-tech-radar/
├── SKILL.md                          # 双模式说明：独立选型 + 共享验证
├── stack-catalog.json                # 10 个核心技术槽位目录
├── scripts/
│   ├── stack_sync.py                 # 实时活态与价格快照同步（~/.lj-skills/stack-snapshot.json）
│   ├── radar_cli.py                  # compare / cost-matrix / poc-kit / render-adr / export-handoff
│   ├── data_sources.py               # 并发核验 GitHub / PyPI / npm / EOL / 定价
│   └── gate.py                       # radar.json 校验与经验库入口
└── references/
    └── tech-maturity-framework.md    # 判断框架与选型避坑红线
```

常用命令：

```bash
python scripts/stack_sync.py query
python scripts/radar_cli.py compare --help
python scripts/radar_cli.py cost-matrix --help
python scripts/radar_cli.py poc-kit --help
python scripts/radar_cli.py render-adr --help
python scripts/gate.py radar
python scripts/gate.py lessons list
```

</details>
