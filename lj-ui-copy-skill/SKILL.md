---
name: lj-ui-copy-skill
description: On-demand UI microcopy critic for frontend code and specs: apply the Deletion Test, flag AI numbered clichés, separate explanations into JSDoc/ARIA/Tooltip, verify Accessibility Tree regressions with Playwright aria snapshots, and inject AGENTS.md rules. Not for visual redesign, backend logic, or marketing copywriting.
---

# UI 微文案减法审查（Critic Pass）

可通过 `/lj-ui-copy` 或自然语言触发。与常驻的全局规则 / 项目 `AGENTS.md` 分工：常驻规则管“写的时候别乱加”，本技能管**写完之后独立做一次减法审查、信道分离改造与无障碍回归复核**。

按需加载参考文件（不要一次全读）：

- 删字测试、必留提示与凑数编号词改写：`references/deletion-test.md`
- 信息信道分离与 ARIA / 无障碍树写法：`references/channel-separation.md`
- 收敛组件 API 与文案字典约束：`references/component-constraints.md`
- 注入项目 `AGENTS.md`：默认读 `references/agents-rules-en.md`，中文项目读 `references/agents-rules-zh.md`
- 扫描规则清单：`references/ui-copy-rules.json`

## 审查流程

### 1. 收集证据（代码 + 运行态）

先跑轻量候选扫描（**只作定位提示，不作终判**，不挂全局 PreToolUse 钩子）：

```bash
python scripts/gate.py scan "<目录或文件>"
python scripts/gate.py scan --diff "<git仓库路径>"           # 支持 --staged 或 --base <ref>
python scripts/gate.py scan --no-info "<目录或文件>"         # 可选：屏蔽 info 级 AI 凑数编号词提示
# 运行态探测（HTML/动态页，自动跳过 sr-only，列出小字原文、无名控件与 <24×24px 点击区）
python scripts/gate.py dom "<HTML文件或URL>" --save-aria before.yml
```

扫描规则覆盖 Tailwind 弱化色 / `rem` 小字、AntD（`type="secondary"`、`extra=`）、Element Plus（`el-text--info`）、shadcn 描述组件、中英文高频 AI 交互废话、无 `aria-label` 的纯图标按钮、可点击 `<div>`/`<span>`，以及 `info` 级 AI 凑数编号词；HTML/Vue/Svelte 会自动跳过 `<style>` 与 `<script>` 块并保留行号。

### 2. 逐条执行删字测试

对每个候选小号/弱化色说明文本（常见 `<= 13px`、`<= 0.8125rem` 或 muted 样式）做二元判断：

> *“删掉这句后，用户会不会理解错含义或操作失败？”*

- **不会** → 删除，或改好标签名 / 按钮文案 / 视觉层级让界面自解释。
- **会** → 先看能否用更清楚的控件表达；确实必要的约束（输入格式、不可逆操作警告、表单报错、口径/单位/币种/时区/更新时间）**保留并压到最短**，禁止误删。

对 `ai-forced-number-cliche`（`info`）命中项，把凑数打包词改成直指本质的自然表达；真实体量、规格与阈值保留不动。详细对照见 `references/deletion-test.md`。

### 3. 信息信道分离改造

不要把删掉的小字笼统挪成行内注释。按读者分流（详表见 `references/channel-separation.md`）：

- **给开发者与后续 AI Agent**（设计意图、业务规则、边界条件）→ 组件顶部 JSDoc 或 TS Prop 类型注释；**禁止**堆砌 `{/* Render ... */}` / `<!-- Render ... -->` 流水账注释。
- **给浏览器 Agent / 读屏工具**（定位元素、区块语义）→ 语义化 `<button>`/`<a>`、`aria-label`、`aria-describedby` 或 `sr-only`。
- **给终端用户的低频补充说明** → Tooltip / Popover（悬停或点击触发），不常驻占位。
- **给终端用户的高频关键约束** → 保留精简可见微文案。

### 4. 反逃逸与无障碍回归闭环

改完后确认两件事：

1. **防逃逸**：跑 `python scripts/gate.py scan "<目标路径>"` 与 `python scripts/gate.py anti-escape "<git仓库路径>" --base HEAD`（或 `--staged`），确认删掉的废话没有转移成 `<button>`/`<Button>`/`<el-button>`/`<a-button>`/`<a>` 超长文案、超长 `placeholder`、原生 `title` 属性倾倒、`text-xs` 提档 `text-sm` 或 `13.x–14px`、以及 JSX/HTML 流水账注释。
2. **语义不丢**：若可预览运行态页面，跑 `python scripts/gate.py dom "<HTML文件或URL>" --compare-aria before.yml`，确认 `aria_removed=0`（必需按钮、输入项、地标名称没丢），并处理 `UNNAMED-CONTROL` 与 `TINY-TARGET`（WCAG 2.2 `< 24×24px`）。

### 5. 可选：固化规则与跨项目经验

- **幂等注入项目 `AGENTS.md`**：`python scripts/gate.py inject-agents "<项目目录或AGENTS.md>" --lang zh|en`（带起止标记块自动更新，超 200 行时告警）。
- **沉淀高频避坑经验**：`python scripts/gate.py lessons record|query|list ...`（存储隔离于 `~/.lj-skills/lessons/lj-ui-copy-skill.jsonl`）。
- 若组件库允许随意塞 `helperText` / `description` / `extra` props，按 `references/component-constraints.md` 给出收敛建议。

## 交付前那一条命令

输出审查结论前，原样贴出末行结果：

```bash
python scripts/gate.py scan "<目标路径>"
```

同时简短列出：**删除了哪些冗余文案、哪些移去了哪个信道（JSDoc / ARIA / Tooltip）、哪些功能性约束保留及原因**；若跑过 `dom --compare-aria`，一并贴出末行结果。

## 边界

- 只审查与改造 UI 微文案、相关语义属性、组件提示 prop 与 `AGENTS.md` UI 文案规则。
- **不做**整体视觉重设计、后端接口修改、或从零代写营销宣传文案。
