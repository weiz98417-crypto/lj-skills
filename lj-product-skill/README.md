# lj-product-skill — 产品规划与交付工作台

手里有产品想法，想快速做出能点能看的网页原型和开发规格，或者希望有人带着你一步步把整套产品文档写扎实时用它。

## 两种模式，按需切换

- **实战交付**：适合赶进度、要直接拿成果。帮你产出可点击的网页原型、开发能直接照着做的规格文档、AI 功能验收标准，并做一致性检查，避免文档和原型各写各的。
- **产品教练**：适合边做边理思路。从立项简报开始，陪你走完市场与定位、用户与价值、商业模式验证到方案设计，每一步先讲清要回答什么问题，再一起补齐缺口并定稿。

## 怎么用

输入 `/lj-product`，或者直接说：

- 「帮我把这个想法直接做成可点击原型和产品规格」→ 自动进入**实战交付**
- 「带我一步步把这个产品的立项简报和规划文档写完整」→ 自动进入**产品教练**
- 直接丢进一篇写好的草稿 → 进入评审与修订，确认后可自动转正并归档历史版本

## 能拿到什么成品

- **实战交付**：可交互 HTML 原型、结构化规格与接口边界说明、AI 功能评测标准
- **产品教练**：从 `00-立项简报.md` 开始的成套编号产品文档，以及可续跑的进度记录

中途随时可以丢入新的调研记录、会议纪要或竞品资料，它会直接吸纳进去更新对应文档，并提示下游哪些文档需要跟着调整。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-product-skill/
├── SKILL.md                  # 双模分流（实战交付 / 产品教练）与活文档转正流程
├── scripts/
│   ├── product_cli.py        # 跨平台 CLI：init / compile-spec / promote / archive / verify / progress / impact / check-refs
│   ├── gate.py               # 文档校验、反漂移与经验库入口
│   └── *.sh                  # 兼容 shell 工具脚本
└── references/
    └── templates/            # 36 份产品写作模板
```

常用命令：

```bash
python scripts/product_cli.py init|compile-spec|promote|archive|verify
python scripts/product_cli.py progress|impact|check-refs
python scripts/gate.py doc "<文档路径>"
python scripts/gate.py lessons list
```

</details>
