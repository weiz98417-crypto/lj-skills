# 授权与来源

## 上游

- 仓库：https://github.com/Zchary1106/agent-interview-hub
- License：**MIT**（Copyright (c) 2026 Zchary1106），全文见上游 `LICENSE`，本地副本存于 `lj-career-skill-workspace/sources/agent-interview-hub/LICENSE`
- 快照 commit：`24f8d63f10872be8fe0d95b1bc46ed38a6226c88`（depth-1 拉取，2026-09-30 采集）
- 结构化索引：`data/interviews.json`，`generated_at = 2026-09-11`，62 条条目

MIT 允许复制、修改、再分发，条件是保留版权声明与许可声明——本文件即履行该条件。

## 上游自己的搬运纪律（我们沿用）

`data/interviews.json` 的 `criteria.license_note` 原文：

> Use entries as citations and summarized leads. Do not copy long platform content into repository documents.

上游的 `agents/interview-collector` 规范同样写明"避免大段搬运外部内容，只保留摘要、问题要点和来源"。

因此本层四份文件遵守：任一单一来源的连续原文引用不超过一句；考点、追问措辞、判分点均为压缩改写；每条结论带 URL 与日期。已用脚本比对全层与原始素材的最长连续重合，剩余重合均为专有名词列举（如 `Task/Run/Event/Checkpoint`）或单句面试官原话，无成段搬运。审计结果：`lj-career-skill-workspace/verbatim-audit.json`。

## 更上游：牛客/知乎/博客园/掘金等平台内容

这些是求职者发布的 UGC，平台条款并不允许整段再分发。本层不复制其正文，只使用"某公司在某轮面试问过某类问题"这一级别的事实要点，并保留指向原帖的链接。使用时同理：给链接让用户自己读原文，不代替原文转发长段。

## 本地留存

原始素材（只读、按 commit 固定）：`lj-career-skill-workspace/sources/agent-interview-hub/`，含 `.pinned-commit`。刷新时重新拉取并比对新旧 `generated_at` 与条目差异，只增量更新变化的部分。
