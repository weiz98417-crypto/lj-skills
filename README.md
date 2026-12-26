# lj-skills (v2.10.1)

AI 与行业结合、AI 赋能求职的技能套件。

## 套件目录

| 目录 | 说明 |
|---|---|
| `lj-skills/` | 统一调度器、共享参考、打包与体检脚本、更新日志与 ADR |
| `lj-career-skill/` | 求职自助教练（简历环 + 面试环，主张—证据账本贯通） |
| `lj-efficiency-skill/` | 个人与团队工作流 AI 提效诊断与架构方案 |
| `lj-industry-skill/` | 垂直行业 AI 落地诊断与场景建议 |
| `lj-product-skill/` | 产品全生命周期文档教练 |
| `lj-proposal-skill/` | AI 项目提案与一页纸决策摘要生成 |
| `lj-tech-radar/` | 共享技术成熟度雷达 |
| `lj-ui-copy-skill/` | 前端 UI 微文案减法审查（删字测试、信息信道分离、无障碍树复核与 `AGENTS.md` 规则模板） |
| `commands/` | 斜杠命令入口（`lj-career.md`） |

## 文档与安装

- 套件总览与命令说明：[lj-skills/README.md](lj-skills/README.md)
- 安装与 hooks 接线：[lj-skills/docs/INSTALL.md](lj-skills/docs/INSTALL.md)
- 更新日志：[lj-skills/CHANGELOG.md](lj-skills/CHANGELOG.md)

## 安装后自检

```bash
python lj-skills/scripts/spec_lint.py
python lj-career-skill/scripts/gate.py atoms
```
