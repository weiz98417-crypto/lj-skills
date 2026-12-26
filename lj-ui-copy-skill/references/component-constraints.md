# 工程层硬约束（可选加固）

提示词规则能挡住大部分冗余小字；在团队或长期前端仓库里，还可以在组件层和文案源头收紧：

## 1. 收敛 Design System 组件 API

如果规范不希望每张卡片或每个章节标题都带副标题，不要在基础组件上默认暴露宽松的 `description` / `helperText`：

```tsx
// 避免：每个调用点都会引诱 AI 填一句废话
interface CardHeaderProps {
  title: string;
  description?: string;
  helperText?: string;
}

// 更稳：需要补充说明时显式使用 infoTooltip（渐进式披露）
interface CardHeaderProps {
  title: string;
  infoTooltip?: string;
}
```

## 2. 受控文案来源

- 优先从 PRD / Spec / i18n 文案字典引用用户可见文案。
- 字典里没有的营销话术、新手引导语、装饰性页脚，一律留空而不是由 AI 现编。

## 3. 在 CI / Review 中配合使用

- 用 `scripts/gate.py scan --diff .` 列出本次 PR 新增的候选小字与行内废话注释。
- 对 UI 改动保留一次独立的减法审查（Critic Pass），结合渲染截图与 Accessibility Tree 确认没有反弹。
