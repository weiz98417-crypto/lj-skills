#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_atoms.py — 知识原子（atoms-2）校验器：逐字回指、缺字段、把单企业当行业基准，三样都拒绝。

它查什么（ATOMS_SCHEMA.md 里的分工，这里只列判据）：

  1. VERBATIM     每条原子的 effect_quote 必须能在它自己声明的那份素材层里、定位到的那一条里逐字找到；
                  带量化效果的还必须落在素材层用「」框住的那句之内。改写一个字、把举措句当效果句、
                  凭空加一个百分比，都在这里被拒。
  2. MISSING_FIELD / BAD_ENUM / BOOKKEEPING
                  atoms-2 必填列缺哪列就点名哪列；枚举取值非法、日期形状不对、
                  review_due 与 accessed_on+review_days 算不拢、id 重复、素材层文件读不到、
                  benchmark_note 抄的却不是素材层那句话——都算这一层。
  3. BENCHMARK    标成 industry_baseline（可当行业基准）的条目必须自己写明 third_party_measured=true，
                  而且素材层那一条原文里确实印着第三方测量/审计（"未独立审计""未经独立审计"
                  "未给第三方审计年份"这些是否定，不算）。另外两条同类事故一起拦：
                  subject_scope=single_enterprise 却标成可当基准；原子写的 benchmark_use
                  与素材层自己那句「能否当行业基准」对不上。

它不查什么（别把它当质量保证）：素材层本身说的是不是真的。校验器只能保证「你没改写素材层」，
「这条链接今天还打不打得开」由 --as-of 之外的实访负责。

约定与纪律：
  · 同一份输入跑两次结果逐字节一致：脚本不读「今天」（要按日期报过期必须显式 --as-of），
    不写时间戳，字典遍历顺序固定，报告正文里的路径按传入写法原样出现。
  · 旧格式条目（没有 schema_version=atoms-2 的，如 atoms.jsonl 里 2025 年那条示例）
    默认只登记点名、不判失败——它本来就标着数字是假设值。要让这种条目也算失败，加 --strict。
  · stdout 只打 ASCII（这台机器的控制台是 cp936），中文结论一律进 --report 指定的 UTF-8 文件。

用法:
  python scripts/validate_atoms.py                                  # 校验技能目录原子层，结论进 stdout(ASCII)
  python scripts/validate_atoms.py --report <txt> [--expect-reject <fixtures>]
  python scripts/validate_atoms.py --atoms <file.jsonl> [...] [--kb-dir <dir>] [--strict]
  python scripts/validate_atoms.py --as-of 2026-10-06               # 显式给日期才报「哪些已过复核日」

退出码: 0 全部通过 / 1 有拒绝项 / 2 用法错或文件读不到 / 3 坏样本自检没按预期拒绝
"""

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SUITE_ROOT = os.path.dirname(SKILL_DIR)

def _rel(path):
    """给人看的路径：相对套件根；跨盘符时退回绝对路径。

    Windows 上两个挂载点之间没有相对路径，os.path.relpath 会抛 ValueError，
    而这里的入参正是 --atoms / --pilot-dir 这类使用者给的路径——判据全跑完了死在打印那一行，
    比不打印更糟。本文件是 atoms_check.py 的对照判据，故意不引任何套件内模块：
    核对的一方要能独立跑起来，否则依赖一断两边同时变瞎。
    """
    try:
        p = os.path.relpath(str(path), SUITE_ROOT)
    except ValueError:
        p = os.path.abspath(str(path))
    return p.replace(u"\\", u"/")

SKILL_NAME = os.path.basename(SKILL_DIR)
DEFAULT_KB_DIR = os.path.join(SKILL_DIR, "references", "user-knowledge-base")
DEFAULT_PILOT = os.path.join(SUITE_ROOT, SKILL_NAME + "-workspace", "atoms_pilot")

SCHEMA = "atoms-2"
NO_EFFECT = u"该样本未给量化效果"

REQUIRED = ["schema_version", "id", "type", "industry", "region", "title", "scenario", "action",
            "effect_kind", "effect_quote", "caliber", "source_type", "publisher", "published_on",
            "accessed_on", "source_url", "source_page", "material_file", "material_entry",
            "subject_scope", "effect_basis", "third_party_measured", "benchmark_use",
            "benchmark_note", "org_exact", "publisher_verified", "confidence", "blind_spot",
            "review_days", "review_due", "expire_if", "status"]
OPTIONAL = ["org", "note"]
ENUMS = {
    "type": [u"case", u"data", u"policy", u"tech"],
    "effect_kind": [u"quantified", u"not_quantified"],
    "effect_basis": [u"single_enterprise_self_report", u"official_regional_cluster_statistic",
                     u"trend_restated_unattributed", u"third_party_measured", u"no_effect_reported"],
    "subject_scope": [u"single_enterprise", u"region_cluster", u"industry_trend", u"unknown"],
    "benchmark_use": [u"no", u"regional_reference", u"industry_baseline"],
    "status": [u"active", u"needs_recheck", u"retired"],
    "confidence": [u"high", u"medium", u"low"],
}
REVIEW_DAYS_OK = [7, 31, 90, 365]
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
THIRD_PARTY_TOKENS = (u"独立审计", u"第三方审计", u"第三方测量", u"第三方检测", u"独立核验", u"独立测试")
NEGATIONS = (u"未", u"非", u"无", u"没有")
CLASS_ORDER = [u"MISSING_FIELD", u"BAD_ENUM", u"VERBATIM", u"BENCHMARK", u"BOOKKEEPING"]
CLASS_LABEL = {
    u"MISSING_FIELD": u"必填字段缺失",
    u"BAD_ENUM": u"取值不在枚举里",
    u"VERBATIM": u"效果句在素材层逐字找不到",
    u"BENCHMARK": u"能不能当行业基准判定不合规",
    u"BOOKKEEPING": u"账目对不上（复核日/id/来源文件）",
}
FIXTURE_EXPECT = {
    "bad_missing_fields": u"MISSING_FIELD",
    "bad_single_as_benchmark": u"BENCHMARK",
    "bad_invented_number": u"VERBATIM",
}


def read_text(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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
    """按 material_entry 定位素材层里那一条：A/B 节按 '### 标题'，C 节按 '- **标题**'。"""
    m = re.search(u"^### %s\\s*$(.*?)(?=^### |^## |\\Z)" % re.escape(material_entry),
                  material_text, re.M | re.S)
    if m:
        return m.group(0), u"### " + material_entry
    m = re.search(u"^- \\*\\*%s\\*\\*.*?(?=^- \\*\\*|^## |\\Z)" % re.escape(material_entry),
                  material_text, re.M | re.S)
    if m:
        return m.group(0), u"- **%s**" % material_entry
    return None, None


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


def check_shape(doc, errors):
    aid = doc.get(u"id") or u"第 %s 行" % doc.get(u"__line__")
    for field in REQUIRED:
        if field not in doc:
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"MISSING_FIELD", "field": field,
                           "msg": u"缺必填字段 %s" % field})
        elif field not in ("org",) and doc[field] in (u"", None, [], {}):
            errors.append({"file": os.path.basename(doc.get(u"__file__", "")), "id": aid,
                           "class": u"MISSING_FIELD", "field": field,
                           "msg": u"必填字段 %s 是空的（素材没有就写「未给…」，不要留空）" % field})
    for field, allowed in ENUMS.items():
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


def check_verbatim(doc, material_cache, errors):
    aid = doc.get(u"id") or u"?"
    quote = doc.get(u"effect_quote") or u""
    rel = doc.get(u"material_file") or u""
    entry_key = doc.get(u"material_entry") or u""
    where = {"file": os.path.basename(doc.get(u"__file__", "")), "id": aid, "class": u"VERBATIM"}
    if rel not in material_cache:
        path = os.path.join(SKILL_DIR, rel.replace(u"/", os.sep)) if rel else u""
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


def validate(paths, strict_legacy=False, as_of=None, material_cache=None):
    """跑一遍全部判据，返回 (errors, notes, legacy, loaded)。loaded 供报告复用，不二次读盘。"""
    material_cache = material_cache if material_cache is not None else {}
    loaded, errors = load_atoms_files(paths)
    notes, legacy, seen_ids = [], [], {}
    for path, rows in loaded:
        for doc in rows:
            aid = doc.get(u"id") or u"?"
            if is_legacy(doc):
                missing = [f for f in REQUIRED if f not in doc]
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
            check_shape(doc, errors)
            check_bookkeeping(doc, errors)
            entry_text = check_verbatim(doc, material_cache, errors)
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


def run_fixtures(fixture_dir, strict_legacy, material_cache):
    """坏样本自检：目录里每个 bad_*.jsonl 都必须被拒，且要撞上它名字里写着的那类拒绝。"""
    lines, failures, found = [], [], 0
    if not os.path.isdir(fixture_dir):
        return [u"· 没有坏样本目录 %s —— 三种拒绝场景没有跑过，别宣称校验器管用" % fixture_dir], [u"fixtures-missing"]
    for name in sorted(os.listdir(fixture_dir)):
        if not name.endswith(u".jsonl"):
            continue
        found += 1
        path = os.path.join(fixture_dir, name)
        want = fixture_expectation(path)
        errors, _notes, _legacy, _ = validate([path], strict_legacy=strict_legacy,
                                             material_cache=material_cache)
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


def build_report(args, errors, notes, legacy, fixture_lines, fixture_failures, loaded):
    out = []
    out.append(u"知识原子层校验报告（atoms-2）")
    out.append(u"校验器：scripts/validate_atoms.py    字段口径：references/user-knowledge-base/ATOMS_SCHEMA.md")
    out.append(u"素材层（逐字回指的比对对象）：references/cases-official-samples.md")
    out.append(u"本报告不含时间戳；脚本也不读今天 —— 同一份输入跑两次，逐字节一致。")
    out.append(u"")
    out.append(u"[1] 校验对象")
    for path, docs in loaded:
        exists = os.path.isfile(path)
        out.append(u"  %-58s %-52s %s"
                   % (_rel(path),
                      (u"sha256=%s" % sha256_file(path)[:16]) if exists else u"读不到",
                      u"%d 条" % len(docs)))
    counts = count_by_class(errors)
    out.append(u"")
    out.append(u"[2] 结论：%s" % (u"全部通过" if not errors else u"有 %d 项拒绝" % len(errors)))
    for cls in CLASS_ORDER:
        out.append(u"  %-14s %-28s %d" % (cls, CLASS_LABEL[cls], counts.get(cls, 0)))
    out.append(u"  旧格式（atoms-1）登记：未判失败的条目 %d 条%s"
               % (len(legacy), u"（--strict 下会判失败）" if args.strict else u""))
    out.append(u"")
    out.append(u"[3] 逐条判定")
    for path, docs in loaded:
        out.append(u"  文件：%s" % os.path.basename(path))
        for doc in docs:
            if is_legacy(doc):
                out.append(u"    %-10s atoms-1 旧条目（缺 %d 个 atoms-2 列）→ 只登记，不判失败"
                           % (doc.get(u"id") or u"?", len([f for f in REQUIRED if f not in doc])))
                continue
            mine = [e for e in errors if e.get(u"id") == doc.get(u"id")]
            out.append(u"    %-10s %-16s %-14s %-22s 第三方测量=%-5s 拒绝=%s"
                       % (doc.get(u"id"), doc.get(u"effect_kind"), doc.get(u"benchmark_use"),
                          doc.get(u"effect_basis"), str(doc.get(u"third_party_measured")).lower(),
                          u"无" if not mine else u"、".join(sorted(set(e[u"class"] for e in mine)))))
    if errors:
        out.append(u"")
        out.append(u"[4] 拒绝项点名")
        for err in errors:
            out.append(u"  ✘ %s [%s]%s %s" % (err.get(u"id"), err[u"class"],
                                              u"（%s）" % err[u"file"] if err.get(u"file") else u"",
                                              err[u"msg"]))
    else:
        out.append(u"")
        out.append(u"[4] 拒绝项点名")
        out.append(u"  无")
    out.append(u"")
    out.append(u"[5] 复核提示%s" % (u"（按 --as-of %s 计算，不计入拒绝）" % args.as_of if args.as_of
                                 else u"（没给 --as-of，本次不算过期：那条判定随日期变化，不进默认判据）"))
    for n in (notes or [u"  无"]):
        out.append(u"%s" % n if n.startswith(u" ") else u"  %s" % n)
    out.append(u"")
    out.append(u"[6] 旧格式条目登记（不参与判定，也别为了让报告好看去补来源）")
    if not legacy:
        out.append(u"  无")
    for path, doc, missing in legacy:
        out.append(u"  %s · %s：缺 %s；note=%s"
                   % (os.path.basename(path), doc.get(u"id") or u"?",
                      u"、".join(missing[:6]) + (u"…" if len(missing) > 6 else u""),
                      (doc.get(u"note") or u"（无备注）")[:48]))
    out.append(u"")
    out.append(u"[7] 副本一致性（工作区留档与技能目录里那份必须逐字节一样）")
    for line in copy_checks(args):
        out.append(u"  %s" % line)
    out.append(u"")
    out.append(u"[8] 坏样本自检（三种拒绝场景都要真响）")
    for line in fixture_lines:
        out.append(u"  %s" % line)
    if fixture_failures:
        out.append(u"  ✘ 坏样本没被按预期拒绝：")
        for f in fixture_failures:
            out.append(u"     %s" % f)
    out.append(u"")
    out.append(u"[9] 复现命令")
    out.append(u"  python %s --kb-dir %s --expect-reject %s --report %s"
               % (_rel(os.path.join(SKILL_DIR, "scripts", "validate_atoms.py")),
                  _rel(DEFAULT_KB_DIR),
                  args.expect_reject or os.path.join(DEFAULT_PILOT, "fixtures"),
                  args.report or u"-"))
    out.append(u"  重跑 distill 后原子文件字节不变：python %s"
               % _rel(os.path.join(SKILL_DIR, "scripts", "distill_atoms.py")))
    out.append(u"")
    out.append(u"[10] 这次校验没查的东西（别把它当质量保证）")
    out.append(u"  · 素材层自己说的是不是真的：校验器只保证你没改写它；source_url 今天还打不打得开要实访。")
    out.append(u"  · 本批素材全为制造业细分集群，非制造行业没有原子可引（每条的 blind_spot 列写着这条）。")
    out.append(u"  · 已过复核日的条目默认不判失败：那条判定随日期变化，只在显式 --as-of 时才算。")
    out.append(u"")
    out.append(u"[11] 试点目录里有什么，接线怎么自己复跑一遍")
    pilot = args.pilot_dir or DEFAULT_PILOT
    skip = set()
    for name in (args.report, args.summary_out):
        if name:
            skip.add(os.path.basename(name))     # 报告自己不列：否则每次跑都把上一次的哈希写进来，报告逐字节不稳定
    if os.path.isdir(pilot):
        for name in sorted(os.listdir(pilot)):
            if name in skip:
                continue
            full = os.path.join(pilot, name)
            if os.path.isfile(full):
                out.append(u"  %-32s sha256=%s" % (name, sha256_file(full)[:16]))
            else:
                out.append(u"  %-32s 目录（%d 个文件）"
                           % (name, len([x for x in os.listdir(full) if x.endswith(u".jsonl")])))
    gate = _rel(os.path.join(SKILL_DIR, "scripts", "gate.py"))
    out.append(u"  同行案例回指复核（SKILL.md 的「同行案例必须能回指到一条知识原子」那条就走这一句）：")
    out.append(u"    python %s atoms                                   # 只校验原子层本身" % gate)
    out.append(u"    python %s atoms <产物.md>                          # 产物里每条案例都要能回指某条原子" % gate)
    for name in ("sample_clean.md", "sample_dirty_benchmark.md", "sample_dirty_backref.md"):
        full = os.path.join(pilot, name)
        if os.path.isfile(full):
            out.append(u"      试料：%s" % _rel(full))
    return u"\n".join(out) + u"\n"


def copy_checks(args):
    """工作区 atoms_pilot/ 里那份留档必须与技能目录里那份逐字节一样，否则试点就只是在证明一个没人用的副本。"""
    lines = []
    pilot = args.pilot_dir or DEFAULT_PILOT
    official = os.path.join(DEFAULT_KB_DIR, "atoms-official-samples.jsonl")
    pairs = [(official, os.path.join(pilot, "official-samples.atoms.jsonl")),
             (os.path.join(DEFAULT_KB_DIR, "ATOMS_SCHEMA.md"), os.path.join(pilot, "ATOMS_SCHEMA.md"))]
    for src, dst in pairs:
        if not os.path.isfile(src):
            continue
        if not os.path.isfile(dst):
            lines.append(u"· %s 在工作区没有留档副本（%s）—— 只登记，不算失败"
                         % (os.path.basename(src), os.path.basename(dst)))
            continue
        same = sha256_file(src) == sha256_file(dst)
        lines.append(u"%s %s ↔ %s 逐字节%s"
                     % (u"✔" if same else u"✘", _rel(src),
                        _rel(dst),
                        u"一致" if same else u"不一致（漂移：以素材层为准重跑 distill_atoms.py）"))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--atoms", action="append", default=None,
                    help="要校验的原子文件（可重复）。默认查 <素材层> 与 <用户知识库>：官方样本 + atoms.jsonl")
    ap.add_argument("--kb-dir", default=DEFAULT_KB_DIR)
    ap.add_argument("--report", default=None)
    ap.add_argument("--expect-reject", default=None, help="坏样本目录：每个 bad_*.jsonl 都必须被拒")
    ap.add_argument("--strict", action="store_true", help="旧格式（atoms-1）条目也判失败")
    ap.add_argument("--as-of", default=None, help="显式给日期才计算「已过复核日」")
    ap.add_argument("--pilot-dir", default=DEFAULT_PILOT)
    ap.add_argument("--dump-summary", action="store_true", help="把每条原子的关键字段摘要写成 TSV（UTF-8）")
    ap.add_argument("--summary-out", default=None)
    args = ap.parse_args()

    paths = args.atoms if args.atoms else [
        os.path.join(args.kb_dir, "atoms-official-samples.jsonl"),
        os.path.join(args.kb_dir, "atoms.jsonl"),
    ]
    if args.as_of and not ISO_RE.match(args.as_of):
        sys.stdout.write("BAD-ARG --as-of must be YYYY-MM-DD\n")
        return 2

    material_cache = {}
    errors, notes, legacy, loaded = validate(paths, strict_legacy=args.strict, as_of=args.as_of,
                                             material_cache=material_cache)
    fixture_lines, fixture_failures = ([], [])
    if args.expect_reject:
        fixture_lines, fixture_failures = run_fixtures(args.expect_reject, args.strict, material_cache)

    counts = count_by_class(errors)
    sys.stdout.write("files=%d rejects=%d missing_field=%d bad_enum=%d verbatim=%d benchmark=%d bookkeeping=%d legacy=%d\n"
                     % (len(paths), len(errors), counts.get(u"MISSING_FIELD", 0),
                        counts.get(u"BAD_ENUM", 0), counts.get(u"VERBATIM", 0),
                        counts.get(u"BENCHMARK", 0), counts.get(u"BOOKKEEPING", 0), len(legacy)))
    sys.stdout.write("fixtures_dir=%s fixture_failures=%d\n"
                     % (ascii(args.expect_reject or "-"), len(fixture_failures)))

    if args.report:
        text = build_report(args, errors, notes, legacy, fixture_lines, fixture_failures, loaded)
        directory = os.path.dirname(args.report)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with io.open(args.report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        sys.stdout.write("REPORT %s bytes=%d\n" % (ascii(os.path.basename(args.report)), len(text.encode("utf-8"))))

    if args.dump_summary and args.summary_out:
        lines = [u"id\ttype\tindustry\tregion\teffect_kind\teffect_basis\tbenchmark_use\tconf\treview_due\tstatus"]
        for _, docs in loaded:
            for doc in docs:
                if is_legacy(doc):
                    continue
                lines.append(u"\t".join([unicode_cell(doc, k) for k in
                                         ("id", "type", "industry", "region", "effect_kind",
                                          "effect_basis", "benchmark_use", "confidence",
                                          "review_due", "status")]))
        with io.open(args.summary_out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(u"\n".join(lines) + u"\n")
        sys.stdout.write("SUMMARY %s rows=%d\n" % (ascii(os.path.basename(args.summary_out)), len(lines) - 1))

    if fixture_failures:
        return 3
    return 1 if errors else 0


def unicode_cell(doc, key):
    return doc.get(key) if not isinstance(doc.get(key), bool) else str(doc.get(key)).lower()


if __name__ == "__main__":
    sys.exit(main())
