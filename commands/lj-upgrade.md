---
description: 检查、安全更新或回滚 lj-skills 技能套件
---

# lj-upgrade — lj-skills 套件安全更新入口

用法：`/lj-upgrade`，用于检查上游新版本、执行事务式镜像更新或回滚到上一版本。

执行顺序：

1. 先运行 `python lj-skills/scripts/upgrade.py check` 查看本地与远程提交/版本差异；
2. 确认需要更新后运行 `python lj-skills/scripts/upgrade.py apply`（脏树或分叉历史自动中止，绝不破坏性重置）；
3. 更新流程会自动完成构建、源态体检、快照备份、镜像同步、生成 `skills-lock.json` 与装后体检，任一步失败自动回滚；
4. 如需手动回退，运行 `python lj-skills/scripts/upgrade.py rollback`。

校验当前安装态是否发生漂移：`python lj-skills/scripts/upgrade.py verify-lock`。
