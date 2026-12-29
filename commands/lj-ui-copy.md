---
description: 前端 UI 微文案减法审查、无障碍树回归与 AGENTS.md 规则注入入口
---

# lj-ui-copy — UI 微文案减法审查入口

用法：`/lj-ui-copy`，后面跟要审查的前端目录、组件文件、单文件 HTML 或本地预览地址。

真正执行的是技能 `lj-ui-copy-skill`：

- `gate.py scan`：候选微文案扫描（覆盖 Tailwind/rem、AntD/Element Plus/shadcn 描述节点、中英文交互废话、无名图标按钮、非语义点击元素及 `info` 级 AI 凑数编号词；支持 `--diff --staged/--base` 与 `<style>/<script>` 隔离）；
- `gate.py dom`：可选 Playwright 运行态探测（列出小字原文、无名控件与 WCAG 2.2 `< 24×24px` 点击区，支持 `--save-aria` 与 `--compare-aria` 做改造前后无障碍树语义 diff）；
- `gate.py anti-escape`：审计 `git diff` 逃逸（`<Button>`/`<el-button>`/`<a-button>` 长文案、`title=` 倾倒、HTML/JSX 流水账注释、`text-xs` 提档 `text-sm`）；
- `gate.py inject-agents`：幂等将中/英文 UI 文案红线块注入目标项目 `AGENTS.md` 并核对 200 行预算；
- `gate.py lessons`：跨项目沉淀 UI 微文案避坑经验。

细节见技能 `lj-ui-copy-skill/SKILL.md`。
