# 企业数据源接入指南

> 被 Phase 0 数据源发现流程引用。每个系统记录：接入方式 → 安装/访问命令 → 能拿到的数据 → 对应诊断 Phase。
>
> 已知系统直接查表，未知系统实时搜索判断。
> 更新：2026-08-24

> ⚠️ **接入须知**：下表是**接入菜单**，不是"已验证清单"。绝大多数条目需要现场配置（token/OAuth/连接串/安装 MCP）后才真正可用，从未实测的条目以现场联调为准。**MCP/API 不可用一律走降级原则**：对话 + 文件上传 + 实时搜索（Phase 0 降级原则，不因数据缺失中断诊断）。表中所有引用进入交付物时须遵守第六节来源分级。
>
> **优先级**：同一系统有多种接入方式时，按 **导出 CSV > 官方 API > MCP/安装类** 取最低成本路径（IT 权限最小、零安装、合规风险最低）；具体步骤见第十节接入引导。

---

## 一、代码与工程（→ efficiency 诊断）

| 数据源 | 接入方式 | 命令 | 分析维度 | 对应 Phase |
|--------|---------|------|---------|-----------|
| GitHub | MCP | `npx -y @modelcontextprotocol/server-github`，需 `GITHUB_PERSONAL_ACCESS_TOKEN` | PR/Issue/Code Search/CI 状态 | efficiency P1 |
| GitLab Cloud | MCP | 官方 GitLab MCP，需 `GITLAB_PERSONAL_ACCESS_TOKEN` | 同上 | efficiency P1 |
| GitLab 自建 | CLI | `git log --stat --since="6 months ago"` + GitLab REST API `curl --header "PRIVATE-TOKEN: xxx"` | 提交热区、MR 审查流程、CI/CD 瓶颈 | efficiency P1 |
| Gitee | CLI | `git log` + Gitee OpenAPI `curl "https://gitee.com/api/v5/..."` | 同上 | efficiency P1 |
| Gitea | CLI | `git log` + Gitea REST API | 同上 | efficiency P1 |
| Bitbucket | CLI | `git log` + Bitbucket REST API | 同上 | efficiency P1 |
| Jira | MCP | Atlassian 官方 MCP（OAuth 2.1） | Sprint 流转、工单瓶颈、任务分布 | efficiency P1, industry P2 |
| Linear | MCP | 官方 Linear MCP（OAuth） | 同上 | efficiency P1 |
| Teambition | 导出 | 导出项目数据为 CSV | 任务分布、完成率 | efficiency P1 |
| 禅道 | 导出 | 导出 Bug/任务为 CSV | 同上 | efficiency P1 |
| Confluence | MCP | Via Archestra 或 Domain RAG MCP | 技术文档、架构决策记录 | efficiency P1, industry P1 |
| 语雀 | 导出 | 导出知识库为 Markdown | 同上 | efficiency P1 |

## 二、组织与流程（→ industry 诊断）

| 数据源 | 接入方式 | 命令 | 分析维度 | 对应 Phase |
|--------|---------|------|---------|-----------|
| 飞书 | MCP | `npm install -g cc-lark`，需 App ID + Secret | 文档、多维表格、日历、审批、通讯录 | industry P1-P2 |
| 飞书项目 | MCP | `npm install -g @supermoon/lark-project-mcp` | 工单/工作项 | industry P2 |
| 钉钉 | MCP | `npx mcp-dingtalk-bridge`，需 AppKey + AppSecret | 文档、审批、日历、待办、通讯录 | industry P1-P2 |
| 企业微信 | MCP | `npm install -g cc-wecom && wrc init`，需 Bot ID + Secret | 文档、日程、通讯录 | industry P1-P2 |
| 飞书文档 | MCP | `cc-lark` 子工具 | 流程文档、SOP、规范 | industry P2 |
| 钉钉文档 | MCP | `mcp-dingtalk-bridge` 子工具 | 同上 | industry P2 |
| Notion | MCP | 官方 Notion MCP | 知识库、流程、数据库 | industry P1-P2 |
| Teams | 导出/API | Microsoft Graph API `curl -H "Authorization: Bearer xxx"` | 团队结构、文件、日历 | industry P1-P2 |
| 北森 | 导出 | 导出组织/人事报表 CSV | 组织架构、人才数据、绩效 | industry P2 |
| Moka | 导出 | 导出招聘流程数据 CSV | 招聘效率、候选人转化漏斗 | industry P2 |
| 自研 OA | API/导出 | 视系统而定，通常 `curl` + REST API 或导出 CSV | 审批流、工单、报销模式 | industry P2 |

## 三、业务与财务（→ industry 诊断）

| 数据源 | 接入方式 | 命令 | 分析维度 | 对应 Phase |
|--------|---------|------|---------|-----------|
| 金蝶云星空 | 导出 | 导出进销存/财务 CSV | 成本结构、库存周转、应收应付 | industry P2-P3 |
| 金蝶 K/3 | 导出 | 同上 | 同上 | industry P2-P3 |
| 用友 U8 | 导出 | 导出财务/供应链 CSV | 同上 | industry P2-P3 |
| 用友 YonSuite | API | REST API `curl -H "Authorization: Bearer xxx"` | 同上 | industry P2-P3 |
| SAP S/4HANA | 导出或 MCP | Archestra 或导出 CSV | 全业务数据 | industry P2-P3 |
| SAP ECC | 导出 | 导出 CSV | 同上 | industry P2-P3 |
| Oracle ERP | 导出 | 导出 CSV | 同上 | industry P2-P3 |
| Salesforce | MCP | Via Archestra | 客户/销售漏斗/活动 | industry P2 |
| 纷享销客 | 导出 | 导出客户/商机 CSV | 销售效率、转化率 | industry P2 |
| 销售易 | 导出 | 同上 | 同上 | industry P2 |
| 用友财务 | 导出 | 导出财务报表 CSV | 费用结构、异常支出 | industry P2 |
| 金蝶财务 | 导出 | 同上 | 同上 | industry P2 |

## 四、数据基础设施（→ 两者共用）

| 数据源 | 接入方式 | 命令 | 分析维度 | 对应 Phase |
|--------|---------|------|---------|-----------|
| PostgreSQL | MCP | `npm install -g @adevguide/mcp-database-server`，需连接串 | 直接分析业务数据（只读） | efficiency P1, industry P2-P3 |
| MySQL | MCP | 同上，`db_type: "mysql"` | 同上 | 同上 |
| SQL Server | MCP | 同上，`db_type: "mssql"` | 同上 | 同上 |
| Oracle DB | MCP | 同上，`db_type: "oracle"` | 同上 | 同上 |
| SQLite | MCP | 同上或直接 `sqlite3 file.db` | 本地数据分析 | efficiency P1 |
| 阿里 DataWorks | 导出 | 导出数据报表 | 已有分析资产复用 | industry P3 |
| 网易有数 | 导出 | 同上 | 同上 | industry P3 |
| Tableau | 导出 | 导出视图数据 | 同上 | industry P3 |
| Power BI | 导出 | 导出报表数据 | 同上 | industry P3 |
| S3/OSS/MinIO | CLI | `aws s3 ls` / `mc ls`（minio client） | 非结构化数据（文档、日志、图片） | efficiency P1, industry P3 |
| Elasticsearch | CLI | `curl -X GET "localhost:9200/_search"` | 日志/搜索数据模式 | efficiency P1 |

## 五、行业特有系统（→ industry 诊断）

| 行业 | 数据源 | 接入方式 | 分析维度 |
|------|--------|---------|---------|
| 制造 | MES（西门子/富士通/海尔 COSMOPlat） | 导出 | 产线数据、OEE、质量指标 |
| 制造 | SCADA | 导出 | 设备传感器数据、运行状态 |
| 制造 | PLC 数据 | 导出（经 SCADA） | 实时工艺参数 |
| 医疗 | HIS（东华/卫宁/创业） | 导出 | 挂号、收费、临床数据 |
| 医疗 | LIS | 导出 | 检验报告、样本流转 |
| 医疗 | PACS | 导出 | 影像数据量和类型统计 |
| 金融 | 核心银行系统 | 导出 | 交易流水、账户、风控 |
| 金融 | 信贷/风控系统 | 导出 | 审批流程、违约率、授信模型 |
| 零售 | POS/收银系统 | 导出 | 销售明细、客流、客单价 |
| 零售 | 电商中台（淘宝/京东/有赞） | API（通常） | 交易、用户、商品、评价 |
| 物流 | TMS | 导出 | 运力、路线、时效、成本 |
| 物流 | WMS | 导出 | 库存、拣货效率、出入库量 |

---

## 六、来源分级与交叉验证（引用纪律）

**数字/事实进入交付物前，先对来源分级（T1 > T2 > T3），再定可信度：**

| 级 | 定义 | 示例 | 用法 |
|----|------|------|------|
| T1 | 官方/原始机构 | 政府官网、国家统计局、厂商官方产品文档/官方 PR、GitHub 官方仓库、原始论文 | 直接引用 |
| T2 | 权威报告/独立机构 | 艾瑞/IDC/Stanford AI Index 等年度报告、行业协会白皮书（标题+机构可查） | 引用；数字须有报告名+年份 |
| T3 | 媒体/自媒体/聚合转述 | 搜狐号、公众号、聚合文、厂商通稿 | **只作线索**，不可作为数字直接引用；任何数字需 T1/T2 兜底 |

**可信度（confidence）规则**（与知识库原子同口径）：

- `high`：≥2 个独立源（T1 或 T2）交叉一致
- `medium`：1 个 T1/T2 源
- `low`：无源或仅 T3，或有数字无 url → 数字必须标"假设（待验证）"

**用户侧数据（企业自己的系统/数字）**：以用户提供为准 + 注明"用户自述（未实证）"，与搜索来源分开标注，不混同。

---

## 七、权威数据源（外部宏观/行业/政策）

优先于泛搜索，命中直接使用：

| 源 | 怎么用 | 备注 |
|----|--------|------|
| 国家统计局新版数据发布库 | `https://data.stats.gov.cn` 官方 API；UUID 标识；三步走：树形导航 → 指标元数据 → 批量取值 | 官方公告确认 2026-03 升级上线（stats.gov.cn 公告）；免费权威宏观/行业指标 |

**国家统计局 API 调用示例（工作流；端点以站内接口文档为准，未实测）**：

1. 树形导航：年度 → 工业 → 规模以上工业企业主要指标，找到指标节点
2. 指标元数据：取该指标的 UUID、计量单位、更新时间
3. 批量取值：按 UUID 组合取数，形如 `https://data.stats.gov.cn/...massQuery...?id={uuid}`（**端点与 UUID 以站内"接口文档"页为准**——本行未实测，按上方接入须知以现场联调为准，联调成功后把实测端点回填此处）
| 地方开放平台 | 如深圳 `https://opendata.sz.gov.cn`（28 亿条/3850 接口） | 区域口径；国企/政府场景优先 |
| 政策原文 | 政府官网/部委文件（如工信部八部门《"人工智能+制造"专项行动方案》） | Phase 3.5 政策扫描；只引原文不引转述 |
| 年度报告 | Stanford AI Index（hai.stanford.edu，公开 PDF，年 4 月更新） | 每图表带 Source 标注，可直接仿照其引源格式 |

---

## 八、原文存档（重要来源留痕）

数字进入案例库/知识库前，先抓正文存档（搜索摘要会过期，原文可回访）：

```bash
bash $SUITE_ROOT/lj-skills/scripts/archive-source.sh "<URL>" "$HOME/lj-projects/<项目名>/sources" "<slug>"
```

- 走 anysearch CLI `extract`，存为 Markdown 原文：`{存档目录}/{日期}-{slug}.md`
- 抓取失败（站点限制/CLI 不可用）→ 退出 1 并提示：引用时按 T3 标记，或手动粘贴正文
- 升级可选：Crawl4AI（本地开源，`pip install crawl4ai`）/ Firecrawl（API）——多页/反爬场景；当前用 anysearch extract 零安装

---

## 九、时效 TTL 与重搜口径

| 数据类型 | TTL | 依据 |
|---------|-----|------|
| 政策/价格/竞品动态 | 7 天 | 变化快 |
| 宏观/行业指标 | 31 天 | 月度发布节奏 |
| 案例/效果数据 | 90 天 | 项目结果类 |
| 年度报告 | 365 天 | 年度发布周期 |

过期即重搜（radar 24h 缓存同口径的放宽版）；重搜结果与旧数据矛盾时，以最新为准并在交付物中标明双方。

*数据时效阈值登记于 `lj-skills/docs/glossary.md` 阈值表（D2 数字纪律）。*

---

## 十、接入引导与调试链（Phase 0 数据源接入用）

被 Phase 0 数据源发现收口为"✅ 接入"的源按此引导走。**引导是交互流程，不是丢一条命令**——每步都由用户确认结果。

### 最小配置 5 步

1. **安装**：按表中命令安装驱动/MCP（`npm i -g` / `npx` / `pip install`）
2. **凭证**：向用户要 token/AppKey/OAuth（说明用途与权限范围——只读优先，最小权限）
3. **授权**：完成 OAuth 或录入凭证，进入应用授权
4. **连通测试**：执行最小调用（列目录/查 1 条记录），确认返回正常
5. **采样**：抽取 10 行左右代表性数据 → 确认口径/字段/时间范围 → 写入 `state.data_sources`（status=connected）并启动抽取

### 失败诊断链（任一步失败，从上往下查）

- `命令不存在/404` → 未安装或包名变更 → 回第 1 步用实时搜索确认最新包名（按 T3 标记待验证）
- `认证失败/403` → 凭证过期、无 API 权限、IP 白名单 → 回第 2-3 步向用户/IT 确认权限范围；**两次失败即停**，转跳过（原因=权限不可得）
- `连通但返回空/报错` → 数据口径/租户/版本问题 → 回第 5 步换采样方式，三次无效即降级（方法=导出/文件）

### 降级出口

任何一步用户表示"不想折腾"→ 立即走 **⏭ 跳过**（写入原因+建议替代：该源改用文件上传/口述），不纠缠、不阻塞诊断。用户喊停 >1 次，全部遗留源直接批量跳过（记录为"用户拒绝接入"）。
