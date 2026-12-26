# 搜索模板库 — lj-industry-skill
> 执行方式：`python3 $SUITE_ROOT/anysearch/scripts/anysearch_cli.py search "<关键词>" --max_results 5`（默认；CLI 不可用时用 WebSearch/WebFetch）。

> Phase 1-5 诊断过程中使用的搜索关键词模板。每个 Phase 强制搜索。

## Phase 1 行业定位搜索

```
"[行业名] AI adoption rate 2026 statistics"
"[行业名] digital transformation status 2026"
"[行业名] key trends AI investment 2026"
"[行业名] AI startup funding landscape 2026"
```

## Phase 2 痛点对标搜索

```
"[行业名] [细分领域] common pain points efficiency bottleneck 2026"
"[行业名] manual process cost benchmark"
"[行业名] labor cost structure automation opportunity"
```

## Phase 3 就绪度对标搜索

```
"[行业名] AI readiness assessment framework 2026"
"[行业名] [企业规模] AI deployment case number 2026"
"[行业名] data maturity AI prerequisite"
```

## Phase 4 场景推荐搜索

```
"[行业名] AI use case production deployment 2026"
"[行业名] AI implementation case study ROI 2026"
"[行业名] AI pilot project success story"
"[竞品公司名] AI deployment production 2026"
```

## Phase 4 竞争分析搜索

```
"[行业名] top AI use cases ROI ranking 2026"
"[行业名] competitor AI strategy 2026"
"[行业名] AI vendor comparison enterprise 2026"
```

## Phase 5 技术成熟度搜索

```
"[技术名] enterprise production deployment case study 2026"
"[技术名] vendor ecosystem enterprise support 2026"
"[技术名] enterprise pricing SLA 2026"
"[技术名] vs [替代技术] enterprise comparison 2026"
```

## 政策与合规搜索

```
"[行业名] [国家/地区] AI regulation policy 2026"
"[行业名] data compliance requirements AI"
"[行业名] government AI subsidy incentive 2026"
"[行业名] AI ethics guideline 2026"
```

## 权威数据优先（Phase 1 行业定位 / 政策扫描）

先查权威源（命中直接使用，见 `lj-skills/references/data-source-guide.md` 七）：

```
# 国家统计局新版数据发布库（data.stats.gov.cn，2026-03 升级）
# 三步走：树形导航 → 指标元数据 → 批量取值（UUID 标识；端点以站内接口文档为准，未实测按接入须知联调）
国统局: 工业企业利润率/分行业增加值 年度数据 按指标 UUID 查询

# 政策原文：只引原文不引转述（政府官网/部委文件）
site:gov.cn "[行业名]" AI 政策 2026

# 年度报告：公开 PDF，如 Stanford AI Index（hai.stanford.edu）
"Stanford AI Index 2026" AI adoption [行业]

# 其他未命中 → 兜底：anysearch 泛搜 + T1>T2>T3 分级（第六节）
```

## 数据源判断搜索

Phase 0 未知系统时：

```
"[系统名] API CLI access integration"
"[系统名] REST API documentation"
"[系统名] MCP server Claude Code"
"[系统名] data export CSV Excel format"
```
