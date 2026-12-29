# lj-career-skill — 求职简历与面试教练

从改简历、挖项目亮点，到模拟面试、错题复练，帮你把「简历写的」和「面试讲的」拧成一条诚实又扎实的证据链。

## 适合什么情况

- 投不同岗位总要反复改简历，担心写得太平淡，或者夸大后被面试官问穿
- 自己做过项目但说不清工程深度，或者记不清具体指标数字该怎么写
- 想针对目标岗位做真实追问练习，不想死背八股文

## 能帮你做什么

### 简历部分

- **一份经历底稿，按岗位自动裁剪**：维护一份真实底稿，针对不同 JD 自动挑选最相关经历并排序，可导出**精简一页版、深度两页版、项目说明书**或**脱敏版 Markdown**。
- **直接扫项目仓库挖亮点**：可扫描你的本地代码仓库，把真实的接口、工具数量、测试覆盖、文档和提交记录汇总成待确认事实，避免拍脑袋回忆。
- **逐条核实数字，绝不硬编**：自动挑出缺少对比基线或样本量的数字，给你一份确认单；如果你实在不知道填多少，会结合真实参考案例和实时模型定价帮你算合理区间，并明确标注参考性质。
- **内置 18 套模板，导出前双检**：导出 PDF 前自动检查打印排版（防溢出、字号过小、残留占位符）和招聘系统解析顺序。

### 面试部分

- **从你的真实简历出发追问**：生成岗位匹配度和薄弱点必考清单。
- **多种练法随时切换**：日常逐题点评训练、考前全真模拟（中途不打断，结束后统一复盘）、考前预测题集，以及把没答好的题换成变体反复练。

## 怎么用

输入 `/lj-career`，或直接说「帮我按这份 JD 改简历」「扫一下我这个项目帮我写简历描述」「按我的简历做一场模拟面试」。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-career-skill/
├── SKILL.md                  # 简历环 + 面试环主流程
├── scripts/
│   ├── career_cli.py         # jd-audit / tailor-resume / scan-project / benchmark-numbers / render-resume / render-portfolio / render-battlecard
│   ├── resume_qa.py          # Print + ATS 联合验收（compact-1p / deep-2p / dossier）
│   ├── retry_scheduler.py    # 薄弱项错题复练调度
│   ├── gate.py               # 状态/主张账本校验、原子检索与经验库入口
│   ├── print_clean.py        # 导出正文禁词检查
│   └── *.sh                  # 兼容 shell 检查脚本
└── references/
    ├── project-deepdive.md   # 项目深挖与数字确认规范
    ├── templates/            # 18 套内置简历模板
    └── role-tracks/          # 岗位题库与追问链
```

常用命令：

```bash
python scripts/career_cli.py --help
python scripts/resume_qa.py "<html文件>" --profile compact-1p|deep-2p|dossier
python scripts/retry_scheduler.py --help
python scripts/gate.py atoms
python scripts/gate.py lessons list
```

</details>
