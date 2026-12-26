# 📡 lj-tech-radar — 共享技术成熟度雷达

> 内部基础设施:被 lj-efficiency-skill 和 lj-industry-skill 调用,提供四档技术分类和运行时搜索验证。**不直接对用户暴露**,用户侧一律经诊断技能间接获得雷达结论。

## 四档判定

| 环位 | 档位 | 判定标准(需全部满足) | 推荐策略 |
|------|------|----------------------|---------|
| 🟢 Adopt | 可落地 | ① >10 个公开成功案例 ② 成熟商业产品(GA+定价) ③ 实施周期<3 个月 ④ ROI 可量化 | 优先推荐,速赢场景主力 |
| 🟡 Trial | 谨慎跟进 | ① 3-10 个案例 ② 方案已验证但工程化不成熟 ③ 3-6 个月 ④ 仅头部企业/特殊条件可用 | 可作核心场景,必须 PoC,不建议直接规模化 |
| 🔴 Assess | 技术自嗨 | ① 案例<3 或全实验室 ② 无成熟产品 ③ 落地路径不清 ④ 论文/PR 驱动 | 不推荐(研究机构除外) |
| ⚫ Hold | 已过时 | ① 已有更优替代技术且成熟 ② 新方案 ROI 显著更高 ③ 行业主流已迁移 | 明确不推荐,主动建议替代方案 |

判定流程:Step 1 实时搜索收集证据(案例数/产品成熟度/行业应用/替代对比)→ Step 2 对照四档标准 → Step 3 标注时间敏感提示(预计成熟期 / 预计被替代期)。**必须带时间戳动态评估,不可套用固定结论**。

## 运行机制

- 被 efficiency / industry 以 `Skill("lj-tech-radar")` 方式调用,传入技术名 + `profile`(efficiency/industry)+ `need_cost`
- 返回环位 + 成本信息(API/GPU/人力定价字段)
- `radar.json` 24h 缓存;超 30 秒重试一次 → 两次失败用过期缓存(标注 ⚠️)→ 无缓存标 [Assess]
- 成熟度方法论: `references/tech-maturity-framework.md`(生命周期曲线 + 特别时间敏感技术清单)

## 目录结构

```
lj-tech-radar/
├── SKILL.md              # 四环分类服务(子代理 view,非用户入口)
├── radar.json            # 24h 缓存
├── evals/evals.json      # 行为校验
└── references/tech-maturity-framework.md  # 判定方法论
```

## 触发

`Skill("lj-tech-radar")` 内部调用(profile 必传),无用户级触发词、无快捷命令。

## 版本

随 lj-skills 套件 v2.6(2026-08-24)交付,README 补齐(内部说明)。
