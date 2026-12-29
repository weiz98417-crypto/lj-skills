# 简历制作(HTML 生成 / QA / 导出)

> 来源:参照开源简历方法论(以本地语体重写)；模板为内置大厂极简 18 套(自包含,见 `templates/README.md`)。

## 原则

- **只读母版 + 用户副本**:模板全部只读,绝不直接改。生成的文件是用户专属副本,如 `张三-AI应用工程师-简历.html`(由用户指定文件名与存放位置)。
- 模板选择:默认 `templates/01-blue-line.html`(单栏高密度);岗位/页数对应 18 套一览,规则见 `templates/README.md`;找不到模板资源时用零依赖后备 `templates/resume-template.html`。
- **成稿只消费"已确认"**:`待确认` 只能出现在内部草稿(占位 `【待补】`),交付前必须确认或删除;`已过期`/`不采用` 不进入。消费前先读 `claims.md` 账本。
- **缺失字段只补问 3 个**最关键问题(目标岗位/页数/是否已有完整简历);使用者要求先出初稿时用 `待补充` 占位,不空等。
- 姓名/学校/公司/职位/时间/成果指标**不得捏造**,无法补齐就占位。

## 模板选择(18 套一览,详见 templates/README.md)

| 场景 | 推荐模板 | 说明 |
|---|---|---|
| AI/技术岗、内容较多(默认) | **01 蓝线单栏** | 项目与技术证据优先,单页高密度 |
| 产品 / 数据 / 设计 / 运营 / 售前 | 05 / 03·08 / 12 / 15 / 16 | 岗位匹配,弱化技术列 |
| 算法 / 学术 | 06 / 09 / 17 | 双页型,论文/排行可选 |
| 内容超单页 | 06 / 08 / 14 / 16 / 18 双页型 | 第一页先填实,第二页承接,不为结构过早分页 |
| 找不到模板资源 | 后备 `resume-template.html` | 简洁 A4 单栏,说明不保证 18 套复刻精度 |

正文字号走阶梯:**优先 10pt**,一页装不下时降到 **9.5pt(硬下限)**,再装不下就改双页——不靠把字越缩越小来换一页。交付前实测打印字号并写进 QA 产物(PDF/PNG + 实测 pt 数),不能只看屏幕上的样子。中文在 9.5pt 以下打印明显吃力,而一份没人读完的一页简历没有意义。

## 体裁档位与生成流程

按候选人经历厚度选档位，不再强行把多年经历压进单页：
- **`compact-1p`（1 页）**：校招或 1–3 年网申机筛，配合 `tailor-resume --profile compact-1p` 按 JD 自动排序裁剪；
- **`deep-2p`（2–3 页）**：3 年+ 社招深度实战，支持 `core_strengths`、`experience[].overview`、嵌套 `subprojects[]`（背景 / 分模块编号核心工作 / 结果）与 `skills_grouped`；
- **`dossier`（多页代表作说明书）**：通过 `render-portfolio --mode dossier` 生成背景/目标/周期/规模/核心成果/分域工作/结果/产品价值完整说明。

1. 盘点姓名/联系方式/城市/教育/工作与子项目/技能/目标岗位/输出要求（有代码仓可先跑 `career_cli.py scan-project` 提取工程资产实证）
2. 从账本读"已确认 + 适用当前岗"主张落稿;缺基线/分母的数字先跑 `career_cli.py benchmark-numbers` 逐数确认后再入账
3. 优先用确定性工作台生成：`python scripts/career_cli.py tailor-resume --master <master.json> --jd <JD> --profile compact-1p|deep-2p --template 01 --claims ~/.lj-skills/state-claims.json --out-html 姓名-岗位-简历.html --export-pdf 姓名-岗位-简历.pdf --export-md 姓名-岗位-简历.md [--redact]`（或直接 `render-resume`；默认移除预览类与示例证件照、硬拦截未确认嵌套 `claim_id` 与示例残留）。手工复制模板时同样只读母版，不直接改。
4. 涉及代表作展示时，额外生成作品集附件：`python scripts/career_cli.py render-portfolio --mode card|dossier --data <portfolio.json> --claims ~/.lj-skills/state-claims.json --out 姓名-作品集.html --export-pdf 姓名-作品集.pdf [--export-md 姓名-作品集.md]`。
5. 用户有真实照片则换上(提醒:照片比例要正常);没有就省略照片位（绝不保留 `fictional-resume-photo.png`）
6. 跑 Print + ATS 联合 QA：`python scripts/resume_qa.py 姓名-岗位-简历.html --profile compact-1p|deep-2p --min-body-font-pt 9.5 --min-font-pt 7.5 --jd <JD> --record-lessons`

## Print + ATS 联合 QA 清单(交付前必查)

- A4 尺寸、分页稳定,无多余空白页;非末页先填实
- **双档字号**：正文 P20 字号 `>= 9.5pt`，全局辅助标签最小字号 `>= 7.5pt`
- **ATS 阅读流**：大厂机筛通道优先单栏模板（如 `01`/`02`/`04`/`06`/`10`）；若选用侧栏/双栏（`05`/`08`/`13`/`14`/`16`），须查验 `resume_qa.py` 跨栏跳变告警并实测复制出的文本顺序；同时核验邮箱/手机号可正则抽取及 `--jd` 终稿关键词命中率
- 长姓名/邮箱/长链接/项目标题不溢出不遮挡;链接去掉追踪参数
- 照片比例正常,无拉伸压缩；模板示例文字（`示例科技公司`/`sample@example.com` 等）命中即阻断
- 中文字体可读;背景色开启后正常、关闭后仍可读
- 文字可选中、可复制(绝不能把截图当简历)
- **打印正文禁词**:导出 PDF 后跑 `python scripts/resume_qa.py <那份.pdf>`（内含 `print_clean.py`）,必须 exit 0。命中说明你把本该只在对话里出现的话(补齐前不写、未进账本、以毕业证为准、删本行…)当成简历内容印了出去,从正文删掉再跑一遍。脚本输出留成 QA 产物。

可用浏览器打印预览检查;打不开浏览器时写明"未完成自动 QA"并给人工检查步骤。禁词检查没有 PDF 时可退到 HTML 模式,但它不模拟 `@media print`,结论以 PDF 为准。

## 导出 PDF(零依赖)

浏览器 → 打印 → 另存为 PDF:推荐 Chrome/Edge、A4、背景图形开、页眉页脚关、缩放 100%。导出后抽查:工具栏与虚线不出现、页数符合(单页 1 张/双页 2 张)、文本可选中、关键域名可识别。

## 交付说明

默认交付:可编辑 `.html` 文件 + 使用的模板说明 + QA 结果 + 打印/导出方法。使用者要求同时改文字时,先走 `resume-guide.md`,把确认后的文字放进来,不改母版。
