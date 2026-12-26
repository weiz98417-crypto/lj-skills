#!/usr/bin/env python3
"""print_clean.py — 简历交付前的打印正文禁词检查。

用法:
    python scripts/print_clean.py <文件...>            # 检查并报告
    python scripts/print_clean.py --json <文件...>     # 机器可读输出

文件可以是 PDF(推荐,即打印真实产物)或 HTML(近似:仅去注释与标签,
不模拟 @media print,判定以 PDF 为准)。

退出码: 0 = 打印正文干净;1 = 命中禁词;2 = 无法读取或抽取。

为什么要有这个脚本:教练只在对话里对用户讲的话("补齐前不写百分比"
"未进账本的不入稿")会被模型顺手写进简历正文,而打印出来就是一句
没人称的怪话。这条在 iteration-2/3/4 的 6 份交付件里 6 次全中,
提示词与断言措辞都没管住,所以改成确定性检查。
"""

import argparse
import json
import pathlib
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# 三组禁词,来源是 iteration-3/4/5 实际泄露进打印正文的句子
#
# 边界:本脚本只管"把只在对话里对用户说的话印进了简历"这一类(指令句、元标签、内部工作名词)。
# 字段留白(如 城市：【待补：意向城市】)不算泄露——用户明确要求用占位符,而技能禁止
# 编造事实;把留白判死等于逼模型去填一个假城市名。留白的处理由 eval 断言
# "未补齐必须声明此稿不可直接投递"负责,不在这里。
RULES = {
    "内部工作名词": [
        r"账本", r"主張", r"主张账本", r"已确认", r"待确认", r"不采用",
        r"risk_notes", r"verification_status", r"candidate_wording",
        r"claim[_\s-]?id", r"claim[_\s-]?\d", r"\bC\d+\b",
    ],
    "教练指令句": [
        r"补齐前不", r"補齐前不", r"补充后再", r"補充後再", r"有原文再写", r"不代填",
        r"勿留示例", r"再入稿", r"再展开", r"后填写", r"删本行", r"整行删除",
        r"没有出处就不写", r"不写没有出处", r"不估数", r"不虚构",
        r"以毕业证", r"毕业证书", r"成绩单", r"可回指",
        r"请提供", r"请补", r"请按", r"请核", r"确认后", r"確認後",
        r"待本人", r"以本人", r"本人补充", r"本人填写", r"留空", r"补写", r"补全",
        r"填写", r"投递前还", r"投递前按", r"打印前请", r"填掉", r"补完就能投",
        r"暂无可靠信息", r"未提供可核验", r"未进账", r"无需可删",
    ],
    "元标签当内容": [
        r"^[\s·\-–—]*(?:口径|边界|分工|说明|备注|待办)[^：:]{0,8}[：:]",
        r"[（(](?:待确认|待补|内部|草稿)[)）]",
    ],
    "占位说明当内容": [
        r"【[^】]{0,80}(?:不写|请勿|请补|请提|待你确认|写定性|无则|删|后再|后填写|以本人)",
        r"\[[^\]]{0,80}(?:do not|fill|delete)\]",
    ],
}

# 允许出现在打印正文里的占位标记:字段名类留白,不含动词
ALLOWED_PLACEHOLDER = re.compile(
    r"^【[^】]{0,24}】$"
)
ALLOWED_FIELD_WORDS = re.compile(
    r"姓名|电话|邮箱|微信|校名|城市|公司名|起止|年月|年份|待补|待填|待替换|占位"
)


def extract_text(path: pathlib.Path):
    """返回 (text, mode)。PDF 优先,HTML 近似。"""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # PyMuPDF
        except ImportError:
            return None, "no-pdf-reader"
        doc = fitz.open(path)
        try:
            return "\n".join(page.get_text() for page in doc), "pdf"
        finally:
            doc.close()
    if suffix in (".html", ".htm"):
        t = path.read_text(encoding="utf-8", errors="replace")
        t = re.sub(r"<!--[\s\S]*?-->", " ", t)
        t = re.sub(r"<(script|style)\b[\s\S]*?</\1>", " ", t, flags=re.I)
        # 去掉打印时被隐藏的块:类名含 toolbar/preview/todo/draft/scaffold
        t = re.sub(
            r"<[^>]*class=\"[^\"]*(?:toolbar|design-preview|scaffold)[^\"]*\"[^>]*>[\s\S]*?</\w+>",
            " ", t, flags=re.I)
        t = re.sub(r"<[^>]+>", "\n", t)
        return re.sub(r"\n{2,}", "\n", t), "html-approx"
    return None, "unsupported"


def check_text(text: str):
    hits = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # 纯字段留白占位(如【姓名】【待补：电话】)不算泄露
        if ALLOWED_PLACEHOLDER.match(line) and ALLOWED_FIELD_WORDS.search(line):
            continue
        for group, pats in RULES.items():
            for p in pats:
                m = re.search(p, line)
                if m:
                    hits.append({
                        "group": group,
                        "pattern": p,
                        "matched": m.group(0),
                        "line": line[:160],
                    })
                    break
            else:
                continue
            break
    return hits


def main():
    ap = argparse.ArgumentParser(description="打印正文禁词检查")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("files", nargs="+", help="PDF 或 HTML 文件")
    args = ap.parse_args()

    report = []
    problems = 0
    unreadable = 0
    for f in args.files:
        p = pathlib.Path(f)
        if not p.exists():
            report.append({"file": f, "error": "not found"})
            unreadable += 1
            continue
        text, mode = extract_text(p)
        if text is None:
            report.append({"file": f, "error": mode})
            unreadable += 1
            continue
        hits = check_text(text)
        problems += len(hits)
        report.append({"file": f, "mode": mode, "chars": len(text),
                       "hit_count": len(hits), "hits": hits})

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for r in report:
            if r.get("error"):
                print(f"✘ {r['file']} — 无法抽取({r['error']})")
                continue
            tag = "⚠ 近似判定,请以 PDF 复核" if r["mode"] == "html-approx" else ""
            print(f"{'✔' if r['hit_count'] == 0 else '✘'} {r['file']}"
                  f"  [{r['mode']}] 打印正文 {r['chars']} 字,命中 {r['hit_count']} 处 {tag}")
            for h in r["hits"]:
                print(f"    · [{h['group']}] 「{h['matched']}」 ← {h['line']}")
        print()
        print(f"合计命中 {problems} 处,无法读取 {unreadable} 个文件")

    if unreadable:
        sys.exit(2)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
