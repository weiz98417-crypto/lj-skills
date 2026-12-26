---
name: lj-ui-copy-skill
description: On-demand UI microcopy critic for frontend code and specs: apply the Deletion Test, separate explanations into JSDoc/ARIA/Tooltip, verify Accessibility Tree semantics, and inject AGENTS.md rules. Not for visual redesign, backend logic, or marketing copywriting.
---

# UI 微文案减法审查（Critic Pass）

与常驻的全局规则 / 项目 `AGENTS.md` 分工：常驻规则管“写的时候别乱加”，本技能管**写完之后独立做一次减法审查、信道分离改造与逃逸复核**。

按需加载参考文件（不要一次全读）：

- 删字测试与必留提示边界：`references/deletion-test.md`
- 信息信道分离与 ARIA / 无障碍树写法：`references/channel-separation.md`
- 收敛组件 API 与文案字典约束：`references/component-constraints.md`
- 注入项目 `AGENTS.md`：默认读 `references/agents-rules-en.md`，中文项目读 `references/agents-rules-zh.md`
- 扫描规则清单：`references/ui-copy-rules.json`

## 审查流程

### 1. 收集证据（代码 + 运行态）

先跑轻量候选扫描（**只作定位提示，不作终判**，不挂全局 PreToolUse 钩子）：

```bash
python scripts/gate.py scan "<目录或文件>"
python scripts/gate.py scan --diff "<git仓库路径>"
# 单文件 HTML 或 JS 动态渲染页面：静态扫会自动跳过 <style> 块，但看不到动态节点，改用运行态探测
python scripts/gate.py dom "<HTML文件或URL>"
```

若当前 harness 有浏览器预览 / Playwright / DevTools 工具，**同时**读取目标页面的：
- **Accessibility Tree（无障碍树）**——确认哪些语义锚点正在靠可见小字支撑；
- **渲染截图**——防止第二轮修改因为“看着太空”又把废话加回去。

### 2. 逐条执行删字测试

对每个候选小号/弱化色说明文本（常见 `<= 13px` 或 muted 样式）做二元判断：

> *“删掉这句后，用户会不会理解错含义或操作失败？”*

- **不会** → 删除，或改好标签名 / 按钮文案 / 视觉层级让界面自解释。
- **会** → 先看能否用更清楚的控件表达；确实必要的约束（输入格式、不可逆操作警告、表单报错、口径/单位/币种/时区/更新时间）**保留并压到最短**，禁止误删。

详细对照见 `references/deletion-test.md`。

### 3. 信息信道分离改造

不要把删掉的小字笼统挪成 JSX 行内注释。按读者分流（详表见 `references/channel-separation.md`）：

- **给开发者与后续 AI Agent**（设计意图、业务规则、边界条件）→ 组件顶部 JSDoc 或 TS Prop 类型注释；**禁止**在 JSX 里堆 `{/* Render ... */}` 流水账注释。
- **给浏览器 Agent / 读屏工具**（定位元素、区块语义）→ 语义化 HTML、`aria-label`、`aria-describedby` 或 `sr-only`。
- **给终端用户的低频补充说明** → Tooltip / Popover（悬停或点击触发），不常驻占位。
- **给终端用户的高频关键约束** → 保留精简可见微文案。

### 4. 反逃逸与闭环复核

改完后必须做两项确认：

1. **防逃逸**：重新跑 `python scripts/gate.py scan "<目标路径>"` 与 `python scripts/gate.py anti-escape "<git仓库路径>" --base HEAD`，确认删掉的废话没有转移成超长按钮文案、重复 `placeholder`、增大到 `13.5px` 绕规避，或无意义 JSX 行内注释。
2. **语义不丢**：若可预览运行态页面，再次检查 **Accessibility Tree 与截图**——确认无障碍树仍能唯一定位区块与操作含义，且必需约束仍清晰可见。

### 5. 可选：注入项目级硬约束

当用户要求把规范固化到项目里时：
- 按项目语言把 `references/agents-rules-en.md`（优先）或 `references/agents-rules-zh.md` 合并进目标项目 `AGENTS.md`（注意控制 `AGENTS.md` 总量在 60–200 行内）。
- 若组件库允许随意塞 `helperText` / `description` props，按 `references/component-constraints.md` 给出收敛建议。

## 交付前那一条命令

输出审查结论前，原样贴出末行结果：

```bash
python scripts/gate.py scan "<目标路径>"
```

同时简短列出：**删除了哪些冗余文案、哪些移去了哪个信道（JSDoc / ARIA / Tooltip）、哪些功能性约束保留及原因**。

## 边界

- 只审查与改造 UI 微文案、相关语义属性、组件提示 prop 与 `AGENTS.md` UI 文案规则。
- **不做**整体视觉重设计、后端接口修改、或从零代写营销宣传文案。
