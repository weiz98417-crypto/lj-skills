# 授权与来源（PUB-01 · 工信部 zjtx 行业数字化转型实践样本）

本文件与 `cases-official-samples.md` 同目录，履行 `oss-corpus-into-skill-references` 第 7 步的七项留痕。

## 1. 上游

- 平台栏目页：https://zjtx.miit.gov.cn/zxqySy/hyzx?type=szhpt （"全国中小企业数字化转型服务平台｜细分行业转型实践样本"，主办：工业和信息化部中小企业司 / zjtx 平台）
- 具体条目为**各地级市主管部门汇编的细分行业实践样本 PDF**，直链形如 `https://zjtx.miit.gov.cn/hy/<市+行业+中小企业数字化转型实践样本>.pdf`。
- License / 再分发结论：**平台与 PDF 均无明示 license 页；`robots.txt` 404（不等于允许批量抓取）**。政府公开作品按"可引用事实要点 + 保留原链"处理；**不把整篇 PDF 或全文转存进技能目录**，技能目录只放压缩改写后的事实要点、页码定位与原链。
- 判定（来自 `lj-career-skill-workspace/CORPUS-RESEARCH.md` PUB-01）：**可定向取料**。实测：直链 200、`application/pdf`；本次抽到的绍兴袜业样本 = 39 页 / 文本层约 1.6 万字 / 12 处"有限公司" / 7 处百分比，与调研记录一致。

## 2. 快照（非 git 渠道 → 用拓取清单代替 pinned commit）

- 采集日期：**2026-10-05**，方式：`urllib` GET（UA 伪装浏览器，Range 取头部即可确认 `application/pdf`）。
- 只读留存：`lj-industry-skill-workspace/sources/zjtx-hy/`
  - `pdf/` 11 份原 PDF（只读，不进技能目录，不分发）
  - `txt/` 逐页文本（pymupdf `get_text`，带 `【PAGE n】` 页标；供逐字回指审计）
  - `_listing_index.json` 栏目页 51 条 PDF 的解码文件名与直链（该页正文为 UTF-8；`downloadfj('...')` 参数是未百分号编码的中文文件名，需 `urllib.parse.quote` 后再取）
  - `snapshot.txt` 采集清单（URL + 页数 + 直链）
- 编码坑（实测）：栏目页 charset=UTF-8，用 gb18030 解会乱码；`/hy/*.pdf` 直链需对中文文件名做百分号编码。

## 3. 结构化索引读数

- 栏目页 51 条实践样本；本批**逐页解析 11 份**（袜业/智能机器人/半导体/生物药品/先进硬质材料/灯饰照明/乳制品/化学药品原料药/运动休闲服装/白酒/中药饮片）。
- 抽取到 `典型案例` 代码块共 82 段；其中"企业名 + 至少一个百分比成效"可核的 51 段。
- 最终入 `cases-official-samples.md`：**14 条带量化效果 + 4 条仅定性 + 3 条宏观/行业级（含 1 条趋势转述）**；全部带 PDF 页码与可回访直链。

## 4. 上游自述的搬运纪律（我们沿用）

- zjtx 平台与 PDF 未写搬运条款；按政务公开信息的通用底线执行：**只取事实要点、逐条给原链、任一单一来源的连续原文引用不超过一句、不整篇转存、不做全量镜像/爬虫**。
- 效果句以样本原文逐字回指（见审计），举措/场景描述为压缩改写。

## 5. 更上游：效果数字的口径

- 这些 PDF 是**地方主管部门汇编**（source_type = 官方）。但其中的企业改善%是**样本收录的企业自报成效**，属"官方汇编·企业自报口径"——可回访、**未经独立审计、不给改造前绝对基线与统计口径**。
- 因此：**单个企业样本不得升级成"行业平均/渗透率"**；只有宏观节里的"地区×行业"级官方统计可在带出处前提下作行业级参考，且仍非全国口径。

## 6. 本地留存与只读约定

- 原 PDF 与逐页文本只存工作区 `sources/zjtx-hy/`，视为只读；技能 `references/` 目录内**不含任何 PDF 或全文**，仅事实要点 + 页码 + 直链。
- 未触碰任何 `*-workspace/skill-snapshot*` 基线目录、`v283-suite-round/`、以及其它技能目录。

## 7. 刷新做法

- 重访栏目页枚举最新 51（或更多）直链，比对文件名与 `Last-Modified`；对引用的每个 PDF 直链记状态码，政务站改版频繁——**原链 404 率要落进 `cases-official-samples.md` 的新鲜度节**。
- 重跑搬运审计 `lj-industry-skill-workspace/official_samples_audit.py` 并与本版数值对比（本版：逐字回指 17/17=100%，URL 可达 11/11，WebFetch 通道对政府 PDF 仅返回二进制头、正文取本地 pymupdf）。
- 调研出处：`lj-career-skill-workspace/CORPUS-RESEARCH.md` PUB-01（2026-10-05 判定可定向取料）。
