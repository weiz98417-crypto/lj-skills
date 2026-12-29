# lj-ui-copy-skill — UI 微文案减法审查

AI 写的前端界面经常塞满多余的解释小字、重复提示、流水账注释，或者「四大痛点」这类凑数标题。这个技能专门在界面写完后做一次干净的减法审查。

## 适合什么情况

- 页面里堆了很多「点击这里查看详情」「输入关键词搜索」这类删掉也不影响理解的小字
- 标题或卡片标签充斥着 AI 爱凑数字的包装词，读起来像模板
- 担心删掉辅助说明后，键盘用户、读屏工具或浏览器操作找不到按钮含义
- 想把这套规范写进项目自己的 `AGENTS.md`，防止后续改代码时又加回去

## 能帮你做什么

- **逐条做删字判断**：区分「删掉也不会误解的废话」「给开发者看的说明」「低频才需要看的补充提示」和「绝对不能删的规则/单位/报错」。
- **顺手揪出隐患**：提示多余的弱化小字、中英文常见交互废话、凑数编号标题，以及缺少无障碍标签的纯图标按钮、用 `div` 硬写的可点击元素。
- **防“换个地方藏废话”**：审查修改后是否把删掉的说明偷塞进了超长按钮文案、输入框占位词、悬停提示属性、调大字号或行内注释。
- **浏览器核对语义不丢**：支持对比改造前后的无障碍树，确认按钮、输入框和标题含义一个没丢，同时检查点击区域是否过小（`< 24×24px`）。
- **一键固化规范**：把中/英文规则安全写入目标项目的 `AGENTS.md`，重复运行不写重。

## 怎么用

输入 `/lj-ui-copy`，后面跟上要审查的前端目录、组件文件、单个 HTML 页面或本地预览地址就行。

> 本技能只做界面微文案和相关无障碍语义审查，不做整体视觉重设计、后端改动或营销文案代写。

---

<details>
<summary>开发者与维护者：目录结构与常用命令</summary>

```text
lj-ui-copy-skill/
├── SKILL.md                          # 减法审查流程与边界说明
├── scripts/gate.py                   # scan / dom / anti-escape / inject-agents / lessons / rules / --selfcheck
└── references/
    ├── ui-copy-rules.json            # 7 条扫描规则（含 info 级 ai-forced-number-cliche）
    ├── deletion-test.md              # 删字测试与必留约束
    ├── channel-separation.md         # 信息信道分离与 ARIA 写法
    ├── component-constraints.md      # 组件 API 收敛建议
    ├── agents-rules-zh.md            # 中文项目规则块
    └── agents-rules-en.md            # 英文项目规则块
```

常用命令：

```bash
python scripts/gate.py --selfcheck
python scripts/gate.py rules
python scripts/gate.py scan ./src/components
python scripts/gate.py scan --diff . --staged            # 或 --base HEAD~1
python scripts/gate.py scan --no-info ./src/components
python scripts/gate.py dom ./before.html --save-aria before.yml
python scripts/gate.py dom ./after.html --compare-aria before.yml
python scripts/gate.py anti-escape . --base HEAD         # 或 --staged
python scripts/gate.py inject-agents ./my-app --lang zh
python scripts/gate.py lessons list
```

</details>
