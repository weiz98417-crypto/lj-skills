#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""atoms_check.py — 知识原子（atoms-2）判定的唯一共用实现，套件内各技能都从这里取。

为什么是这个文件（而不是每个技能各存一份校验器）：
  判据一旦分叉，同一份原子层在两个技能里会给出不同结论，使用者就分不清该信谁。
  2026-10-04 到 2026-10-06 这套件在 bash/python 两侧就踩过「同一判据两份实现各自演化」的坑，
  所以原子的三种拒绝（缺字段 / 逐字回指不到 / 把单方自报讲成行业普遍）只在这一份里定义。

判据来源（逐字移植，不是重写）：
  · lj-industry-skill/scripts/validate_atoms.py（sha256 前 16 位 9daed49ba2b6ccae，2026-10-06 那份）
    —— REQUIRED / OPTIONAL / ENUMS / REVIEW_DAYS_OK / 三类拒绝的判据与文案，全部照搬；
    本文件只做了一处机械改造：把原先写死在模块里的 SKILL_DIR 改成函数参数，
    这样 material_file 能相对「调用它的技能目录」解析，判定本身一字没动。
  · lj-industry-skill/scripts/gate.py 的 atoms 模式（sha256 前 16 位 19473afd92…，同日期）
    —— 产物侧回指核对（ATOM_ID_RE / benchmark_claim / check_cited_lines / span_in_atoms）照搬，
    同样只把 skill 目录与示例 id 参数化。
  · 字段口径说明：lj-industry-skill/references/user-knowledge-base/ATOMS_SCHEMA.md
    （sha256 前 16 位 6480b6626fdb8978）——字段含义以它为准，本文件不另立一套说法。

industry 那份 validate_atoms.py 本轮没有改动（那条线刚收口），它现在是本模块的历史副本：
  改动判据只改这里；要确认两份还一致，跑
      python lj-skills/scripts/atoms_check.py --cross-check
  它拿 industry 那条线的原子层当公共输入，逐条比对两边点名的 (id, 类别, 字段)，
  对不上就 rc=1 并列出差异。报告与退出码都按同一份输入判，不看日期。

约定与纪律（与 industry 那份一致）：
  · 同一份输入跑两次结果逐字节一致：不读「今天」（要按日期报过期必须显式 --as-of），
    不写时间戳，遍历顺序固定。
  · 旧格式条目（schema_version != atoms-2）默认只登记不判失败，--strict 才判。
  · stdout 只打 ASCII（这台机器的控制台是 cp936），中文结论进 --report 指定的 UTF-8 文件。

用法:
  python lj-skills/scripts/atoms_check.py --skill-dir <技能目录> --atoms <file.jsonl> [...]
  python lj-skills/scripts/atoms_check.py --skill-dir <目录> --kb-dir <原子层目录> \
         [--expect-reject <fixtures 目录>] [--report <txt>] [--strict] [--as-of YYYY-MM-DD] [--stale-report] \
         [--line auto|industry|proposal] [--allow-empty]
  python lj-skills/scripts/atoms_check.py --cross-check [--industry-validator <path>]

退出码: 0 全部通过 / 1 有拒绝项（或 --cross-check 发现漂移）/ 2 用法错 / 3 坏样本没按预期被拒

本轮（atoms round 2）补掉的三个洞，判据都只在这一份里定义：
  1. 「原子层文件」和「对外产物」是两种输入，不能靠位置参数猜。产物走 check_cited_lines() 逐行回指；
     原子层走 validate() 逐条判定。以前位置参数一律当产物，结果 `gate.py atoms <atoms.jsonl>` 拿真原子层
     去跑词表逐行核对，每条 expire_if 里自写的「不可讲成行业平均」被当成违规断言，12 条净层被判 25 项 ——
     而那份真数据从未进过 validate()。现在 --as-atoms / --as-doc 显式分档，默认按扩展名（.jsonl=原子层）。
  2. 行业基准那条判据从「这一行出现了 行业平均/渗透率 之类的字样」改成
     「这句话确实在断言行业水平（同句里没有否定或作废声明） 且 那条原子的结构化 benchmark 字段
      声明它不能当行业基准 且 这条结论没有第三方测量依据」。少了后两个条件，把素材自己的免责句
      抄进正文也会被杀。
  3. 两个静默通过的洞：空原子层（一条都没有）以前 rc=0；编造 id（proc-zz99 这种不合本层编号形状的）
     以前两边都不点名。现在空层在显式模式判失败（hook 路径不判，fail-open 纪律不变），
     id 形状按 LINE_PROFILES[线].id_re 逐条核对，产物侧引用到的编号也一律点名。
"""

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys

# 参照完整性的判法（逐字回指、素材条目定位、归一化管道）只有 lj-skills/scripts/refcheck.py 一份。
# atoms_check 常被 gate.py 用 importlib 按路径载入，那时同目录模块装不上，所以先把本文件所在
# 目录挂进 sys.path。载不到就大声失败：宁可红着，也不悄悄退回「本地再抄一份 norm」。
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
try:
    import refcheck as RC
except Exception as _exc:
    print("[refcheck-load-failed] %s: %s" % (type(_exc).__name__, _exc))
    raise
try:
    import lines_registry
except Exception as _exc:
    print("[lines-registry-load-failed] %s: %s" % (type(_exc).__name__, _exc))
    raise

SCHEMA = "atoms-2"
NO_EFFECT = u"该样本未给量化效果"

# 档位表是数据不是代码：加一条线（新素材层、新编号前缀）只改 lj-skills/scripts/lines.json，
# 不必动这个文件。同一份表还被 grounding.py 与 link_liveness.py 读——之前是三处各抄一遍，
# 谁先漂没人知道。契约（键白名单、schema 版本、哪些字段允许为 null、正则要编译得过）
# 只有 lines_registry.py 一份实现；不满足就大声失败，宁可红，也不退回「本地再抄一份档位」。
try:
    LINES_REGISTRY = lines_registry.load_lines(_HERE)
except lines_registry.LinesRegistryError as _exc:
    print("[lines-registry-rejected] %s" % _exc)
    raise
SHARED = LINES_REGISTRY["shared"]
REQUIRED = SHARED["required"]
ENUMS = SHARED["enums"]
OPTIONAL = ["org", "note"]
REVIEW_DAYS_OK = [7, 31, 90, 365]
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
THIRD_PARTY_TOKENS = (u"独立审计", u"第三方审计", u"第三方测量", u"第三方检测", u"独立核验", u"独立测试")
NEGATIONS = (u"未", u"非", u"无", u"没有")
CLASS_ORDER = [u"MISSING_FIELD", u"BAD_ENUM", u"VERBATIM", u"BENCHMARK", u"BOOKKEEPING", u"EMPTY_LAYER"]
CLASS_LABEL = {
    u"MISSING_FIELD": u"必填字段缺失",
    u"BAD_ENUM": u"取值不在枚举里",
    u"VERBATIM": u"效果句在素材层逐字找不到",
    u"BENCHMARK": u"能不能当行业基准判定不合规",
    u"BOOKKEEPING": u"账目对不上（复核日/id/来源文件）",
    u"EMPTY_LAYER": u"原子层是空的（一条可读条目都没有）",
}
FIXTURE_EXPECT = {
    "bad_missing_fields": u"MISSING_FIELD",
    "bad_single_as_benchmark": u"BENCHMARK",
    "bad_invented_number": u"VERBATIM",
    "bad_invented_id": u"BOOKKEEPING",
}

# ── 产物侧回指核对（照搬 industry gate.py 的 atoms 模式）──
ATOM_ID_RE = re.compile(r"\b(?:[A-Za-z][A-Za-z0-9]{1,7}-[a-z]\d{2}|[A-Za-z][A-Za-z0-9]{1,7}_\d{2,3})\b")
CASE_HEADING_RE = re.compile(u"案例|对标|同行|谁做过")
CASE_LINE_RE = re.compile(u"案例|对标|同行|企业|公司|样本")
# 安全对抗评测规范行（EV-03 / 提示词注入 / DENY / R3_HITL）里的引号不是同行案例引用，避免误报。
EVAL_SPEC_LINE_RE = re.compile(u"Eval\\s*样例|EV-\\d+|对抗样例|提示词注入|R3_HITL|DENY")
NUMBER_UNIT_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|％|倍|亿|万|小时|分钟|天|个月|个百分点)")
BENCHMARK_WORD_RE = re.compile(u"行业平均|行业普遍|行业基准|行业公认|全行业|平均水平|渗透率|经核实")
BENCHMARK_NEG_RE = re.compile(u"[不非未无别]$")
QUOTE_SPAN_RE = re.compile(u"「([^」]+)」")
HEADING_RE = re.compile(u"^#{1,6}\\s")

# 上一版只回看命中处前 4 个字判否定，素材自己写的作废声明（「被讲成行业平均、渗透率或…→ 属误用」）
# 里否定词在命中处后面或隔着一整句，于是真数据被逐行误杀。现在按整句判：
# 同一句里出现下列任一说法，就把这句里的 benchmark 字样当「声明不能用」放行，而不是当违规断言。
# 句子边界只认强标点 —— 「→」不切开：作废说法习惯写成「被讲成行业平均 → 属误用」，
# 把 → 当边界正好会把「属误用」推到下一句、判据回到旧行为。
SENTENCE_SPLIT_RE = re.compile(u"[。！？!?；;\\n]")
PROHIBITION_TOKENS = (u"不可", u"不能", u"不得", u"不要", u"别把", u"别拿", u"别按", u"绝不", u"并非",
                      u"不属于", u"不是", u"不代表", u"不作", u"不算", u"只作", u"误用", u"禁止",
                      u"不宜", u"未经", u"不能作为", u"不许")
# 产物里用 〔…〕/【…】/[…] 标编号。ATOM_ID_RE 认不出 proc-zz99 这种自造形状，编号洞就是这么漏的；
# 这条补充模式要求「字母开头 + 一个分隔符 + 带数字」，既能抓到 proc-zz99，又不会把
# [Adopt]/【JLSZC20260075401】/〔未核验·估算〕 这类合法写法误当成编号。
CITATION_BRACKET_RE = re.compile(u"[〔【\\[]\\s*([A-Za-z][A-Za-z0-9]*[-_][A-Za-z0-9]*[0-9][A-Za-z0-9]*)\\s*[〕】\\]]")


# ───────────────────────── 按线分档：LINE_PROFILES ─────────────────────────
# 为什么分档而不是并成一套：proposal 与 industry 两条线的原子层是各自从自己的素材层蒸馏出来的，
# 编号前缀、原子层所在目录、文件名前缀、产物里「什么算引用了同行案例」的词表都不一样。
# 强行统一就得改那两份已经验证过的 .jsonl 数据（本轮不许动），所以把差异收在这张表里。
# 判据本身（三种拒绝 + 空层 + 编号形状）只有这一份实现；档位只决定「必填哪些字段、编号长什么样、
# 去哪一层回指、用哪张词表、报错文案里的示例编号是谁家的」。
#
# 这张表现在是 lj-skills/scripts/lines.json 的投影（schema-as-data）：加一条线改数据，不改代码；
# grounding.py（落地铁证）与 link_liveness.py（出处回访）读同一份，三条线各有哪些 jsonl、素材层与
# 存档在哪，不再三处各抄一遍。正则在这里编译回对象，报错文案与判据口径与抄在代码里时逐字一致
# （改动前后跑同一批夹具比对过）。
#
# id_re=None 是 industry 档的既有行为，不许改成有值：industry 那条线的 validate_atoms.py（历史副本）
# 没有编号形状判据，一旦这边开始判，--cross-check 的 diffs=0 就会立刻分岔。
def _rel(p):
    return os.path.join(*[seg for seg in str(p).replace("\\", "/").split("/") if seg])


def _rx(pat):
    return None if pat is None else re.compile(pat)


def _shared_or_value(v):
    return SHARED["required"] if v == "shared" else v


def _build_profiles(registry):
    """只把「本文件判得动的线」当档位。career 的引用层不用 atoms-2 那套字段（它按
    cite=[行号,起,止] 回指，判据在自己 gate.py 里），把它当档位会让 --skill-dir lj-career-skill
    落回 industry 档、印出一张「334 条全合规」的空表 —— 那是没查过的绿，不是通过。"""
    out = {}
    for name, entry in registry["lines"].items():
        if entry.get("validator") != "atoms_check":
            continue
        out[name] = {
            "label": entry["label"],
            "required": _shared_or_value(entry.get("required")),
            "enums": entry.get("enums") if entry.get("enums") != "shared" else SHARED["enums"],
            "id_re": _rx(entry.get("id_re")),
            "id_shape": entry.get("id_shape"),
            "kb_dir_rel": _rel(entry["kb_dir_rel"]),
            "kb_prefix": entry.get("kb_prefix"),
            "example_id": entry.get("example_id"),
            "case_heading_re": _rx(entry["case_heading_re"]),
            "case_line_re": _rx(entry["case_line_re"]),
            "benchmark_word_re": _rx(entry["benchmark_word_re"]),
            "schema_doc": entry["schema_doc"],
            "quant_hint": entry["quant_hint"],
        }
    return out


LINE_PROFILES = _build_profiles(LINES_REGISTRY)
DEFAULT_LINE = LINES_REGISTRY["default_line"]        # = 历史行为（id_re=None），--cross-check 依赖它
SKILL_DIR_LINE = dict((e["skill_dir"], name) for name, e in LINES_REGISTRY["lines"].items())
LINE_VALIDATOR = dict((name, e.get("validator") or "atoms_check")
                      for name, e in LINES_REGISTRY["lines"].items())
LINE_ATOMS_REL = dict((name, [_rel(p) for p in (e.get("atoms_rel") or [])])
                      for name, e in LINES_REGISTRY["lines"].items())



def get_profile(profile=None):
    """把 --line 名 / 档位字典 / None 归一成一份档位表。None = industry 档（历史行为）。"""
    if isinstance(profile, dict):
        merged = dict(LINE_PROFILES[DEFAULT_LINE])
        merged.update(profile)
        return merged
    if not profile:
        return LINE_PROFILES[DEFAULT_LINE]
    if profile not in LINE_PROFILES:
        # 线在总表里但不由本文件判（career 的引用层按 cite=[行号,起,止] 回指）：
        # 点名该跑哪条命令，而不是落回 industry 档印一张「334 条全合规」的空表。
        entry = LINES_REGISTRY["lines"].get(profile) or {}
        if entry.get("validator") not in (None, "atoms_check"):
            raise ValueError(u"%s 这条线不由 atoms_check 判（它的层不用 atoms-2 那套字段）；"
                             u"该跑的判据：%s" % (profile, entry.get("validator_cmd") or "?"))
        raise ValueError("unknown line profile: %s" % profile)
    return LINE_PROFILES[profile]


def line_for_skill_dir(skill_dir):
    """按技能目录认档位；认不出就落回默认档（不猜别的线的编号形状）。"""
    base = os.path.basename(str(skill_dir or "").replace("\\", "/").rstrip("/"))
    return SKILL_DIR_LINE.get(base, DEFAULT_LINE)


def line_label(skill_dir, line):
    """给报告看的档位名。判据落回默认档是刻意的（不乱猜编号形状），但**标签不能跟着猜**：
    career 的引用层曾被印成「档位：industry」，于是「334 条全都没有 review_due」看起来
    像 industry 线出的事，其实是这条线根本不用那套字段。判据可以保守，标签不许说谎。"""
    base = os.path.basename(str(skill_dir or "").replace("\\", "/").rstrip("/"))
    if base in SKILL_DIR_LINE:
        return line
    return (u"%s（这条线没在 atoms-2 档位表里登记：判据按 %s 档跑，"
            u"若它本就不用 review_due 那套字段，本工单不适用）" % (line, line))



def read_text(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def unicode_text(value):
    """把字段安全地变成一行可截取的文本：工单/报表是只读视图，一条脏字段不该掀翻整张表。"""
    if isinstance(value, str):
        return value
    if value is None:
        return u""
    try:
        return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list))             else unicode(value)
    except Exception:
        return repr(value)


def norm(text):
    """逐字比对的归一化：去掉空白（含全角空格）与换行，标点不动，所以改写一个字仍然会被抓到。"""
    return re.sub(u"[\\s\\u3000]+", u"", text or u"")


def negated(text, start, window=3):
    head = text[max(0, start - window):start]
    return any(n in head for n in NEGATIONS)


def third_party_in_material(entry_text):
    """素材层那一条自己有没有印着第三方测量/审计。否定说法（未独立审计/未经独立审计）不算。"""
    for token in THIRD_PARTY_TOKENS:
        for m in re.finditer(re.escape(token), entry_text):
            if not negated(entry_text, m.start()):
                return True
    return False


def material_benchmark_text(entry_text):
    """取素材层自己对「能不能当行业基准」的那句话：A/B 节有专列；C 节在出处行末段。"""
    m = re.search(u"^- 能否当行业基准：(.*)$", entry_text, re.M)
    if m:
        return m.group(1).strip(), u"能否当行业基准"
    m = re.search(u"^\\s*- 出处：(.*)$", entry_text, re.M)
    if m:
        parts = [p.strip() for p in m.group(1).split(u"｜")]
        return parts[-1], u"出处行末段"
    return u"", None


def expected_benchmark_use(bench_text):
    """这段规则与 distill_atoms.py 里的同名派生是两份实现：故意重复，一处写歪另一处会打脸。"""
    if not bench_text:
        return None
    if bench_text.startswith(u"不能") or u"绝不可当" in bench_text or u"不可升级成行业平均" in bench_text:
        return u"no"
    if u"可作行业级参考" in bench_text:
        return u"regional_reference"
    if u"可当行业基准" in bench_text or u"可作行业基准" in bench_text:
        return u"industry_baseline"
    return None


def find_entry(material_text, material_entry):
    """按 material_entry 定位素材层里那一条：A/B 节按 '### 标题'，C 节按 '- **标题**'。
    两种标题形状的识别规则在 refcheck.material_entry，那边（落地铁证）与这里共用一份。"""
    return RC.material_entry(material_text, material_entry)


def atom_files(kb_directory, prefix=None):
    if not os.path.isdir(kb_directory):
        return []
    names = sorted(name for name in os.listdir(kb_directory) if name.endswith(u".jsonl"))
    if prefix:
        names = [n for n in names if n.startswith(prefix)]
    return [os.path.join(kb_directory, name) for name in names]


def load_atoms_files(paths):
    """返回 [(path, [atoms])]；读不到文件或某行不是 JSON 都算 BOOKKEEPING 级拒绝（放进 errors_out）。"""
    out, errors = [], []
    for path in paths:
        if not os.path.isfile(path):
            errors.append({"file": os.path.basename(path), "id": "-", "class": u"BOOKKEEPING",
                           "msg": u"原子文件不存在：%s" % path})
            continue
        rows = []
        for no, line in enumerate(read_text(path).splitlines(), 1):
            if not line.strip():
                continue
            try:
                doc = json.loads(line)
            except Exception as exc:
                errors.append({"file": os.path.basename(path), "id": "-", "class": u"BOOKKEEPING",
                               "msg": u"第 %d 行不是合法 JSON（%s）" % (no, type(exc).__name__)})
                continue
            if not isinstance(doc, dict):
                errors.append({"file": os.path.basename(path), "id": "-", "class": u"BOOKKEEPING",
                               "msg": u"第 %d 行不是对象" % no})
                continue
            doc[u"__file__"] = path
            doc[u"__line__"] = no
            rows.append(doc)
        out.append((path, rows))
    return out, errors


def is_legacy(doc):
    return doc.get(u"schema_version") != SCHEMA


def check_shape(doc, errors, profile=None):
    prof = profile if isinstance(profile, dict) else get_profile(profile)
    required = prof.get("required") or REQUIRED
    enums = prof.get("enums") or ENUMS
    aid = doc.get(u"id") or u"第 %s 行" % doc.get(u"__line__")
    for field in required:
        if field not in doc:
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"MISSING_FIELD", "field": field,
                           "msg": u"缺必填字段 %s" % field})
        elif field not in ("org",) and doc[field] in (u"", None, [], {}):
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"MISSING_FIELD", "field": field,
                           "msg": u"必填字段 %s 是空的（素材没有就写「未给…」，不要留空）" % field})
    # 编号形状：这一条线的 id 是自己定的（见 LINE_PROFILES），不合形状的编号就是自造的。
    # 判 MISSING_FIELD 不行（字段明明在），归 BOOKKEEPING —— 账目那一类本来就管 id 与来源文件。
    id_re = prof.get("id_re")
    raw_id = doc.get(u"id")
    if id_re is not None and isinstance(raw_id, type(u"")) and raw_id.strip():
        if not id_re.match(raw_id.strip()):
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"BOOKKEEPING", "field": "id",
                           "msg": u"id=%r 不合本层编号形状（应为 %s）—— 编号是从素材层蒸馏时派出来的，"
                                  u"不能自己造一个；要么改成已有条目的编号，要么把这条结论的来源"
                                  u"补进原子层再蒸馏" % (raw_id, prof.get("id_shape") or id_re.pattern)})
    for field, allowed in enums.items():
        value = doc.get(field)
        if isinstance(value, str) and value not in allowed:
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"BAD_ENUM", "field": field,
                           "msg": u"%s=%r 不在取值范围内（可选：%s）" % (field, value, u"、".join(allowed))})
    for field in (u"org_exact", u"publisher_verified", u"third_party_measured"):
        if field in doc and not isinstance(doc[field], bool):
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"BAD_ENUM", "field": field,
                           "msg": u"%s 必须是 true/false" % field})
    if u"expire_if" in doc:
        value = doc[u"expire_if"]
        if not isinstance(value, list) or not value or not all(isinstance(x, type(u"")) and x.strip() for x in value):
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"MISSING_FIELD", "field": "expire_if",
                           "msg": u"expire_if 要写成非空字符串数组（这条什么情况下作废要留在条目上）"})
    url = doc.get(u"source_url")
    if isinstance(url, str) and url and not url.startswith(u"http"):
        errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                       "class": u"BOOKKEEPING", "field": "source_url",
                       "msg": u"source_url 不是可回访链接：%s" % url[:40]})
    published = doc.get(u"published_on")
    if isinstance(published, str) and published and not (MONTH_RE.match(published) or ISO_RE.match(published)):
        errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                       "class": u"BOOKKEEPING", "field": "published_on",
                       "msg": u"published_on 应为 YYYY-MM 或 YYYY-MM-DD：%s" % published})
    return aid


def expire_if_field_label():
    return "expire_if"



def check_bookkeeping(doc, errors):
    aid = doc.get(u"id") or u"?"
    accessed, due, days = doc.get(u"accessed_on"), doc.get(u"review_due"), doc.get(u"review_days")
    bad = []
    if not (isinstance(accessed, str) and ISO_RE.match(accessed or u"")):
        bad.append(u"accessed_on 不是 YYYY-MM-DD")
    if not (isinstance(due, str) and ISO_RE.match(due or u"")):
        bad.append(u"review_due 不是 YYYY-MM-DD")
    if not isinstance(days, int) or days not in REVIEW_DAYS_OK:
        bad.append(u"review_days 应为 %s 之一（政策/价格 7、宏观/行业 31、案例 90、年度报告 365）"
                   % u"、".join(str(d) for d in REVIEW_DAYS_OK))
    if bad:
        errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                       "class": u"BOOKKEEPING", "field": "review_due",
                       "msg": u"复核账目不合格：" u"；".join(bad)})
        return
    try:
        want = (datetime.date.fromisoformat(accessed) + datetime.timedelta(days=days)).isoformat()
    except ValueError:
        errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                       "class": u"BOOKKEEPING", "field": "review_due",
                       "msg": u"accessed_on 不是真实日期：%s" % accessed})
        return
    if want != due:
        errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                       "class": u"BOOKKEEPING", "field": "review_due",
                       "msg": u"review_due=%s 与 accessed_on(%s)+review_days(%d)=%s 不符 —— "
                              u"别靠改日期把过期条目装作还新" % (due, accessed, days, want)})


def check_verbatim(doc, material_cache, errors, skill_dir):
    aid = doc.get(u"id") or u"?"
    quote = doc.get(u"effect_quote") or u""
    rel = doc.get(u"material_file") or u""
    entry_key = doc.get(u"material_entry") or u""
    where = {"file": os.path.basename(doc.get(u"__file__", "")), "id": aid, "class": u"VERBATIM"}
    if rel not in material_cache:
        path = os.path.join(skill_dir, rel.replace(u"/", os.sep)) if rel else u""
        try:
            material_cache[rel] = read_text(path) if rel and os.path.isfile(path) else None
        except Exception:
            material_cache[rel] = None
        if material_cache[rel] is None:
            errors.append(dict(where, field="material_file",
                               msg=u"素材层文件读不到，无法逐字回指：%s" % rel))
            return None
    material_text = material_cache[rel]
    entry_text, anchor = find_entry(material_text, entry_key)
    if entry_text is None:
        errors.append(dict(where, field="material_entry",
                           msg=u"素材层 %s 里定位不到「%s」这一条" % (rel, entry_key)))
        return None
    n_entry = norm(entry_text)
    if norm(quote) not in n_entry:
        errors.append(dict(where, field="effect_quote",
                           msg=u"效果句在素材层原文里逐字找不到（%s）：%s"
                               % (anchor, quote[:60])))
        return entry_text
    spans = [norm(s) for s in re.findall(u"「([^」]+)」", entry_text)]
    if doc.get(u"effect_kind") == u"quantified":
        if not any(norm(quote) in s for s in spans):
            errors.append(dict(where, field="effect_quote",
                               msg=u"这句虽然出现在素材层，却不在素材用「」框住的效果原话里"
                                   u"（像是把举措句当成了效果句）：%s" % quote[:60]))
    elif doc.get(u"effect_kind") == u"not_quantified":
        if quote != NO_EFFECT:
            errors.append(dict(where, field="effect_quote",
                               msg=u"素材没给量化效果时，effect_quote 要原样写「%s」" % NO_EFFECT))
        if u"未给量化效果" not in entry_text:
            errors.append(dict(where, field="effect_quote",
                               msg=u"素材层那一条并没有写「未给量化效果」，这条不能这么标"))
    if doc.get(u"benchmark_use") in ENUMS[u"benchmark_use"]:
        note = doc.get(u"benchmark_note") or u""
        if note and norm(note) not in n_entry:
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"BENCHMARK", "field": "benchmark_note",
                           "msg": u"benchmark_note 抄的不是素材层那一条里的话"})
    return entry_text


def check_benchmark(doc, entry_text, errors):
    aid = doc.get(u"id") or u"?"
    where = {"file": os.path.basename(doc.get(u"__file__", "")), "id": aid, "class": u"BENCHMARK"}
    use = doc.get(u"benchmark_use")
    if use not in ENUMS[u"benchmark_use"]:
        return
    if entry_text is None:
        return
    third_material = third_party_in_material(entry_text)
    if use == u"industry_baseline":
        if not doc.get(u"third_party_measured"):
            errors.append(dict(where, field="third_party_measured",
                               msg=u"标成 industry_baseline（可当行业基准）却没写明第三方测量来源 —— 拒绝"))
        if not third_material:
            errors.append(dict(where, field="benchmark_use",
                               msg=u"素材层那一条没有印着第三方测量或独立审计（"
                                   u"「未独立审计」「未经独立审计」「未给第三方审计年份」是否定），"
                                   u"这条不能当行业基准用"))
        if doc.get(u"subject_scope") == u"single_enterprise":
            errors.append(dict(where, field="subject_scope",
                               msg=u"单一家企业的实践样本不能当行业基准（一家自报数不是行业平均）"))
    if use == u"regional_reference":
        if doc.get(u"subject_scope") == u"single_enterprise" or doc.get(u"effect_basis") != u"official_regional_cluster_statistic":
            errors.append(dict(where, field="benchmark_use",
                               msg=u"regional_reference 只给「地区×行业级官方汇编统计」那类条目用；"
                                   u"本条 subject_scope=%s、effect_basis=%s"
                                   % (doc.get(u"subject_scope"), doc.get(u"effect_basis"))))
    want_text, src_label = material_benchmark_text(entry_text)
    want = expected_benchmark_use(want_text)
    if want is None:
        errors.append(dict(where, field="benchmark_use",
                           msg=u"素材层这条的「%s」读不出能不能当行业基准，原子却填了 %s —— 先回素材层核对"
                               % (src_label or u"能否当行业基准", use)))
    elif want != use:
        errors.append(dict(where, field="benchmark_use",
                           msg=u"原子写 benchmark_use=%s，素材层自己说的是 %s（原话：%s）"
                               % (use, want, want_text[:48])))


def validate(paths, skill_dir, strict_legacy=False, as_of=None, material_cache=None,
             profile=None, allow_empty=False):
    """跑一遍全部判据，返回 (errors, notes, legacy, loaded)。loaded 供报告复用，不二次读盘。

    profile: 档位名（"industry" / "proposal"）或档位字典；None = industry 档 = 历史行为。
      --cross-check 就是靠这个默认值与 industry 那份 validate_atoms.py 逐案对齐的，别改成自动探测。
    allow_empty: 原子层一条可读条目都没有时是否放行。默认 False（显式模式判失败）；
      只有 hook 路径才许传 True —— 闸自己没料也不能反过来拦住使用者的活。
    """
    prof = get_profile(profile)
    material_cache = material_cache if material_cache is not None else {}
    loaded, errors = load_atoms_files(paths)
    notes, legacy, seen_ids = [], [], {}
    for path, rows in loaded:
        if not rows and not allow_empty:
            errors.append({"file": os.path.basename(path), "id": "-", "class": u"EMPTY_LAYER",
                           "field": "atoms",
                           "msg": u"原子层是空的：%s 一条可读条目都没有 —— "
                                  u"没有料不等于校验通过，先把这一层蒸出来（空文件按 rc=1 判）"
                                  % os.path.basename(path)})
        for doc in rows:
            aid = doc.get(u"id") or u"?"
            if is_legacy(doc):
                missing = [f for f in prof["required"] if f not in doc]
                legacy.append((path, doc, missing))
                if strict_legacy:
                    errors.append({"file": os.path.basename(path), "id": aid,
                                   "class": u"MISSING_FIELD", "field": "schema_version",
                                   "msg": u"旧格式（atoms-1）条目缺 %d 个 atoms-2 判定列（--strict 下判失败）"
                                          % len(missing)})
                continue
            if aid in seen_ids:
                errors.append({"file": os.path.basename(path), "id": aid, "class": u"BOOKKEEPING",
                               "field": "id", "msg": u"id 重复，先出现在 %s" % seen_ids[aid]})
            else:
                seen_ids[aid] = os.path.basename(path)
            check_shape(doc, errors, prof)
            check_bookkeeping(doc, errors)
            entry_text = check_verbatim(doc, material_cache, errors, skill_dir)
            check_benchmark(doc, entry_text, errors)
            if doc.get(u"subject_scope") == u"unknown":
                errors.append({"file": os.path.basename(path), "id": aid, "class": u"BENCHMARK",
                               "field": "subject_scope", "msg": u"判不出这条说的是单一家企业还是集群统计"})
            if as_of and isinstance(doc.get(u"review_due"), str) and ISO_RE.match(doc[u"review_due"]):
                try:
                    if datetime.date.fromisoformat(doc[u"review_due"]) < datetime.date.fromisoformat(as_of):
                        notes.append(u"· %s 已过复核日 %s（截至 %s），引用前先按 expire_if 第一条重访一次"
                                     % (aid, doc[u"review_due"], as_of))
                except ValueError:
                    pass
    return errors, notes, legacy, loaded


def count_by_class(errors):
    counts = dict((c, 0) for c in CLASS_ORDER)
    for err in errors:
        counts[err[u"class"]] = counts.get(err[u"class"], 0) + 1
    return counts


def fixture_expectation(path):
    base = os.path.basename(path)
    stem = base.rsplit(u".", 1)[0]
    for key, cls in FIXTURE_EXPECT.items():
        if stem == key:
            return cls
    return None


def run_fixtures(fixture_dir, skill_dir, strict_legacy, material_cache, profile=None,
                 allow_empty=True):
    """坏样本自检：目录里每个 bad_*.jsonl 都必须被拒，且要撞上它名字里写着的那类拒绝。

    allow_empty 这里默认 True：坏样本目录里放一个空文件是用来验「空层被判」这个洞的，
    但它不该顶掉「按名字点名的那类拒绝」——空层那条判定交给显式模式本身去验。
    """
    lines, failures, found = [], [], 0
    if not os.path.isdir(fixture_dir):
        return [u"· 没有坏样本目录 %s —— 三种拒绝场景没有跑过，别宣称校验器管用" % fixture_dir], [u"fixtures-missing"]
    for name in sorted(os.listdir(fixture_dir)):
        if not name.endswith(u".jsonl"):
            continue
        found += 1
        path = os.path.join(fixture_dir, name)
        want = fixture_expectation(path)
        errors, _notes, _legacy, _ = validate([path], skill_dir, strict_legacy=strict_legacy,
                                             material_cache=material_cache, profile=profile,
                                             allow_empty=allow_empty)
        got = sorted(set(e[u"class"] for e in errors))
        if want is None:
            lines.append(u"· %s：文件名没写明它该触发哪类拒绝（应为 bad_<类别>.jsonl），本次只报它实际触发的：%s"
                         % (name, u",".join(got) or u"无"))
            continue
        if want not in got:
            failures.append(u"%s 本该被 %s 拒绝，实际只报出：%s —— 校验器有洞"
                            % (name, want, u",".join(got) or u"无拒绝"))
        lines.append(u"✔ %s 被拒（期望 %s，实际报出 %s，共 %d 条）"
                     % (name, want, u",".join(got) or u"无", len(errors)))
        for err in errors[:4]:
            lines.append(u"    - [%s] %s：%s" % (err[u"id"], err[u"class"], err[u"msg"]))
    if not found:
        failures.append(u"坏样本目录 %s 里没有任何 .jsonl —— 三种拒绝场景都没跑过" % fixture_dir)
        lines.append(u"· 目录存在但没有 .jsonl 文件")
    return lines, failures


# ───────────────────── 产物侧：每条案例都要能回指一条原子 ─────────────────────

def load_atom_index(kb_directory, prefix=None, paths=None):
    """读原子层建 id 索引；读不懂的行直接点名（显式模式，静默通过等于给假绿灯）。
    paths 给了就用显式文件列表（gate.py atoms --atoms <file>），不给才去扫目录。"""
    index, unreadable = {}, []
    for path in paths if paths is not None else atom_files(kb_directory, prefix):
        if not os.path.isfile(path):
            unreadable.append(u"%s 不存在" % path)
            continue
        for no, line in enumerate(read_text(path).splitlines(), 1):
            if not line.strip():
                continue
            try:
                doc = json.loads(line)
            except Exception:
                unreadable.append(u"%s 第 %d 行不是合法 JSON" % (os.path.basename(path), no))
                continue
            if isinstance(doc, dict) and isinstance(doc.get("id"), type(u"")):
                index[doc["id"]] = doc
    return index, unreadable


def benchmark_claim(line, word_re=None):
    """这句话是不是在「断言」行业水平。
    两档放行，缺一个就会误杀真数据：
      1) 命中处紧邻否定（旧口径，「不代表行业平均」）；
      2) 同一句里写着作废/免责说法（新口径）——素材层的 expire_if 与 benchmark_note 就是
         「被讲成行业平均、渗透率或…→ 属误用」这种写法，否定词在命中处后面或隔着小半句。
    判出来的字样只决定「这句话在断言」，违不违规还要看那条原子的结构化字段（见 cited_benchmark_error）。
    """
    word_re = word_re or BENCHMARK_WORD_RE
    for sent in SENTENCE_SPLIT_RE.split(line):
        if not sent:
            continue
        if any(tok in sent for tok in PROHIBITION_TOKENS):
            continue
        for m in word_re.finditer(sent):
            head = sent[max(0, m.start() - 4):m.start()]
            if BENCHMARK_NEG_RE.search(head + u"$") or any(n in head for n in u"不非未无别"):
                continue
            return m.group(0)
    return None


def atom_material_text(atom, material_cache, skill_dir):
    """取这条原子对应的那一份素材层原文里的那一条；读不到返回 None（判据自己会出声）。"""
    rel = atom.get("material_file") or u""
    if not rel:
        return None
    if rel not in material_cache:
        path = os.path.join(skill_dir, rel.replace("/", os.sep))
        try:
            material_cache[rel] = read_text(path) if os.path.isfile(path) else None
        except Exception:
            material_cache[rel] = None
    text = material_cache.get(rel)
    if not text:
        return None
    entry, _anchor = find_entry(text, atom.get("material_entry") or u"")
    return entry


def third_party_basis(atom, material_cache, skill_dir):
    """这条结论有没有第三方测量依据 —— 只看结构化字段与素材层原文，不看产物里出现了什么字样。
    benchmark 判据的后半个条件：有第三方测量/独立审计时，「行业平均」这类话就不是把单方自报往上抬了。"""
    if atom.get("third_party_measured") is True:
        return True
    if atom.get("effect_basis") == u"third_party_measured":
        return True
    entry = atom_material_text(atom, material_cache, skill_dir)
    if entry and third_party_in_material(entry):
        return True
    return False


def cited_benchmark_error(atom, material_cache, skill_dir):
    """产物里这句话把这条原子讲成行业水平，到底合不合判据。
    返回 None = 放行（这条原子自己被判可当行业基准，或有第三方测量依据）；
    返回字符串 = 点名用的结构化依据。"""
    if not isinstance(atom, dict):
        return None
    if atom.get("benchmark_use") == u"industry_baseline":
        return None
    if third_party_basis(atom, material_cache, skill_dir):
        return None
    return u"%s；benchmark_use=%s；third_party_measured=%s" % (
        atom.get("effect_basis") or u"（没写效果口径）",
        atom.get("benchmark_use") or u"（没写）",
        u"true" if atom.get("third_party_measured") else u"false")


def cite_ids_on_line(line, extra_id_res=None):
    """这一行引用了哪几条原子。除了旧 ATOM_ID_RE，还认 〔…〕/【…】/[…] 里的编号形状 ——
    否则 proc-zz99 这种自造编号在产物侧根本进不了视野（旧实现只认自家两种形状）。"""
    ids = list(ATOM_ID_RE.findall(line))
    for rx in (extra_id_res or []):
        ids.extend(rx.findall(line))
    out = []
    for i in ids:
        if i not in out:
            out.append(i)
    return out


def span_in_atoms(span, atom_ids, index, material_cache, skill_dir):
    """引号里的话要么就是某条原子记的效果原话，要么能在它对应的那份素材层原文里逐字找到。"""
    needle = norm(span)
    for atom_id in atom_ids:
        atom = index.get(atom_id)
        if not atom:
            continue
        if needle and needle in norm(atom.get("effect_quote") or u""):
            return True
        entry = atom_material_text(atom, material_cache, skill_dir)
        if entry and needle and needle in norm(entry):
            return True
    return False


def check_cited_lines(text, index, skill_dir, example_id=None,
                      case_heading_re=None, case_line_re=None, profile=None,
                      citation_re=CITATION_BRACKET_RE):
    """产物正文逐行核对。返回 (errors, notes, cited_ids)。
    profile 决定词表、schema 文档口径与示例编号；不给参数时的默认值与历史行为一致。"""
    prof = get_profile(profile)
    example_id = example_id or prof["example_id"]
    case_heading_re = case_heading_re or prof["case_heading_re"]
    case_line_re = case_line_re or prof["case_line_re"]
    word_re = prof["benchmark_word_re"]
    schema_doc = prof["schema_doc"]
    quant_hint = prof["quant_hint"]
    extra_id_res = [citation_re] if citation_re else []
    errors, notes, cited = [], [], set()
    in_case_section = False
    material_cache = {}
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if HEADING_RE.match(line):
            in_case_section = bool(case_heading_re.search(line))
            continue
        ids = cite_ids_on_line(line, extra_id_res)
        looks_like_case = in_case_section or bool(case_line_re.search(line))
        claim = benchmark_claim(line, word_re)
        for atom_id in ids:
            if atom_id not in index:
                errors.append(u"第 %d 行引用了 %s，原子层里没有这条 —— 编号不能自己造，"
                              u"要么指向已有条目，要么把这条结论的来源补进原子层" % (no, atom_id))
                continue
            cited.add(atom_id)
            atom = index[atom_id]
            status = atom.get("status")
            if status == "retired":
                errors.append(u"第 %d 行引用的 %s 已作废（status=retired），改用还在的条目" % (no, atom_id))
            elif status == "needs_recheck":
                notes.append(u"· 第 %d 行引用的 %s 已过复核日（status=needs_recheck），"
                             u"对外之前按它的 expire_if 重访一次原链" % (no, atom_id))
            if not claim:
                continue
            basis = cited_benchmark_error(atom, material_cache, skill_dir)
            if basis is None:
                continue
            errors.append(u"第 %d 行把 %s 讲成了行业水平（命中「%s」），但这条原子记的是：%s。"
                          u"一家企业自报的数不是行业平均" % (no, atom_id, claim, basis))
        has_number = bool(NUMBER_UNIT_RE.search(line))
        quotes = QUOTE_SPAN_RE.findall(line)
        is_eval_spec = (not in_case_section) and bool(EVAL_SPEC_LINE_RE.search(line))
        if not ids and looks_like_case and not is_eval_spec and (has_number or quotes):
            errors.append(u"第 %d 行给了同行案例的数字或引语，却没回指任何原子 id —— "
                          u"按 %s 在句末标出它来自哪条原子（如 %s）"
                          % (no, schema_doc, u"〔" + example_id + u"〕"))
        for span in quotes:
            if not ids:
                continue
            verdict = span_in_atoms(span, ids, index, material_cache, skill_dir)
            if verdict is False:
                errors.append(u"第 %d 行引号里那句话，不在 %s 这条原子记的效果原话里，"
                              u"也不在它对应当初那份素材层的原文里：%s" % (no, u"、".join(ids), span[:40]))
        for atom_id in ids:
            atom = index.get(atom_id)
            if not atom:
                continue
            if atom.get("effect_kind") == "not_quantified" and has_number:
                errors.append(u"第 %d 行引用 %s 却写了数字：这条原子记的是「%s」，"
                              u"它撑不住任何提效%%或 ROI 断言%s"
                              % (no, atom_id, atom.get("effect_quote") or NO_EFFECT, quant_hint))
    return errors, notes, cited


# ───────────────────────────── 漂移交叉核对 ─────────────────────────────

DEFAULT_INDUSTRY_VALIDATOR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "lj-industry-skill", "scripts", "validate_atoms.py")
SUITE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INDUSTRY_SKILL_DIR = os.path.join(SUITE_ROOT, "lj-industry-skill")


def _signature(errors):
    """点名到 (id, 类别, 字段) 粒度——文案改动不算漂移，判定范围改了才算。"""
    return sorted((e.get(u"id") or u"?", e[u"class"], e.get(u"field") or u"-") for e in errors)


def cross_check(industry_validator, paths, skill_dir):
    """把同一份原子层分别喂给 industry 那份和本模块，逐条比对点名的 (id, 类别, 字段)。

    只有 industry 那条线的原子层能当这个公共输入：两边的 material_file 都按各自技能目录解析，
    换成别的技能的原子层会先撞上路径解析差异，那不是判据差异。
    """
    if not os.path.isfile(industry_validator):
        return None, u"找不到 industry 那份校验器（%s）—— 本次无法交叉核对" % industry_validator
    import importlib.util
    spec = importlib.util.spec_from_file_location("industry_validate_atoms", industry_validator)
    va = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(va)
    theirs, _tn, _tl, _td = va.validate(list(paths))
    mine, _mn, _ml, _md = validate(list(paths), skill_dir)
    a, b = _signature(theirs), _signature(mine)
    diffs = []
    if a != b:
        only_theirs = [x for x in a if x not in b]
        only_mine = [x for x in b if x not in a]
        for item in only_theirs:
            diffs.append(u"只在 industry 那份被点名：%s" % (u"/".join(item),))
        for item in only_mine:
            diffs.append(u"只在共用这份被点名：%s" % (u"/".join(item),))
    note = (u"逐案一致：两边各点名 %d 项，(id, 类别, 字段) 完全相同（输入 %d 个文件）"
            % (len(a), len(paths))) if not diffs else u"发现 %d 处漂移" % len(diffs)
    return diffs, note


# ───────────────────────────── CLI ─────────────────────────────

def default_kb_dir(skill_dir, profile=None):
    prof = get_profile(profile)
    cand = os.path.join(skill_dir, prof["kb_dir_rel"])
    if os.path.isdir(cand):
        return cand
    for rel in (os.path.join("references", "user-knowledge-base"), "references"):
        cand = os.path.join(skill_dir, rel)
        if os.path.isdir(cand):
            return cand
    return os.path.join(skill_dir, "references")


def stale_report(paths, as_of, report_path, prof, line, skill_dir=None):
    """到期工单：按 review_due 把这一层分成四类，只读，不改 jsonl。

    退出码恒 0——这不判成败，是给复核人的一张待办清单。判"这一层还有没有不合格条目"
    用正常模式（不加 --stale-report），那把闸该红就红。
    """
    overdue, due_soon, not_active, no_due = [], [], [], []
    total = 0
    today = datetime.date.fromisoformat(as_of)
    for path in paths:
        fname = os.path.basename(path)
        for raw in io.open(path, encoding="utf-8"):
            if not raw.strip():
                continue
            doc = json.loads(raw)
            total += 1
            aid = doc.get(u"id") or u"?"
            # career 那条线的 title 有非字符串值（引用块里放的是结构体），切片会抛
            # TypeError: unhashable type: 'slice' —— 工单模式是只读的待办清单，
            # 一条脏字段不该把整张表掀翻，所以统一先转成文本再截。
            raw_title = doc.get(u"title")
            if isinstance(raw_title, (str, int, float)):
                title = unicode_text(raw_title)[:46]
            elif raw_title is None:
                title = u""
            else:
                title = unicode_text(json.dumps(raw_title, ensure_ascii=False))[:46]
            status = doc.get(u"status") or u""
            due = doc.get(u"review_due")
            if not isinstance(due, str) or not ISO_RE.match(due):
                no_due.append((fname, aid, status, due or u"(空)", title))
                continue
            if status and status != u"active":
                not_active.append((due, fname, aid, status, title))
                continue
            delta = (datetime.date.fromisoformat(due) - today).days
            if delta < 0:
                overdue.append((due, fname, aid, status, title, delta))
            elif delta <= 7:
                due_soon.append((due, fname, aid, status, title, delta))
    overdue.sort()
    due_soon.sort()
    lines = [u"原子层到期与降级工单（atoms_check.py --stale-report）",
             u"档位：%s ｜ as_of：%s ｜ 读入 %d 条（文件：%s）"
             % (line_label(skill_dir, prof.get(u"label") or line), as_of, total,
                u"、".join(os.path.basename(p) for p in paths)),
             u"本模式只读：不改 jsonl，不判成败（退出码恒 0）。",
             u"",
             u"[1] 已到期（review_due < as_of）：%d 条" % len(overdue)]
    for due, fname, aid, status, title, delta in overdue[:200]:
        lines.append(u"  ✘ %s %s ｜ 逾期 %d 天 ｜ status=%s ｜ %s" % (due, aid, -delta, status, title))
    lines.append(u"[2] 7 天内到期：%d 条" % len(due_soon))
    for due, fname, aid, status, title, delta in due_soon[:200]:
        lines.append(u"  ! %s %s ｜ 还有 %d 天 ｜ %s" % (due, aid, delta, title))
    lines.append(u"[3] status 已不是 active（等着复访或已作废）：%d 条" % len(not_active))
    for due, fname, aid, status, title in not_active[:200]:
        lines.append(u"  · %s %s ｜ status=%s ｜ %s" % (due, aid, status, title))
    lines.append(u"[4] 缺复核日（review_days/review_due 没写对，等于这一条永远不会被提醒）：%d 条"
                 % len(no_due))
    for fname, aid, status, due, title in no_due[:200]:
        lines.append(u"  ? %s ｜ review_due=%s ｜ %s" % (aid, due, title))
    lines += [u"",
              u"三档处置（照这条层自己的 expire_if 走，别删条目）：",
              u"  ① 复访成功且读数未变 → 更新 accessed_on / published_on（若页面改了日期）/ review_due；",
              u"  ② 复访成功但数字变了 → 原读数不能就地改：新建一条带新存档与新日期的原子，"
              u"旧的在其 expire_if 里注明已被哪条替代；",
              u"  ③ 打不开 → status 改 needs_recheck 并记下失败日期与错误；确认原文已撤 → retired，"
              u"但条目留着，删掉等于把「曾有出处」这件事一起删了。"]
    if report_path:
        io.open(report_path, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")
    sys.stdout.write("STALE line=%s as_of=%s docs=%d overdue=%d due7=%d not_active=%d no_due=%d "
                     "report=%s\n"
                     % (ascii(line), as_of, total, len(overdue), len(due_soon), len(not_active),
                        len(no_due), ascii(os.path.basename(report_path)) if report_path else "-"))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-dir", default=None, help="material_file 的解析根目录（默认取本文件所在技能的上一级套件根下的同名技能）")
    ap.add_argument("--atoms", action="append", default=None)
    ap.add_argument("--kb-dir", default=None)
    ap.add_argument("--kb-prefix", default=None, help="只取该目录里以此前缀开头的 .jsonl")
    ap.add_argument("--line", default="auto", choices=["auto"] + sorted(LINE_PROFILES),
                    help="按哪条线的档位判（必填字段 / id 形状 / 词表 / 原子层目录）；auto = 按 --skill-dir 认")
    ap.add_argument("--allow-empty", action="store_true",
                    help="原子层一条可读条目都没有时放行（只有 hook 路径该这么做；默认 rc=1）")
    ap.add_argument("--report", default=None)
    ap.add_argument("--expect-reject", default=None)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--stale-report", action="store_true",
                    help="把这一层按 review_due 排成到期工单（配 --as-of，只读、退出码恒 0，不判成败）")
    ap.add_argument("--cross-check", action="store_true",
                    help="把同一份输入再交给 industry 那份校验器，比对点名结果")
    ap.add_argument("--industry-validator", default=DEFAULT_INDUSTRY_VALIDATOR)
    args = ap.parse_args()

    if args.as_of and not ISO_RE.match(args.as_of):
        sys.stdout.write("BAD-ARG --as-of must be YYYY-MM-DD\n")
        return 2

    if args.cross_check:
        # 这一项是「本文件 vs industry 那份历史 validate_atoms.py」逐案对照，拿别的线的料去喂它，
        # 历史判据会在自己的 find_entry 里崩（material_entry 形状不同），崩在别人的文件里看不出所以然。
        if args.skill_dir and line_for_skill_dir(args.skill_dir) != "industry" and not args.atoms:
            sys.stdout.write("BAD-ARG %s\n" % ascii(
                u"--cross-check 只与 industry 的历史判据逐案对照；"
                u"换线请显式给 --atoms（与 --industry-validator）"))
            return 2
        skill_dir = os.path.abspath(args.skill_dir) if args.skill_dir else INDUSTRY_SKILL_DIR
        paths = args.atoms or atom_files(default_kb_dir(skill_dir), args.kb_prefix)
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            sys.stdout.write("BAD-ARG no atom files for cross-check\n")
            return 2
        diffs, note = cross_check(args.industry_validator, paths, skill_dir)
        if diffs is None:
            sys.stdout.write("CROSS-CHECK SKIP %s\n" % ascii(note))
            return 0
        sys.stdout.write("CROSS-CHECK files=%d diffs=%d %s\n"
                         % (len(paths), len(diffs), ascii(str(note))))
        if args.report:
            text = u"交叉核对（industry validate_atoms.py ↔ lj-skills/scripts/atoms_check.py）\n"
            text += u"输入文件：%s\n" % u"、".join(os.path.basename(p) for p in paths)
            text += u"%s\n" % note
            for d in (diffs or []):
                text += u"  ✘ %s\n" % d
            with io.open(args.report, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        return 1 if diffs else 0

    skill_dir = os.path.abspath(args.skill_dir) if args.skill_dir else None
    if not skill_dir or not os.path.isdir(skill_dir):
        sys.stdout.write("BAD-ARG --skill-dir is required and must exist\n")
        return 2
    line = line_for_skill_dir(skill_dir) if args.line == "auto" else args.line
    try:
        prof = get_profile(line)
    except ValueError as exc:
        # 载不到档位就大声停在这里：往前跑会拿错档的必填字段与编号形状，报出来的绿是别人的线的
        sys.stdout.write("BAD-LINE %s\n" % ascii(str(exc)))
        return 2
    kb_directory = args.kb_dir or default_kb_dir(skill_dir, line)
    kb_prefix = args.kb_prefix if args.kb_prefix is not None else prof["kb_prefix"]
    paths = args.atoms if args.atoms else atom_files(kb_directory, kb_prefix)
    if not paths:
        sys.stdout.write("NO-ATOM-FILES kb=%s line=%s\n" % (ascii(kb_directory), ascii(line)))
        return 2

    if args.stale_report:
        if not args.as_of:
            sys.stdout.write("BAD-ARG --stale-report needs --as-of YYYY-MM-DD (this script never reads the clock)\n")
            return 2
        return stale_report(paths, args.as_of, args.report, prof, line,
                            skill_dir=args.skill_dir)

    material_cache = {}
    errors, notes, legacy, loaded = validate(paths, skill_dir, strict_legacy=args.strict,
                                             as_of=args.as_of, material_cache=material_cache,
                                             profile=line, allow_empty=args.allow_empty)
    fixture_lines, fixture_failures = ([], [])
    if args.expect_reject:
        fixture_lines, fixture_failures = run_fixtures(args.expect_reject, skill_dir,
                                                       args.strict, material_cache, profile=line)
    counts = count_by_class(errors)
    # atoms= 是「这一趟真读了多少条」：不报这条数，228 条的层和 1 条的层打印出来一模一样，
    # 而体检那边只能拿 files=1（素材文件数）当读数下限，看不出层被截短过。
    sys.stdout.write("line=%s files=%d atoms=%d rejects=%d missing_field=%d bad_enum=%d "
                     "verbatim=%d benchmark=%d bookkeeping=%d empty_layer=%d legacy=%d\n"
                     % (ascii(line), len(paths), sum(len(rows) for _p, rows in loaded),
                        len(errors), counts.get(u"MISSING_FIELD", 0),
                        counts.get(u"BAD_ENUM", 0), counts.get(u"VERBATIM", 0),
                        counts.get(u"BENCHMARK", 0), counts.get(u"BOOKKEEPING", 0),
                        counts.get(u"EMPTY_LAYER", 0), len(legacy)))
    sys.stdout.write("fixtures_dir=%s fixture_failures=%d\n"
                     % (ascii(args.expect_reject or "-"), len(fixture_failures)))
    for note_line in notes[:5]:
        sys.stdout.write("NOTE %s\n" % ascii(note_line))
    for fix_line in fixture_lines[:3]:
        sys.stdout.write("FIXTURE %s\n" % ascii(fix_line))

    if args.report:
        out = [u"知识原子层校验报告（atoms-2）",
               u"校验器：lj-skills/scripts/atoms_check.py（判定的唯一共用实现）",
               u"技能目录：%s" % skill_dir,
               u"档位：%s（必填字段、编号形状 %s、原子层目录、词表、示例编号都按这一档）"
               % (prof["label"], prof["id_shape"] or u"不判（id_re=None，industry 的既有行为）"),
               u"字段口径：lj-industry-skill/references/user-knowledge-base/ATOMS_SCHEMA.md",
               u"本报告不含时间戳；脚本不读今天 —— 同一份输入跑两次，逐字节一致。", u"",
               u"[1] 校验对象"]
        for path, docs in loaded:
            out.append(u"  %-58s %-30s %s" % (path, u"sha256=" + sha256_file(path)[:16]
                                              if os.path.isfile(path) else u"读不到",
                                              u"%d 条" % len(docs)))
        out.append(u"")
        out.append(u"[2] 结论：%s" % (u"全部通过" if not errors else u"有 %d 项拒绝" % len(errors)))
        for cls in CLASS_ORDER:
            out.append(u"  %-14s %-28s %d" % (cls, CLASS_LABEL[cls], counts.get(cls, 0)))
        out.append(u"  旧格式（atoms-1）登记：%d 条%s" % (len(legacy),
                                                     u"（--strict 下判失败）" if args.strict else u""))
        if errors:
            out.append(u"")
            out.append(u"[3] 拒绝项点名")
            for err in errors:
                out.append(u"  ✘ %s [%s]%s %s" % (err.get(u"id"), err[u"class"],
                                                  u"（%s）" % err[u"file"] if err.get(u"file") else u"",
                                                  err[u"msg"]))
        else:
            out.append(u"")
            out.append(u"[3] 拒绝项点名")
            out.append(u"  无")
        out.append(u"")
        out.append(u"[4] 坏样本自检")
        for fix_line in fixture_lines:
            out.append(u"  %s" % fix_line)
        for f in fixture_failures:
            out.append(u"  ✘ %s" % f)
        if not fixture_lines and not args.expect_reject:
            out.append(u"  未带 --expect-reject，本次没跑坏样本")
        out.append(u"")
        out.append(u"[5] 这次校验没查的东西")
        out.append(u"  · 素材层自己说的是不是真的：只保证你没改写它；source_url 今天还打不打得开要实访。")
        out.append(u"  · 已过复核日默认不判失败：那条判定随日期变化，只在显式 --as-of 时才算。")
        with io.open(args.report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(u"\n".join(out) + u"\n")
        sys.stdout.write("REPORT %s bytes=%d\n" % (ascii(os.path.basename(args.report)),
                                                   len(u"\n".join(out).encode("utf-8"))))
    if fixture_failures:
        return 3
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
