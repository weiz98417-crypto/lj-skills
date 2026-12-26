# 知识原子条目格式（atoms-2）

一行一条 JSON，存成 `.jsonl`。字段只为三件事服务：

1. **能回指原文**——哪家企业、什么场景、做了什么、结果原话怎么说、谁发布的、链接在哪、你哪天访问的。
2. **下结论前能判定**——这条撑不撑得住你要说的那句话，尤其是「这个数是这家企业自己报的，还是第三方测出来的」「能不能当成行业普遍水平」。
3. **放久了能淘汰**——什么时候该重新访问一次，出现什么情况这条就作废。

第 2 组里 `benchmark_use`（能不能当行业基准）这一列是这套格式存在的理由。这批素材最容易出的事故，
是把一家企业的自报成效讲成行业普遍水平——客户会拿这句话去立项、去定预算。所以每条原子在写下那一刻
就要把这个判定钉死，而不是等到对外输出时临场判断。

## 文件放在哪

| 文件 | 谁写 | 说明 |
|---|---|---|
| `atoms.jsonl` | 你自己 | 你补充的案例、数据、政策。按本格式追加到文件末尾。 |
| `atoms-official-samples.jsonl` | 蒸馏脚本生成，别手改 | 从 `references/cases-official-samples.md` 拆出来的 21 条官方实践样本原子。改了会在下一次跑 `scripts/distill_atoms.py` 时被覆盖，校验器也会报「与素材层对不上」。 |

技能运行时把这个目录下的 `.jsonl` 全部读进来（见 `lj-industry-skill/SKILL.md` 的 Phase 3.5 与 Phase 4）。

## 字段

一条都不能凭空填：**素材里没有的，写「未给量化效果」或「未给口径说明」这类明说没有的话，不要补一个看着合理的数字或来源。**

### 定位（必填）

| 字段 | 必填 | 含义 |
|---|---|---|
| `schema_version` | 是 | 固定 `atoms-2`。旧的 `atoms-1` 条目见下面「与旧格式的关系」。 |
| `id` | 是 | 全库唯一，对外引用案例时靠它回指。官方样本用 `zjtx-a01`…`zjtx-c03`：段号 + 段内序号，与素材层小节一一对应。 |
| `type` | 是 | `case`（企业案例）/ `data`（统计数字）/ `policy`（政策）/ `tech`（技术方案） |
| `industry` | 是 | 行业细分，照素材原文写（如 `纺织·袜业`） |
| `region` | 是 | 地区，照素材原文写（如 `绍兴（诸暨）`） |

### 能回指原文（必填）

| 字段 | 必填 | 含义 |
|---|---|---|
| `title` | 是 | 素材层里那条的小标题，逐字照抄（如 `案例 1：诸暨市卡拉美拉科技有限公司`） |
| `org` | 主体是企业时必填，否则 `null` | 企业名，照素材原文。**素材说「样本内未给工商全称」就连这句一起留着**，别自己补一个全称 |
| `scenario` | 是 | 对应场景 |
| `action` | 是 | 做了什么（素材里的举措描述） |
| `effect_kind` | 是 | `quantified`（素材给了量化效果）/ `not_quantified`（素材没给量化效果） |
| `effect_quote` | 是 | 效果原话，**逐字**来自素材层：`quantified` 时是素材用「」框住的那句；`not_quantified` 时照写 `该样本未给量化效果`。校验器拿它去素材层逐字比对，改一个字、加一个百分比都会被打回 |
| `caliber` | 是 | 口径：这个数是什么时候、按什么口径说的。照素材原文抄；素材没写就填 `未给口径说明` |
| `source_type` | 是 | 素材性质：`官方` / `权威报告` / `媒体` / `用户提供`。官方汇编里的企业自报数，要在这一列或 `caliber` 里写清「企业自报」「未独立审计」 |
| `publisher` | 是 | 发布方，照素材原文 |
| `published_on` | 是 | 素材发布时间或编制时间，`YYYY-MM` 或 `YYYY-MM-DD` |
| `accessed_on` | 是 | 你（或采集者）实际访问到它的日期，`YYYY-MM-DD` |
| `source_url` | 是 | 可回访链接。没有链接的条目不能当事实用 |
| `source_page` | 是 | 页码定位（PDF 样本写 `PDF第14页`）；素材没给页码时写 `未给页码` |
| `material_file` | 是 | 这些字段是从哪份素材层拆出来的（如 `references/cases-official-samples.md`），校验器按这一列去找逐字比对的对象 |
| `material_entry` | 是 | 素材层里那条的小标题原文，用来定位到具体那一条（与 `title` 相同即可） |

### 能判定（必填）

| 字段 | 必填 | 取值与判定作用 |
|---|---|---|
| `subject_scope` | 是 | `single_enterprise`（单一家企业）/ `region_cluster`（某地区某行业的集群统计）/ `industry_trend`（未点名主体的趋势转述） |
| `effect_basis` | 是 | 这个效果是谁测的：`single_enterprise_self_report`（企业自报）/ `official_regional_cluster_statistic`（官方集群统计）/ `trend_restated_unattributed`（趋势转述，未点名）/ `third_party_measured`（第三方测量或审计）/ `no_effect_reported`（素材没给效果） |
| `third_party_measured` | 是 | 布尔。素材写明「未独立审计」「未给第三方审计」的一律 `false` |
| `benchmark_use` | 是 | `no`（不能当行业基准，只能作同行对标线索）/ `regional_reference`（只能作该地区该行业的参考，且要带出处）/ `industry_baseline`（可当行业基准） |
| `benchmark_note` | 是 | 为什么这么判，照素材原文抄 |
| `org_exact` | 是 | 布尔。素材有没有给出确切企业主体名 |
| `publisher_verified` | 是 | 布尔。发布方在素材里是实打实印出来的，还是「未核实」 |
| `confidence` | 是 | `high`（≥2 个独立源交叉一致）/ `medium`（1 个官方或权威源且有链接）/ `low`（无链接、主体不确切、或只有趋势转述） |
| `blind_spot` | 是 | 这批素材覆盖不到什么，一句话（如 `本批全为制造业细分集群，政务/医疗/金融/教育/能源/物流无同类素材`）。给非制造行业找案例时，这一列决定你能不能引用这一条 |

**`benchmark_use` 的硬规矩**（校验器直接按这几条判）：

1. 填 `industry_baseline` → `third_party_measured` 必须为 `true`，且 `subject_scope` 不能是 `single_enterprise`。三家企业的自报数加起来也不是行业平均。
2. 填 `regional_reference` → `effect_basis` 必须是 `official_regional_cluster_statistic`，并且素材层那条自己写了「可作行业级参考」。
3. 素材层那条写「不能」「绝不可当行业平均」的 → 只能 `no`。校验器会拿素材层的原话来对账，你把原子改成 `industry_baseline` 也照样被打回（两处都对不上）。

### 能淘汰（必填）

| 字段 | 必填 | 含义 |
|---|---|---|
| `review_days` | 是 | 隔多少天必须重新访问一次。按 `lj-skills/references/data-source-guide.md` 的口径：政策与价格 7 天、宏观与行业 31 天、案例 90 天、年度报告 365 天 |
| `review_due` | 是 | `accessed_on` + `review_days`，由脚本算出并写死。校验器重算一遍，对不上就报错（防止有人手改日期让过期条目看起来还新） |
| `expire_if` | 是 | 失效条件清单（字符串数组）。官方样本这三条通用：链接复访失败即作废、超期未重访先转 `needs_recheck`、被讲成「行业平均/渗透率」即属误用 |
| `status` | 是 | `active` / `needs_recheck`（已过复核日，引用前必须重新访问）/ `retired`（已作废，不得再被引用） |
| `note` | 否 | 备注。素材层写明「只能证明这件事被做过、撑不住任何 ROI 或提效百分比断言」这类限制，写在这里 |

## 一条长什么样

```json
{"schema_version":"atoms-2","id":"zjtx-a01","type":"case","industry":"纺织·袜业","region":"绍兴（诸暨）","title":"案例 1：诸暨市卡拉美拉科技有限公司","org":"诸暨市卡拉美拉科技有限公司","scenario":"产品/工艺设计数字化（花型链条文件解析→远程下发袜机参数）","action":"信息化系统统一 BOM/工艺参数并自动解析花型链条文件生成设备指令","effect_kind":"quantified","effect_quote":"1分钟内即可完成20台智能袜机的参数同步，较传统人工调试效率提升80%","caliber":"样本编制于 2025-11（PDF 封面署期）；效果为该样本记载的改造后读数，未给第三方审计年份","source_type":"官方（地方主管部门/平台汇编）·企业自报效果口径（汇编收录、未独立审计）","publisher":"绍兴市经济和信息化局","published_on":"2025-11","accessed_on":"2026-10-05","source_url":"https://zjtx.miit.gov.cn/hy/...","source_page":"PDF第14页（PDF 物理页序，含封面）","material_file":"references/cases-official-samples.md","material_entry":"案例 1：诸暨市卡拉美拉科技有限公司","subject_scope":"single_enterprise","effect_basis":"single_enterprise_self_report","third_party_measured":false,"benchmark_use":"no","benchmark_note":"不能。这是单一企业的实践样本，只能作'某企业在这类场景做过、并如此自述其效果'的对标线索；不可升级成行业平均或渗透率。","org_exact":true,"publisher_verified":true,"confidence":"medium","blind_spot":"制造业细分集群；非制造行业无同类素材","review_days":90,"review_due":"2027-01-03","expire_if":["用 source_url 复访失败（404/超时/不是 PDF）→ 本条作废","accessed_on 起满 90 天未复访 → status 改 needs_recheck","被讲成行业平均/渗透率 → 属误用，本条只作同行对标线索"],"status":"active"}
```

## 自己补一条的流程

1. 把原文（网页、报告、公告）先存一份到 `lj-industry-skill-workspace/sources/`，或按 `lj-skills/scripts/archive-source.sh` 存档。
2. 逐字段抄，抄不到的写「未给量化效果」「未给口径说明」「未给页码」。
3. 判 `subject_scope` 与 `effect_basis`，再按上面三条硬规矩填 `benchmark_use`。
4. 追加到 `atoms.jsonl` 末尾（一行一条，别删已有内容）。
5. 跑一次校验，看它点不点名你：

```bash
python $SUITE_ROOT/lj-industry-skill/scripts/validate_atoms.py
# 只查你自己那份：--atoms references/user-knowledge-base/atoms.jsonl
```

## 校验器查什么、不查什么

**查**：三件事——① `effect_quote` 能不能在 `material_file` 那份素材层里逐字找到；② 必填字段缺哪个就点名哪条哪列；③ 标成 `industry_baseline` 的有没有第三方测量来源，以及原子有没有和素材层自己写的「能不能当行业基准」打脸。
另加两件机械账：`review_due` 与 `accessed_on + review_days` 对不对得上；`id` 有没有重复。

**不查**：素材层本身说的话是不是真的。校验器只能保证「你没改写素材层」，不能保证「素材层说的是事实」——
后者靠 `source_url` 回访和 `lj-skills/references/data-source-guide.md` 的来源分级。

**没有随机、没有「今天」参与判定**：同一份输入跑两次结果必须逐字节一样。要不要报「哪些条目已过复核日」
这条会随日期变化，所以它只在显式给出 `--as-of YYYY-MM-DD` 时才计算。

## 与旧格式（atoms-1）的关系

`atoms.jsonl` 里 2025 年那条 `demo_001` 是旧格式：`metrics` / `source` / `date` / `verified_at` / `url` 五个字段
在本格式里分别对应 `effect_quote` / `publisher` / `published_on` / `accessed_on` / `source_url`，
其余判定列（`subject_scope`、`effect_basis`、`benchmark_use`、`expire_if`）旧条目没有。
旧条目照旧可用，但校验器会把它们列进「缺 atoms-2 判定列」名单——**它那条数字是假设值、没有链接**，
本来就不能当数据引用，别为了让校验器闭嘴去补一个来源。
