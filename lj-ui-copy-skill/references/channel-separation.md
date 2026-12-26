# 信息信道分离

“别渲染小字”如果只改成“写进代码注释”，会造成三个副作用：JSX 注释污染、浏览器/截图闭环里 Agent 看不懂区块又把小字加回来、以及误删必需提示。正确做法是按读者分流：

| 信息给谁看 | 错误做法（AI 默认） | 正确归宿 |
|---|---|---|
| **开发者与后续读码 AI**（设计意图、业务规则、边界条件） | 渲染成卡片底部小字，或在 JSX 里写 `{/* Render user card */}` | **组件顶部 JSDoc** 或 **TypeScript Prop 注释** |
| **浏览器 Agent / 屏幕阅读器**（定位元素、理解区块语义） | 渲染成可见的说明标签 | **语义化 HTML**（`nav`/`section`/`h2`/`button`）、**`aria-label`**、**`aria-describedby`** 或 **`sr-only`** |
| **终端用户（低频补充说明）** | 常驻显示占版面 | **渐进式披露**：Tooltip / `?` 图标 / Popover，默认隐藏 |
| **终端用户（高频关键约束）** | 藏起来或写太长 | 保留精简可见微文案（通过删字测试） |

## 语义锚点写法示例

### 1. 纯图标工具按钮

```tsx
<button type="button" aria-label="导出当前筛选结果（CSV）">
  <DownloadIcon aria-hidden="true" />
</button>
```

无障碍树中直接可读到按钮角色与完整名称 `button "导出当前筛选结果（CSV）"`，视觉上零多余小字。

### 2. 数据区块与口径锚点

```tsx
<section aria-labelledby="revenue-heading">
  <h2 id="revenue-heading">月度营收</h2>
  <p className="sr-only">仅统计已核销订单，不含退款与测试账号</p>
  <span className="tabular-nums">¥128,400</span>
  <span className="text-xs text-muted-foreground">CNY · UTC+8</span>
</section>
```

- 币种和时区（`CNY · UTC+8`）通过删字测试，保留可见且极简。
- 面向浏览器 Agent 与读屏的过滤口径放在 `sr-only` 中（若真实用户也常误解该口径，则应放进 Tooltip 或短标签）。

### 3. 开发者业务规则（不进 JSX 行内注释）

```tsx
/**
 * 账单概览卡片。仅展示已出账且未作废的账期，
 * 若需包含草稿账单请改用 DraftBillingSummary。
 */
export function BillingSummaryCard({ total, updatedAt }: BillingSummaryCardProps) {
  ...
}
```
