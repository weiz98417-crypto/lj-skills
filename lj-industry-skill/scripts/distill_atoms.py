#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""distill_atoms.py — 把 references/cases-official-samples.md 拆成知识原子（atoms-2）。

只拆不改写、不补数字：
  · 每个字段都从素材层对应那一行抄下来，逐字保留（含素材自己写的「未给第三方审计年份」「样本内未给工商全称」）
  · 素材没有量化效果 → effect_kind=not_quantified、effect_quote 写「该样本未给量化效果」，绝不补一个百分比
  · 素材没写口径、页码、场景、举措 → 写「未给口径说明」「未给页码」「未给场景标签」「未给举措描述」
  · 拆出来的条数与素材层小标题里声明的条数对不上 → 报错停住，不出半个文件

只有三列是派生的，且全是机械规则、不引入新事实（口径见 references/user-knowledge-base/ATOMS_SCHEMA.md）：
  benchmark_use / benchmark_note ← 素材层那条自己写的「能否当行业基准」那句话（C 节用它的出处行末段）
  effect_basis / third_party_measured ← 素材层的 source_type 与口径行里「企业自报 / 官方汇编统计 / 趋势转述 / 独立审计」字样
  review_due ← accessed_on + review_days（案例 90 天、宏观与行业 31 天，按 data-source-guide.md 九的口径）
  id ← 小节字母 + 段内序号（zjtx-a01 … zjtx-c03）

不写时间戳、不读「今天」：同一份素材跑两次，输出逐字节一致。

用法:
  python scripts/distill_atoms.py                 # 默认：素材层 → 技能目录原子文件 + 工作区 atoms_pilot/ 副本
  python scripts/distill_atoms.py --dry-run       # 只抽取与计数，不落盘
  python scripts/distill_atoms.py --material <md> --out <jsonl> [--pilot-dir <dir>] [--schema <md>]

stdout 只打 ASCII（这台机器的控制台是 cp936，中文打出来是乱码），中文结论一律落文件。
"""

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SUITE_ROOT = os.path.dirname(SKILL_DIR)
SKILL_NAME = os.path.basename(SKILL_DIR)

DEFAULT_MATERIAL = os.path.join(SKILL_DIR, "references", "cases-official-samples.md")
DEFAULT_KB_DIR = os.path.join(SKILL_DIR, "references", "user-knowledge-base")
DEFAULT_OUT = os.path.join(DEFAULT_KB_DIR, "atoms-official-samples.jsonl")
DEFAULT_SCHEMA = os.path.join(DEFAULT_KB_DIR, "ATOMS_SCHEMA.md")
DEFAULT_PILOT = os.path.join(SUITE_ROOT, SKILL_NAME + "-workspace", "atoms_pilot")

MATERIAL_REL = "references/cases-official-samples.md"
ID_PREFIX = "zjtx"

# 素材没写的，就照实写「未给」，一个字段都不补
NO_CALIBER = u"未给口径说明"
NO_PAGE = u"未给页码"
NO_EFFECT = u"该样本未给量化效果"
NO_SCENARIO = u"未给场景标签"
NO_ACTION = u"未给举措描述"

REVIEW_DAYS = {u"case": 90, u"data": 31}   # 案例 90 天、宏观与行业 31 天
CN_NUM = {u"一": 1, u"二": 2, u"三": 3, u"四": 4, u"五": 5,
          u"六": 6, u"七": 7, u"八": 8, u"九": 9, u"十": 10}
THIRD_PARTY_TOKENS = (u"独立审计", u"第三方审计", u"第三方测量", u"第三方检测", u"独立核验", u"独立测试")
NEGATIONS = (u"未", u"非", u"无", u"没有")

DEFAULT_BLIND_CASE = (u"本批全为制造业细分集群，政务/医疗/金融/教育/能源/物流无同类素材（素材层 E 节）")
DEFAULT_BLIND_MACRO = u"仅绍兴袜业有宏观口径，其余行业的宏观节本层未逐条抽取（素材层 C 节注）"
# E 节可以用这两行把盲区口径写死在素材层里，脚本照抄、不自己编：
#   - 原子 blind_spot（企业条目）：…
#   - 原子 blind_spot（宏观条目）：…
BLIND_KEYS = {u"企业条目": u"case", u"宏观条目": u"macro"}


def read_blind_spot(material_text):
    out = {}
    for m in re.finditer(u"^- 原子 blind_spot（(.+?)）：(.+)$", material_text, re.M):
        key = BLIND_KEYS.get(m.group(1).strip())
        if key:
            out[key] = m.group(2).strip()
    return out.get(u"case", DEFAULT_BLIND_CASE), out.get(u"macro", DEFAULT_BLIND_MACRO)


KEY_ORDER = [
    "schema_version", "id", "type", "industry", "region", "title", "org", "scenario", "action",
    "effect_kind", "effect_quote", "caliber", "source_type", "publisher", "published_on",
    "accessed_on", "source_url", "source_page", "material_file", "material_entry",
    "subject_scope", "effect_basis", "third_party_measured", "benchmark_use", "benchmark_note",
    "org_exact", "publisher_verified", "confidence", "blind_spot",
    "review_days", "review_due", "expire_if", "status", "note",
]


class DistillError(Exception):
    """抽取对不上就停住：宁可不出文件，也不出一条没来源的原子。"""


def read_text(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_label(segment):
    """素材用全角竖线分段，段内常带自己的标签（发布方：… / 发布时间：…）；有冒号就取冒号之后。"""
    return segment.split(u"：", 1)[1].strip() if u"：" in segment else segment.strip()


def split_pipes(value):
    return [p.strip() for p in value.split(u"｜")]


def kv_map(lines, where):
    """把 '- 标签：值' 行解析成 {归一化标签: 值}；归一化 = 去掉标签后的全角括注。"""
    out, extra = {}, []
    for raw in lines:
        text = raw.strip()
        if not text:
            continue
        m = re.match(r"^-\s*([^：]+)：(.*)$", text)
        if not m:
            extra.append(text)
            continue
        label = m.group(1).strip().split(u"（")[0].strip()
        if label in out:
            raise DistillError(u"同一条素材里标签重复：%s（%s）" % (label, where))
        out[label] = m.group(2).strip()
    if extra:
        raise DistillError(u"%s 里有读不懂的行：%s" % (where, extra[0][:40]))
    return out


def negated(text, start, window=3):
    head = text[max(0, start - window):start]
    return any(n in head for n in NEGATIONS)


def has_third_party_measurement(*texts):
    """素材自己写明的第三方测量/审计才算数。'未独立审计'、'未经独立审计'、'未给第三方审计年份' 都不算。"""
    joined = u"\n".join(t for t in texts if t)
    for token in THIRD_PARTY_TOKENS:
        for m in re.finditer(re.escape(token), joined):
            if not negated(joined, m.start()):
                return True
    return False


def derive_effect_basis(entry, effect_kind, third_party):
    caliber = entry.get("caliber", u"")
    source_type = entry.get("source_type", u"")
    if u"趋势转述" in caliber:
        return u"trend_restated_unattributed"
    if u"官方汇编统计" in caliber or u"地区×行业级" in caliber:
        return u"official_regional_cluster_statistic"
    if effect_kind == "not_quantified":
        return u"no_effect_reported"
    if third_party:
        return u"third_party_measured"
    if u"企业自报" in source_type or u"企业自述" in source_type:
        return u"single_enterprise_self_report"
    raise DistillError(u"素材这条读不出效果口径，不敢替它判：%s" % entry.get("title", u"?"))


def derive_benchmark(text, where):
    """benchmark_use 只照素材层自己写的那句话判；素材没写就报错，不许临场推断。"""
    if not text:
        raise DistillError(u"素材层这条没写「能否当行业基准」，不能凭猜测填 benchmark_use：%s" % where)
    if text.startswith(u"不能") or u"绝不可当" in text or u"不可升级成行业平均" in text:
        return u"no", text
    if u"可作行业级参考" in text:
        return u"regional_reference", text
    if u"可当行业基准" in text or u"可作行业基准" in text:
        return u"industry_baseline", text
    raise DistillError(u"素材层的「能否当行业基准」读不出结论，不敢替它决定：%s" % text[:40])


def derive_subject_scope(entry, has_org):
    caliber = entry.get("caliber", u"")
    if u"趋势转述" in caliber:
        return u"industry_trend"
    if u"官方汇编统计" in caliber or u"地区×行业级" in caliber:
        return u"region_cluster"
    if has_org:
        return u"single_enterprise"
    raise DistillError(u"%s：既没有企业名也不是宏观口径，subject_scope 判不出来" % entry.get("title", u"?"))


def add_days(day_str, days):
    return (datetime.date.fromisoformat(day_str) + datetime.timedelta(days=days)).isoformat()


def iso_date(value, where):
    try:
        return datetime.date.fromisoformat(value).isoformat()
    except Exception:
        raise DistillError(u"%s 的日期读不出来（应为 YYYY-MM-DD）：%s" % (where, value))


def expire_if(atom):
    """失效条件写在这条原子上，不靠下次临场想起来。"""
    rules = [
        u"用 source_url 复访失败（404/超时/返回的不是原文件）→ 本条作废，status 改 retired 并记下访问失败的日期",
        u"自 accessed_on 起满 %d 天未复访 → status 改 needs_recheck，引用前先重访一次" % atom["review_days"],
    ]
    if atom["benchmark_use"] == "no":
        rules.append(u"被讲成行业平均、渗透率或行业普遍水平 → 属误用：本条 subject_scope=%s，只作同行对标线索"
                     % atom["subject_scope"])
    else:
        rules.append(u"只在该地区该行业范围内引用；要跨地区、跨行业或全国口径 → 本条降级为线索")
    if atom["effect_kind"] == "quantified" and not atom["third_party_measured"]:
        rules.append(u"同场景出现第三方测量或审计读数 → 本条自报数改作历史线索，效果预期以新读数为准")
    if atom["effect_kind"] == "not_quantified":
        rules.append(u"被用来支撑任何 ROI 或提效百分比断言 → 属误用：本条未给量化效果")
    if atom["subject_scope"] == "industry_trend":
        rules.append(u"引用当次实时检索取不到旁证 → 不得写进对外材料")
    return rules


def derive_confidence(atom):
    """confidence 按 ATOMS_SCHEMA.md 写的规则机械推：无链接 / 主体不确切 / 趋势转述 → low，其余单官方源 → medium。
    high 要 ≥2 个独立源交叉一致，本批每条都只有一个来源，所以一条都到不了 high。"""
    if not atom["source_url"] or atom["source_url"].startswith(u"未给"):
        return "low"
    if atom["effect_basis"] == u"trend_restated_unattributed":
        return "low"
    if atom["subject_scope"] == u"single_enterprise" and not atom["org_exact"]:
        return "low"
    if not atom["publisher_verified"]:
        return "low"
    return "medium"


def build_note(atom, source_doc):
    parts = [u"素材：%s" % source_doc]
    if atom["effect_kind"] == "not_quantified":
        parts.append(u"本条只说明这类场景在国内中小企业已被真实做过，不能拿它支撑任何 ROI/提效% 断言（素材层 B 节）")
    if atom["subject_scope"] == u"single_enterprise" and not atom["org_exact"]:
        parts.append(u"企业主体名照素材原样保留（素材未给工商全称），不要补一个全称")
    if not atom["publisher_verified"]:
        parts.append(u"发布方在该样本的可提取文本层未印出，对外引用以 zjtx 平台署名页为准（素材层 E 节）")
    if atom["subject_scope"] == u"industry_trend":
        parts.append(u"趋势转述、未点名单一企业、未经独立审计（素材层 C 节原文）")
    return u"；".join(parts)


def split_two(value, sep, where):
    parts = [p.strip() for p in value.split(sep)]
    if len(parts) != 2:
        raise DistillError(u"%s 拆不出两段：%s" % (where, value))
    return parts[0], parts[1]


def build_atom(fields, letter, seq, material_entry_title, source_doc, blind=(DEFAULT_BLIND_CASE, DEFAULT_BLIND_MACRO)):
    """fields: 归一化后的素材字段（标签 → 值），含 __org__ 与 caliber。"""
    effect_raw = fields.get(u"效果数字", u"")
    effect_kind = "quantified" if effect_raw else "not_quantified"
    if effect_kind == "quantified":
        m = re.match(u"^「(.+)」$", effect_raw)
        if not m:
            raise DistillError(u"效果数字那行没被「」包住，逐字回指无从判定：%s" % material_entry_title)
        effect_quote = m.group(1)
    else:
        effect_line = fields.get(u"效果", u"")
        if NO_EFFECT not in effect_line:
            raise DistillError(u"素材层这条的「效果」行没写「%s」，形状与预期不符：%s"
                               % (NO_EFFECT, material_entry_title))
        effect_quote = NO_EFFECT

    industry, region = split_two(fields[u"行业·地区"], u"／", material_entry_title)
    src_parts = split_pipes(fields[u"来源"])
    if len(src_parts) != 4:
        raise DistillError(u"%s 的来源行不是 素材名｜发布方｜发布时间｜访问日期 四段" % material_entry_title)
    doc_in_material, publisher, published_on, accessed_on = (src_parts[0], strip_label(src_parts[1]),
                                                             strip_label(src_parts[2]), iso_date(strip_label(src_parts[3]),
                                                                                                 material_entry_title))
    if doc_in_material != source_doc:
        raise DistillError(u"%s 的素材名与脚本解析出的对不上：%s / %s"
                           % (material_entry_title, doc_in_material, source_doc))
    # 真核一道：这条素材声称来自哪份样本，与它自己给的那条直链解出的文件名是不是同一个
    url_doc = pdf_name_from_url(fields[u"出处 URL"])
    if url_doc != doc_in_material:
        raise DistillError(u"%s 的来源名与出处直链对不上：%s / %s"
                           % (material_entry_title, doc_in_material, url_doc))
    org = fields.get("__org__")
    subject_scope = derive_subject_scope(fields, bool(org))
    third_party = has_third_party_measurement(fields.get(u"source_type", u""), fields.get(u"caliber", u""))
    bench_text = fields.get(u"能否当行业基准") or fields.get(u"caliber", u"")
    benchmark_use, benchmark_note = derive_benchmark(bench_text, material_entry_title)
    effect_basis = derive_effect_basis(fields, effect_kind, third_party)
    atom_type = u"case" if subject_scope == u"single_enterprise" else u"data"
    review_days = REVIEW_DAYS[atom_type]

    atom = {
        "schema_version": "atoms-2",
        "id": "%s-%s%02d" % (ID_PREFIX, letter.lower(), seq),
        "type": atom_type,
        "industry": industry,
        "region": region,
        "title": material_entry_title,
        "org": org if org else None,
        "scenario": fields.get(u"对应场景", NO_SCENARIO),
        "action": fields.get(u"转型举措", fields.get(u"举措", NO_ACTION)),
        "effect_kind": effect_kind,
        "effect_quote": effect_quote,
        "caliber": fields.get(u"caliber", NO_CALIBER),
        "source_type": fields[u"source_type"],
        "publisher": publisher,
        "published_on": published_on,
        "accessed_on": accessed_on,
        "source_url": fields[u"出处 URL"],
        "source_page": fields.get(u"页码定位", NO_PAGE),
        "material_file": MATERIAL_REL,
        "material_entry": material_entry_title,
        "subject_scope": subject_scope,
        "effect_basis": effect_basis,
        "third_party_measured": third_party,
        "benchmark_use": benchmark_use,
        "benchmark_note": benchmark_note,
        "org_exact": bool(org) and (u"未给" not in org),
        "publisher_verified": u"未核实" not in publisher,
        "confidence": "medium",
        "blind_spot": (blind[0] if subject_scope == u"single_enterprise" else blind[1]),
        "review_days": review_days,
        "review_due": add_days(accessed_on, review_days),
        "expire_if": [],
        "status": "active",
        "note": u"",
    }
    atom["confidence"] = derive_confidence(atom)
    atom["expire_if"] = expire_if(atom)
    atom["note"] = build_note(atom, source_doc)
    return atom


def parse_case_entries(header_line, body, letter, atoms, blind):
    blocks = re.split(u"^### ", body, flags=re.M)[1:]
    declared = re.search(u"（共 (\\d+) 条）", header_line)
    if declared is None:
        raise DistillError(u"素材层 %s 节标题里没有「（共 N 条）」，无法核对条数：%s" % (letter, header_line))
    n_decl = int(declared.group(1))
    if n_decl != len(blocks):
        raise DistillError(u"素材层 %s 节声明 %d 条，实际解析到 %d 条" % (letter, n_decl, len(blocks)))
    for idx, block in enumerate(blocks, 1):
        lines = block.splitlines()
        heading = lines[0].strip()
        m = re.match(u"^(案例|定性)\\s*\\d+：(.+)$", heading)
        if not m:
            raise DistillError(u"%s 节小标题形状不认识：%s" % (letter, heading))
        fields = kv_map(lines[1:], heading)
        fields[u"__org__"] = m.group(2)
        fields[u"caliber"] = fields.get(u"时间口径", NO_CALIBER)
        source_doc = split_pipes(fields[u"来源"])[0]
        atoms.append(build_atom(fields, letter, idx, heading, source_doc, blind))
    return len(blocks)


def pdf_name_from_url(url):
    tail = urllib.parse.unquote(url.split("/")[-1])
    return tail[:-4] if tail.endswith(".pdf") else tail


def parse_macro_entries(body, atoms, blind):
    """C 节：'- **标题**（页码）：「原话」' 加两条缩进子行（出处、完整直链）。"""
    blocks = re.split(u"^- \\*\\*", body, flags=re.M)[1:]
    note = re.search(u"注：以上([一二三四五六七八九十]+)条均属", body)
    if note is None:
        raise DistillError(u"素材层 C 节末尾没有「注：以上N条均属…」这句，无法核对条数")
    n_decl = CN_NUM[note.group(1)]
    if n_decl != len(blocks):
        raise DistillError(u"素材层 C 节声明 %d 条，实际解析到 %d 条" % (n_decl, len(blocks)))
    for idx, block in enumerate(blocks, 1):
        lines = block.splitlines()
        head = re.match(u"^(.+?)\\*\\*（(.+?)）：「(.+?)」", lines[0].strip())
        if not head:
            raise DistillError(u"C 节第 %d 条形状不认识：%s" % (idx, lines[0][:40]))
        title, page, quote = head.group(1).strip(), head.group(2).strip(), head.group(3)
        sub = {}
        for raw in lines[1:]:
            text = raw.strip()
            if not text or text.startswith(u">"):
                continue     # 小节末尾的「> 注：以上三条均属…」是节注，不是条目字段
            m = re.match(u"^-\s*([^：]+)：(.*)$", text)
            if not m:
                raise DistillError(u"C 节 %s 里有读不懂的行：%s" % (title, text[:40]))
            sub[m.group(1).strip()] = m.group(2).strip()
        src = split_pipes(sub[u"出处"])
        if len(src) != 5:
            raise DistillError(u"C 节 %s 的出处行不是五段：%s" % (title, sub[u"出处"][:40]))
        publisher, published_on, short_url, accessed, caliber = src
        if not short_url.startswith("http"):
            raise DistillError(u"C 节 %s 出处行第三段不是链接（素材层形状变了，先回去核对素材）" % title)
        if not accessed.startswith(u"访问"):
            raise DistillError(u"C 节 %s 出处行第四段不是访问日期" % title)
        accessed_date = iso_date(re.search(u"(\\d{4}-\\d{2}-\\d{2})", accessed).group(1), title)
        # 素材层为排版把直链写成 ….pdf（不可回访），真正能点的是「完整直链」那一条
        url = sub[u"完整直链"] if u"…" in short_url else short_url
        industry, place = split_two(title, u"·", title)
        source_doc = pdf_name_from_url(url)
        fields = {
            u"行业·地区": u"%s ／ %s" % (industry, publisher.split(u"市")[0]),
            u"对应场景": NO_SCENARIO,
            u"转型举措": NO_ACTION,
            u"效果数字": u"「%s」" % quote,
            u"页码定位": page,
            u"来源": u"%s｜发布方：%s｜发布时间：%s｜访问日期：%s" % (source_doc, publisher, published_on, accessed_date),
            u"出处 URL": url,
            u"source_type": u"官方（地方主管部门汇编）·%s" % caliber,
            u"能否当行业基准": u"",
            u"__org__": None,
            u"caliber": caliber,
            u"title": title,
        }
        atom = build_atom(fields, u"C", idx, title, source_doc, blind)
        atom[u"scenario"] = NO_SCENARIO
        atoms.append(atom)
    return len(blocks)


def build_atoms(material_text):
    blind_case, blind_macro = read_blind_spot(material_text)
    sections = {}
    for letter in (u"A", u"B", u"C"):
        m = re.search(u"^## %s\\.[^\\n]*\\n(.*?)(?=^## |\\Z)" % letter, material_text, re.M | re.S)
        if not m:
            raise DistillError(u"素材层找不到 %s 节，形状与脚本预期不符，停住不拆" % letter)
        sections[letter] = (m.group(0).split("\n", 1)[0].strip(), m.group(1))
    if re.search(u"^## D\\.", material_text, re.M) is None:
        raise DistillError(u"素材层没有 D 节（本轮挡掉的条目），确认不了这批的边界，停住")
    if re.search(u"^## E\\.", material_text, re.M) is None:
        raise DistillError(u"素材层没有 E 节（已知盲区），这批素材不能不带盲区就发出去")

    atoms = []
    counts = {}
    counts[u"A"] = parse_case_entries(sections[u"A"][0], sections[u"A"][1], u"A", atoms, (blind_case, blind_macro))
    counts[u"B"] = parse_case_entries(sections[u"B"][0], sections[u"B"][1], u"B", atoms, (blind_case, blind_macro))
    counts[u"C"] = parse_macro_entries(sections[u"C"][1], atoms, (blind_case, blind_macro))
    return atoms, counts


def render(atoms):
    lines = []
    for atom in atoms:
        if set(atom) != set(KEY_ORDER):
            raise DistillError(u"原子 %s 的字段与 KEY_ORDER 不一致" % atom.get(u"id"))
        ordered = dict((k, atom[k]) for k in KEY_ORDER)
        lines.append(json.dumps(ordered, ensure_ascii=False, separators=(",", ":")))
    ids = [a[u"id"] for a in atoms]
    if len(ids) != len(set(ids)):
        raise DistillError(u"id 重复：%s" % [i for i in set(ids) if ids.count(i) > 1])
    return "\n".join(lines) + "\n"


def write_atomic(path, text):
    directory = os.path.dirname(path)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--material", default=DEFAULT_MATERIAL)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--pilot-dir", default=DEFAULT_PILOT)
    ap.add_argument("--schema", default=DEFAULT_SCHEMA)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    try:
        atoms, counts = build_atoms(read_text(args.material))
        payload = render(atoms)
    except DistillError as exc:
        sys.stdout.write("ABORT %s\n" % ascii(str(exc)))
        return 3
    except Exception as exc:            # 抽取脚本坏了就给个明确退出码，别静默写出半个文件
        sys.stdout.write("ERROR %s: %s\n" % (type(exc).__name__, ascii(str(exc))))
        return 4

    quantified = sum(1 for a in atoms if a[u"effect_kind"] == "quantified")
    third = sum(1 for a in atoms if a[u"third_party_measured"])
    bench = {}
    for a in atoms:
        bench[a[u"benchmark_use"]] = bench.get(a[u"benchmark_use"], 0) + 1
    sys.stdout.write("material=%s atoms=%d A=%d B=%d C=%d\n"
                     % (ascii(os.path.basename(args.material)), len(atoms),
                        counts[u"A"], counts[u"B"], counts[u"C"]))
    sys.stdout.write("quantified=%d not_quantified=%d third_party=%d benchmark_use=%s\n"
                     % (quantified, len(atoms) - quantified, third,
                        ascii(json.dumps(bench, sort_keys=True))))
    if args.dry_run:
        sys.stdout.write("DRY-RUN nothing written\n")
        return 0

    write_atomic(args.out, payload)
    sys.stdout.write("WROTE %s sha256=%s\n" % (ascii(args.out), sha256(args.out)[:16]))
    # 工作区留档只在开发树里写：运行时装到 ~/.qoder/skills 时，pilot 目录不存在，
    # 那就只写技能目录那一份，别在使用者家目录下凭空开一个工作区。
    pilot_copy = os.path.join(args.pilot_dir, "official-samples.atoms.jsonl")
    if os.path.isdir(args.pilot_dir):
        write_atomic(pilot_copy, payload)
        sys.stdout.write("WROTE %s sha256=%s\n" % (ascii(pilot_copy), sha256(pilot_copy)[:16]))
    else:
        sys.stdout.write("SKIP  pilot copy, dir absent: %s\n" % ascii(args.pilot_dir))
    if os.path.isfile(args.schema) and os.path.isdir(args.pilot_dir):
        schema_copy = os.path.join(args.pilot_dir, "ATOMS_SCHEMA.md")
        write_atomic(schema_copy, read_text(args.schema))
        sys.stdout.write("SYNC  %s <- %s\n" % (ascii(schema_copy), ascii(args.schema)))
    elif not os.path.isfile(args.schema):
        sys.stdout.write("WARN  schema missing: %s\n" % ascii(args.schema))
    if os.path.isdir(args.pilot_dir):
        sys.stdout.write("next  : python scripts/validate_atoms.py --report %s\n"
                         % ascii(os.path.join(args.pilot_dir, "atoms_pilot_report.txt")))
    else:
        sys.stdout.write("next  : python scripts/validate_atoms.py\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
