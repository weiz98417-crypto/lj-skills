# 大厂极简简历模板库(18 套,自包含设计稿)

> 18 套壳文件内联共享 `frame/base.css` 后自包含,浏览器直接打开即见版式,**零依赖、无编辑器工具栏**(`frame/base.css` 为源码参考)。
> 照片位引用同目录 `fictional-resume-photo.png`(虚构示例照片);生成用户副本时替换为空或本人照片,并提醒替换。

## 18 套一览(序号 = 文件名前缀)

| # | 文件名(版式) | 示例内容角色 | 适用场景 |
|---|---|---|---|
| 01 | 01-blue-line.html(蓝线单栏) | AI 应用开发工程师·前端/智能体 | **默认**:AI/技术岗、单页高密度 |
| 02 | 02-band.html(色带单栏) | 企业管理培训生·商业分析 | 管理培训生/综合岗 |
| 03 | 03-english-wide-header-timeline.html | 数据分析师(双语) | 数据分析、英文简历 |
| 04 | 04-top-banner.html(顶部横幅) | 后端开发·云原生 | 技术岗、无照片位 |
| 05 | 05-gray-sidebar.html(灰底侧栏) | 产品经理·AI 产品 | 产品岗 |
| 06 | 06-black-timeline-2page.html | 算法工程师·推荐与搜索 | 算法岗、双页 |
| 07 | 07-right-rail.html(右侧栏) | 软件开发·全栈 | 全栈岗 |
| 08 | 08-band-2col-2page.html | 数据产品经理·智能分析 | 数据类、双栏 |
| 09 | 09-black-cards-2page.html | 算法/数据分析 | 算法/分析、卡片式 |
| 10 | 10-ribbon.html(彩带标题) | 算法工程师·AI 平台 | 平台/基建岗 |
| 11 | 11-gray-serif-split.html | 测试开发·质量平台 | 测试/QE 岗 |
| 12 | 12-centered-portfolio-2page.html | 交互设计师·数字产品 | 设计/作品集岗 |
| 13 | 13-black-compact-sidebar.html | 后端·分布式系统 | 后端岗、紧凑 |
| 14 | 14-blue-line-compact-2col-2page.html | 后端·机器学习平台 | 内容多的技术岗 |
| 15 | 15-band-modern.html | 运营策略·增长 | 运营/商务岗 |
| 16 | 16-dense-2col-2page.html | 解决方案工程师·企业服务 | 售前/方案岗 |
| 17 | 17-black-academic-2page.html | 算法·推荐系统与基础架构 | 学术/论文型算法岗 |
| 18 | 18-blue-line-compact-modern-2page.html | 后端·数据智能平台 | 内容多的技术岗(现代版) |

## 选择规则(简版)

1. 未指定 → 默认 01(单栏高密度,最稳)
2. 内容超单页 → 优先 06/08/14/16/18(双页型),第一页先填实
3. 岗位类型 → 产品 05 / 数据 03·08 / 设计 12 / 运营 15 / 解决方案 16 / 算法 06·09·17
4. 用户给参考截图/指定序号 → 始终以用户指定为准
5. **ATS 机筛友好度分级**：
   - **优先单栏（机筛最稳）**：`01`、`02`、`03`、`04`、`06`、`07`、`09`、`10`、`11`、`12`、`15`、`17`、`18`（无侧栏/双栏交错流，适合北森/Moka 等网申通道）
   - **侧栏/双栏（视觉分区强，网申需复核阅读流）**：`05`、`13`（侧栏 `layout-sidebar`），`08`、`14`、`16`（双栏 `layout-two-column`）；适合直邮面试官/内推，走机筛前建议跑 `resume_qa.py --jd <JD>` 复核跨栏跳变与文本抽取顺序。

## 使用方式

- **只读**:本目录模板与照片是母版,不直接修改
- 推荐通过 `python scripts/career_cli.py render-resume --data resume.json --template 01 --out 姓名-岗位-简历.html` 机械渲染（自动去 `design-preview` 与示例照片位，拦未确认主张与演示残留）
- 手工复制生成用户副本:复制对应 html → 替换 `<main>` 内容(教育/实习/项目/技能)→ 移除 `fictional-resume-photo.png` 或换本人照片 → 另存 `姓名-岗位-简历.html`
- 想全部重做内联:删掉壳内 `<style>` 段,恢复 `<link rel="stylesheet" href="frame/base.css">`,跑 `node inline-templates.mjs`
