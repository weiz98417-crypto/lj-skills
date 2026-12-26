# 参考路径（industry 线的文件索引）

从 SKILL.md 挪到这里：这是一份「哪个文件干什么」的索引，用的时候才查，不该每次都占着上下文。
SKILL.md 里只留一句指向本文件。

- `references/scenario-library.md`：11行业×30+场景库
- `references/framework.md`：诊断框架
- `references/business-diagnostic-framework.md`：业务诊断方法论
- `references/policy-search-guide.md`：政策搜索指南
- `references/data-characteristics.md`：数据特征评估
- `references/cases.md`：内联案例库（匿名叙事，3 正 3 反；核心教训是数据就绪度重于模型质量）
- `references/cases-official-samples.md`：工信部 zjtx 平台"细分行业转型实践样本"官方汇编蒸馏层——带**企业名+场景+可回访出处（PDF 页码 / 发布方 / 编制时间 / 访问日期 / source_type）**的国内同行案例，含"该样本未给量化效果""不能当行业基准"等标注。**当使用者问"同行有没有案例/这个场景国内谁做过"、或要给 scenario-library 某行补国内真实企业对标时取用**；`references/ATTRIBUTION.md` 记其来源与许可。⚠ 该层几乎全是制造业细分、效果为企业自报，单企业样本不得升级成行业平均（见其 E 节盲区）。
- `references/user-knowledge-base/`：知识原子层（一行一条 JSON，给同行案例与对标数字回指用）
  - `ATOMS_SCHEMA.md`：字段口径、能不能当行业基准的三条硬规矩、自己补一条的流程
  - `atoms-official-samples.jsonl`：技能自带的官方实践样本原子（条数以该文件为准），由 `scripts/distill_atoms.py` 从 `cases-official-samples.md` 拆出，别手改
  - `atoms.jsonl`：你自己补的原子（追加到文件末尾，别删已有内容）
- `scripts/distill_atoms.py`：素材层 → 原子条目（只拆不改写、不补数字；拆出的条数与素材层声明对不上就停住）
- `scripts/validate_atoms.py`：原子层校验器（效果句逐字回指、缺字段点名、把单企业标成行业基准一律拒绝；`--expect-reject` 拿坏样本自测）
- `scripts/gate.py atoms [产物路径]`：对外产物里的同行案例复核（哪一行没原子可回指、哪一行把企业自报讲成行业水平，点到行号）
- `scripts/search_templates.md`：搜索关键词模板
- `$SUITE_ROOT/lj-tech-radar/SKILL.md`：共享技术雷达（技术成熟度判断源）
- `$SUITE_ROOT/lj-skills/references/data-source-guide.md`：企业数据源接入指南
- `$SUITE_ROOT/lj-skills/references/cost-estimation-guide.md`：项目成本估算指南（分项估算+实时定价验证）
- `$SUITE_ROOT/lj-skills/scripts/env-check.sh`：环境检测脚本
- `$SUITE_ROOT/lj-skills/references/material-review.md`：素材层三把闸的跑法与退出码读法（复核到期与死链时读它）
