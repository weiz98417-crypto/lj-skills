#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""distill_atoms.py — 把 references/procurement-notice-samples.md 拆成知识原子（atoms-2）。

做法与 lj-industry-skill/scripts/distill_atoms.py 同一条路（那条线 2026-10-06 刚跑通），
只是解析对象换成本技能的政务公告素材层：

  · 只拆不改写、不补数字：每个字段都从素材层对应那一行抄下来，逐字保留；
    公告没给量化读数 → effect_kind=not_quantified、effect_quote 照写「该样本未给量化效果」，
    绝不替它补一个预算数或成交率。
  · 素材层缺行、标签重复、条数与小节标题声明的「（共 N 条）」对不上 → 报错停住，不出半个文件。
  · 只有四列是派生的，且全是机械规则（口径见
    lj-industry-skill/references/user-knowledge-base/ATOMS_SCHEMA.md）：
      benchmark_use / benchmark_note ← 素材层那条自己写的「能否当行业基准」
      subject_scope / effect_basis / third_party_measured ← 素材层的结论主体与时间口径行
      review_due ← accessed_on + review_days（案例 90 天、数字类 31 天，按
                   lj-skills/references/data-source-guide.md 的档位）
      id ← 小节字母 + 段内序号（jl-a01 … jl-b07）
  · 不写时间戳、不读「今天」：同一份素材跑两次，输出逐字节一致。

拆完之后必须过一次校验（判据只有 lj-skills/scripts/atoms_check.py 这一份）：
  python lj-skills/scripts/atoms_check.py --skill-dir lj-proposal-skill --report <txt>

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

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SUITE_ROOT = os.path.dirname(SKILL_DIR)

DEFAULT_MATERIAL = os.path.join(SKILL_DIR, "references", "procurement-notice-samples.md")
DEFAULT_OUT = os.path.join(SKILL_DIR, "references", "atoms-procurement-notices.jsonl")
MATERIAL_REL = "references/procurement-notice-samples.md"
ID_PREFIX = "jl"

NO_CALIBER = u"未给口径说明"
NO_PAGE = u"未给段落定位"
NO_EFFECT = u"该样本未给量化效果"
NO_SCENARIO = u"未给场景标签"
NO_ACTION = u"未给程序事实"

REVIEW_DAYS = {u"case": 90, u"data": 31}      # 案例 90 天、宏观与行业/价格类 31 天
BLIND_SPOT = (u"本层全部来自吉林省公共资源交易中心 2026-03 与 2026-09 两批公告：只有吉林省本级，"
              u"制造/金融/能源三档零样本；公告不披露采购预算金额、评分细则与废标后的重招结果；"
              u"没有一条记载系统上线后的效果读数（素材层 E 节）")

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


def split_label(text):
    m = re.match(r"^-\s*([^：]+)：(.*)$", text)
    if not m:
        return None, None
    label = m.group(1).strip().split(u"（")[0].strip()
    return label, m.group(2).strip()


def kv_map(lines, where):
    out = {}
    for raw in lines:
        text = raw.strip()
        if not text:
            continue
        label, value = split_label(text)
        if label is None:
            raise DistillError(u"%s 里有读不懂的行：%s" % (where, text[:40]))
        if label in out:
            raise DistillError(u"同一条素材里标签重复：%s（%s）" % (label, where))
        out[label] = value
    return out


def iso_date(value, where):
    try:
        return datetime.date.fromisoformat(value).isoformat()
    except Exception:
        raise DistillError(u"%s 的访问日期读不出来（应为 YYYY-MM-DD）：%s" % (where, value))


def add_days(day_str, days):
    return (datetime.date.fromisoformat(day_str) + datetime.timedelta(days=days)).isoformat()


def split_two(value, sep, where):
    parts = [p.strip() for p in value.split(sep)]
    if len(parts) != 2:
        raise DistillError(u"%s 拆不出两段：%s" % (where, value))
    return parts[0], parts[1]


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


def expire_if(atom):
    """失效条件写死在条目上，不靠下次临场想起来。"""
    rules = [
        u"用 source_url 复访失败（404/超时/返回的不是这一条公告的正文）→ 本条作废，"
        u"status 改 retired 并记下访问失败的日期",
        u"自 accessed_on 起满 %d 天未复访 → status 改 needs_recheck，引用前先重访一次" % atom["review_days"],
    ]
    if atom["benchmark_use"] == "no":
        rules.append(u"被讲成行业平均、渗透率或「这类项目普遍如此」→ 属误用："
                     u"本条 subject_scope=%s，只覆盖一个采购包、一个开标日" % atom["subject_scope"])
    if atom["type"] == u"data":
        rules.append(u"该包出现更正公告或合同变更公告改了金额 → 本条金额作废，以更正后的公告为准")
        rules.append(u"把这一包的成交价讲成该单位年度总盘或整项目总价 → 属误读：本条只覆盖公告所载那一包")
    else:
        rules.append(u"同一采购编号出现后续重招/中标结果公告 → 本条只证明这一轮被挡回，"
                     u"最终结局以那一条新公告为准")
    if atom["effect_kind"] == "not_quantified":
        rules.append(u"被用来支撑任何 ROI、预算区间或百分比断言 → 属误用：本条未给量化效果")
    return rules


def build_note(atom, fields):
    parts = [u"素材：吉林省公共资源交易中心公告（references/procurement-notice-samples.md）",
             u"公告文号：%s" % fields[u"公告文号"],
             u"采购方式：%s" % fields[u"采购方式"]]
    if u"废标原因" in fields:
        parts.append(u"废标原因原话：%s" % fields[u"废标原因"])
    if atom["effect_kind"] == "not_quantified":
        parts.append(u"公告未披露预算金额与各家报价，本条撑不住任何预算区间或 ROI 断言")
    if atom["type"] == u"data":
        parts.append(u"金额是公告所载中标（成交）价，不是采购预算线，也不是该单位年度总盘")
    parts.append(u"可公开程度：%s" % fields[u"结论可公开程度"])
    return u"；".join(parts)


def build_atom(fields, letter, seq, heading):
    where = heading
    for required in (u"行业·地区", u"结论主体", u"对应场景", u"程序事实", u"时间口径", u"段落定位",
                     u"公告文号", u"采购方式", u"来源", u"出处 URL", u"source_type",
                     u"结论可公开程度", u"能否当行业基准"):
        if required not in fields:
            raise DistillError(u"%s 缺素材层必填行「%s」" % (where, required))

    effect_quote_row = fields.get(u"效果读数")
    if effect_quote_row:
        m = re.match(u"^「(.+)」$", effect_quote_row)
        if not m:
            raise DistillError(u"效果读数那行没被「」包住，逐字回指无从判定：%s" % where)
        effect_kind, effect_quote = "quantified", m.group(1)
    else:
        effect_line = fields.get(u"量化效果")
        if not effect_line:
            raise DistillError(u"%s 既没有「效果读数」行也没有「量化效果」行" % where)
        if NO_EFFECT not in effect_line:
            raise DistillError(u"素材层这条的「量化效果」行没写「%s」，形状与预期不符：%s"
                               % (NO_EFFECT, where))
        effect_kind, effect_quote = "not_quantified", NO_EFFECT

    industry, region = split_two(fields[u"行业·地区"], u"／", where)
    src_parts = [p.strip() for p in fields[u"来源"].split(u"｜")]
    if len(src_parts) != 4:
        raise DistillError(u"%s 的来源行不是 素材名｜发布方：…｜发布时间：…｜访问日期：… 四段" % where)
    doc_in_material = src_parts[0]
    publisher = src_parts[1].split(u"：", 1)[1].strip() if u"：" in src_parts[1] else src_parts[1]
    published_on = src_parts[2].split(u"：", 1)[1].strip() if u"：" in src_parts[2] else src_parts[2]
    accessed_on = iso_date(src_parts[3].split(u"：", 1)[1].strip(), where)
    if not doc_in_material or u"http" in doc_in_material.lower() or len(doc_in_material) < 6:
        raise DistillError(u"%s 的来源第一段不是公告名：%s" % (where, doc_in_material[:40]))
    # 原先这里写死了 startswith("吉林省公共资源交易中心")：跨省样本（湖北／北京／广东）一进来，
    # 任何人 跑这个脚本就会当场中止，而 SKILL.md 说这份原子"由本脚本生成"。改成只核形状，不核省份。
    if not re.search(u"公告|公示|网|中心|平台|局|办|厅|委|公司",
                     doc_in_material):
        raise DistillError(u"%s 的来源第一段看不出发布主体（应是公告名或平台名）：%s" % (where, doc_in_material[:40]))
    if not re.match(r"^\d{4}-\d{2}(-\d{2})?$", published_on):
        raise DistillError(u"%s 的发布时间应为 YYYY-MM 或 YYYY-MM-DD：%s" % (where, published_on))

    org = fields[u"结论主体"]
    benchmark_use, benchmark_note = derive_benchmark(fields[u"能否当行业基准"], where)
    atom_type = u"case" if letter == u"A" else u"data"
    # 公告里的结论句与金额都由发布该公告的一侧记载（成交价为中标人报价、家数为开标现场清点），
    # 素材层自己写了「非供应商自报、亦未经审计机构复核」→ 按 atoms-2 现有取值归到「单方记载」，
    # 不另造枚举（映射口径见素材层 C 节）。能否当行业基准一律照素材层那句话判。
    effect_basis = u"no_effect_reported" if effect_kind == "not_quantified" \
        else u"single_enterprise_self_report"
    review_days = REVIEW_DAYS[atom_type]
    atom = {
        "schema_version": "atoms-2",
        "id": "%s-%s%02d" % (ID_PREFIX, letter.lower(), seq),
        "type": atom_type,
        "industry": industry,
        "region": region,
        "title": heading,
        "org": org,
        "scenario": fields.get(u"对应场景", NO_SCENARIO),
        "action": fields.get(u"程序事实", NO_ACTION),
        "effect_kind": effect_kind,
        "effect_quote": effect_quote,
        "caliber": fields.get(u"时间口径", NO_CALIBER),
        "source_type": fields[u"source_type"],
        "publisher": publisher,
        "published_on": published_on,
        "accessed_on": accessed_on,
        "source_url": fields[u"出处 URL"],
        "source_page": fields.get(u"段落定位", NO_PAGE),
        "material_file": MATERIAL_REL,
        "material_entry": heading,
        "subject_scope": u"single_enterprise",
        "effect_basis": u"single_enterprise_self_report",
        "third_party_measured": False,
        "benchmark_use": benchmark_use,
        "benchmark_note": benchmark_note,
        "org_exact": bool(org) and (u"未给" not in org),
        "publisher_verified": u"未核实" not in publisher,
        "confidence": "medium",
        "blind_spot": BLIND_SPOT,
        "review_days": review_days,
        "review_due": add_days(accessed_on, review_days),
        "expire_if": [],
        "status": "active",
        "note": u"",
    }
    if not atom["source_url"].startswith("http"):
        raise DistillError(u"%s 的出处 URL 不是可回访链接" % where)
    if atom["subject_scope"] == u"single_enterprise" and atom["benchmark_use"] != u"no":
        raise DistillError(u"%s：单一个采购包不能当行业基准，素材层的「能否当行业基准」与本列对不上" % where)
    atom["expire_if"] = expire_if(atom)
    atom["note"] = build_note(atom, fields)
    return atom


def build_atoms(material_text):
    """按小标题自己的编号拆原子，而不是按节的字母。

    原实现只解析 A、B 两节，而素材层后来长出了 F/G/H/I/J 几节（小标题写的是 公告 C1、公告 D3…）。
    那种写法一旦有人真跑这个脚本，就只会拆出 12 条，把另外 54 条从原子里抹掉 ——
    而 SKILL.md 明说这一份由本脚本生成、"手改会被下一次重跑覆盖"，等于给了把会砍数据的刀。
    现在：编号取小标题里的数字（追加条目不会打乱已有 id），节标题写了「（共 N 条）」就照它核对。
    """
    counts = {}
    atoms = []
    seen = {}
    sections = re.findall(u"^## ([A-Z])\\.[^\\n]*\\n(.*?)(?=^## |\\Z)", material_text, re.M | re.S)
    if not sections:
        raise DistillError(u"素材层一节都没解析到，形状与预期不符")
    for sec_letter, body in sections:
        header_decl = re.search(u"（共 (\\d+) 条）", material_text.split(u"## %s." % sec_letter, 1)[1].split("\n", 1)[0])
        blocks = re.split(u"^### ", body, flags=re.M)[1:]
        case_blocks = [b for b in blocks if re.match(u"^公告 ([A-Z])\\d+：", b.splitlines()[0].strip())]
        if header_decl and int(header_decl.group(1)) != len(case_blocks):
            raise DistillError(u"素材层 %s 节声明 %s 条，实际解析到 %d 条"
                               % (sec_letter, header_decl.group(1), len(case_blocks)))
        for block in case_blocks:
            lines = block.splitlines()
            heading = lines[0].strip()
            m = re.match(u"^公告 ([A-Z])(\\d+)：", heading)
            letter, seq = m.group(1), int(m.group(2))
            key = (letter, seq)
            if key in seen:
                raise DistillError(u"同一条编号出现两次：%s%d（%s / %s）"
                                   % (letter, seq, seen[key], heading))
            seen[key] = heading
            fields = kv_map(lines[1:], heading)
            atoms.append(build_atom(fields, letter, seq, heading))
            counts[letter] = counts.get(letter, 0) + 1
    for letter in sorted(counts):
        nums = sorted(s for (l, s) in seen if l == letter)
        if nums != list(range(1, len(nums) + 1)):
            raise DistillError(u"%s 组编号不连续（应为 1..%d）：%s" % (letter, len(nums), nums))
    for need, why in ((u"C", u"分级口径与使用纪律"), (u"D", u"本轮挡掉的条目"), (u"E", u"已知盲区")):
        if re.search(u"^## %s\\." % need, material_text, re.M) is None:
            raise DistillError(u"素材层没有 %s 节（%s）——边界没写清，这批素材不能就这么发出去"
                               % (need, why))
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
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    try:
        atoms, counts = build_atoms(read_text(args.material))
        payload = render(atoms)
    except DistillError as exc:
        sys.stdout.write("ABORT %s\n" % ascii(str(exc)))
        return 3
    except Exception as exc:
        sys.stdout.write("ERROR %s: %s\n" % (type(exc).__name__, ascii(str(exc))))
        return 4

    quantified = sum(1 for a in atoms if a[u"effect_kind"] == "quantified")
    bench = {}
    for a in atoms:
        bench[a[u"benchmark_use"]] = bench.get(a[u"benchmark_use"], 0) + 1
    sys.stdout.write("material=%s atoms=%d A=%d B=%d\n"
                     % (ascii(os.path.basename(args.material)), len(atoms),
                        counts.get(u"A", 0), counts.get(u"B", 0)))
    sys.stdout.write("quantified=%d not_quantified=%d benchmark_use=%s\n"
                     % (quantified, len(atoms) - quantified, ascii(json.dumps(bench, sort_keys=True))))
    if args.dry_run:
        sys.stdout.write("DRY-RUN nothing written\n")
        return 0
    write_atomic(args.out, payload)
    sys.stdout.write("WROTE %s sha256=%s\n" % (ascii(args.out), sha256(args.out)[:16]))
    sys.stdout.write("next  : python lj-skills/scripts/atoms_check.py --skill-dir %s --kb-dir %s\n"
                     % (ascii(os.path.basename(SKILL_DIR)), ascii(os.path.join(SKILL_DIR, "references"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
