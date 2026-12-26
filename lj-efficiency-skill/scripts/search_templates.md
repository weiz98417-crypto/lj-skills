# 搜索模板库 — lj-efficiency-skill
> 执行方式：`python3 $SUITE_ROOT/anysearch/scripts/anysearch_cli.py search "<关键词>" --max_results 5`（默认；CLI 不可用时用 WebSearch/WebFetch）。

> Phase 1 自动化对标和 Phase 2 雷达验证时使用的搜索关键词模板。

## 工具验证搜索

雷达调用前，可用这些关键词辅助验证：

```
"[工具名] latest version 2026"
"[工具名] github stars community active 2026"
"[工具名] alternatives comparison 2026"
"[工具名] discontinued deprecated unmaintained"
"[工具名] pricing 2026"
"[工具名] pros cons review 2026"
```

## 自动化对标搜索

Phase 1 拆解工作流后，按用户岗位搜索：

```
# 通用模板
"[岗位名] AI automation workflow best practices 2026"
"[岗位名] 常见 AI 工具链 提效 案例 2026"
"[岗位名] repetitive tasks automation AI solution"

# 示例
"backend developer AI coding workflow automation 2026"
"product manager AI tools requirements writing 2026"
"电商运营 AI automation 商品上架 数据监控 2026"
"教研讲师 AI tools course design grading automation 2026"
```

## 案例匹配搜索

按用户画像搜索已落地的相似案例：

```
"[岗位名] [行业] AI efficiency case study 2026"
"[工具名] real world production usage [团队规模]"
"[自动化场景] before after ROI case study"
```

## 数据源判断搜索

Phase 0 未知系统时：

```
"[系统名] API CLI access integration"
"[系统名] REST API documentation"
"[系统名] MCP server"
"[系统名] data export format"
```

## 引用纪律（D1 数字纪律）

搜索结果进入交付物前按来源分级：**T1 官方/原始机构 > T2 权威报告 > T3 媒体/自媒体转述**（详见 `lj-skills/references/data-source-guide.md` 六）。

- 数字（效率、ROI、价格、版本）落库前：先有可回访 URL，重要来源用 `archive-source.sh` 存原文
- T3 只作线索，数字一律 T1/T2 兜底；兜不住 → 标"假设（待验证）"
- 可信度：≥2 独立源 → high；1 个 T1/T2 → medium；无源、仅 T3 或有数字无 url → low（口径见 data-source-guide 六）
