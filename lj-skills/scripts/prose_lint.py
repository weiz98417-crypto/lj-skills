#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""prose_lint.py — 措辞规则进数据：规则写在 references/prose-rules.json，判法只有字面与正则两种。

为什么要它：四条措辞规则一直写在人的记忆里，每轮靠我自觉，飘过至少三次（同一处「学员」口径纠过三轮）。
规则放进数据之后，改一条措辞口径不用动代码，而且「规则文件里没有的一律不判」——它不会长成一个
说不清的批评者，只点名清单里写过的形状。

第一版只开三条能精确表达的规则（自夸式括号 / 人称错位 / 自造行话）。术语首现要解释那条没做：
「什么算术语」「什么算解释」都要人判，写成闸只会逼人往句子里塞废话。

用法：
  python lj-skills/scripts/prose_lint.py --report <out.txt>            # 全套七份 SKILL.md + references
  python lj-skills/scripts/prose_lint.py --path lj-career-skill/SKILL.md --report -
  python lj-skills/scripts/prose_lint.py --selfcheck                    # 离线夹具自检

退出码：0 无命中 / 1 有命中 / 2 规则文件或用法有问题（含正则编不过）。
stdout 只打 ASCII（这台机器控制台是 cp936），命中详情写 --report。

只读：本脚本不改任何被检文件。它报的是「这行有清单里的形状」，是不是该改由人判——
所以每条规则都必须带 why，报告里把 why 一起打出来，不然修的人只会照着规则再猜一遍。
"""
import argparse
import io
import json
import os
import re
import sys

SCHEMA_OK = {u"prose-rules-1"}
TOP_KEYS = set([u"schema", u"scope", u"rules"])
SCOPE_KEYS = set([u"include", u"exclude"])
RULE_KEYS = set([u"id", u"kind", u"why", u"terms", u"patterns", u"exclude",
                 u"where", u"enabled"])
KINDS = set([u"literal", u"regex"])
WHERE = set([u"any", u"heading"])
DEFAULT_RULES = os.path.join(u"lj-skills", u"references", u"prose-rules.json")
HEADING_RE = re.compile(u"^\\s{0,3}(#{1,6}|\\*\\*)")


def setup_streams():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def validate(doc):
    """规则文件的契约：键白名单、schema 版本、每条规则形状、正则必须编得过。返回错误列表。"""
    errs = []
    if not isinstance(doc, dict):
        return [u"规则文件顶层必须是对象"]
    unknown = sorted(k for k in doc if k not in TOP_KEYS)
    if unknown:
        errs.append(u"顶层未知键 %s" % ascii(unknown))
    for k in (u"schema", u"scope", u"rules"):
        if k not in doc:
            errs.append(u"缺顶层键 %s" % k)
    if errs:
        return errs
    if doc[u"schema"] not in SCHEMA_OK:
        errs.append(u"schema 不认：%s（本脚本认 %s）"
                    % (ascii(doc[u"schema"]), sorted(SCHEMA_OK)))
    scope = doc[u"scope"]
    if not isinstance(scope, dict):
        errs.append(u"scope 必须是对象")
        scope = {}
    else:
        sk = sorted(k for k in scope if k not in SCOPE_KEYS)
        if sk:
            errs.append(u"scope 未知键 %s" % ascii(sk))
        for k in (u"include", u"exclude"):
            if not isinstance(scope.get(k, []), list):
                errs.append(u"scope.%s 必须是数组" % k)
    rules = doc[u"rules"]
    if not isinstance(rules, list) or not rules:
        errs.append(u"rules 必须是非空数组")
        return errs
    seen = set()
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            errs.append(u"rules[%d] 不是对象" % i)
            continue
        rk = sorted(k for k in r if k not in RULE_KEYS)
        if rk:
            errs.append(u"rules[%d] 未知键 %s" % (i, ascii(rk)))
        rid = r.get(u"id")
        if not rid:
            errs.append(u"rules[%d] 缺 id" % i)
        elif rid in seen:
            errs.append(u"id 重复：%s" % ascii(rid))
        else:
            seen.add(rid)
        if r.get(u"kind") not in KINDS:
            errs.append(u"规则 %s 的 kind 不认：%s（可选项 %s）"
                        % (ascii(rid), ascii(r.get(u"kind")), sorted(KINDS)))
        if not r.get(u"why"):
            errs.append(u"规则 %s 缺 why：说不清为什么的规则不许进文件" % ascii(rid))
        if r.get(u"where", u"any") not in WHERE:
            errs.append(u"规则 %s 的 where 不认：%s" % (ascii(rid), ascii(r.get(u"where"))))
        # kind 决定读哪一份清单：混着写会出现「literal 规则带着正则却从不编译」这种暗坑
        want = {u"literal": u"terms", u"regex": u"patterns"}.get(r.get(u"kind"))
        if want:
            others = [k for k in (u"terms", u"patterns") if k != want and r.get(k)]
            if others:
                errs.append(u"规则 %s 的 kind=%s 不该带 %s" % (ascii(rid), r[u"kind"], others))
            if not r.get(want):
                errs.append(u"规则 %s 的 kind=%s 要求 %s，但清单是空的，等于空转"
                            % (ascii(rid), r[u"kind"], want))
        for p in (r.get(u"patterns") or []):
            try:
                re.compile(p)
            except re.error:
                errs.append(u"规则 %s 的正则编不过：%s" % (ascii(rid), ascii(p[:80])))
    return errs


def glob_re(glob):
    """只支持 * 与 ** 两种通配（路径级），别的能力一律不承诺——规则文件写得再花也判不出新东西。"""
    out, i, n = [], 0, len(glob)
    while i < n:
        c = glob[i]
        if c == u"*":
            if glob[i:i + 2] == u"**":
                out.append(u".*")
                i += 2
                if glob[i:i + 1] == u"/":
                    i += 1
                continue
            out.append(u"[^/]*")
        elif c in u".+^$(){}[]|\\":
            out.append(u"\\" + c)
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile(u"^" + u"".join(out) + u"$")


def load_rules(path):
    if not os.path.isfile(path):
        raise ValueError(u"规则文件不存在：%s" % path)
    doc = json.loads(io.open(path, encoding=u"utf-8").read())
    errs = validate(doc)
    if errs:
        raise ValueError(u"；".join(errs))
    return doc


def gather(doc, suite, extra_paths):
    """返回要检的文件（相对套件根的展示路径 + 绝对路径）。"""
    inc = [glob_re(g) for g in doc[u"scope"].get(u"include") or []]
    exc = [glob_re(g) for g in doc[u"scope"].get(u"exclude") or []]
    files = []
    if extra_paths:
        for p in extra_paths:
            ap = os.path.abspath(p)
            rel = os.path.relpath(ap, suite).replace(os.sep, u"/")
            if rel.startswith(u".."):
                rel = os.path.basename(ap)
            files.append((rel, ap))
        return files
    for root, dirs, names in os.walk(suite):
        dirs[:] = [d for d in dirs
                   if not d.startswith((u".", u"_"))
                   and d not in (u"dist", u"harness", u"__pycache__", u"node_modules")
                   and u"workspace" not in d and u"snapshot" not in d]
        for nm in names:
            if not nm.endswith((u".md",)):
                continue
            ap = os.path.join(root, nm)
            rel = os.path.relpath(ap, suite).replace(os.sep, u"/")
            if any(rx.match(rel) for rx in exc):
                continue
            if inc and not any(rx.match(rel) for rx in inc):
                continue
            files.append((rel, ap))
    return sorted(files)


def match_line(text, rule):
    """返回该行命中的 (串, 列)。只按清单判，不做任何「意思」层面的推断。"""
    hits = []
    for t in rule.get(u"terms") or []:
        col = text.find(t)
        if col >= 0:
            hits.append((t, col + 1))
    for p in rule.get(u"patterns") or []:
        m = re.search(p, text)
        if m:
            hits.append((m.group(0), m.start() + 1))
    return hits


def lint(doc, files):
    findings, skipped = [], 0
    active = [r for r in doc[u"rules"] if r.get(u"enabled", True)]
    rx_cache = {}
    for rel, ap in files:
        excl = []
        for r in active:
            for g in r.get(u"exclude") or []:
                if g not in rx_cache:
                    rx_cache[g] = glob_re(g)
                if rx_cache[g].match(rel):
                    excl.append(r[u"id"])
        try:
            lines = io.open(ap, encoding=u"utf-8").read().split(u"\n")
        except Exception:
            findings.append((rel, 0, u"READ-ERROR", u"读不到或不是 UTF-8", u"prose_lint"))
            continue
        for r in active:
            if r[u"id"] in excl:
                skipped += 1
                continue
            where = r.get(u"where", u"any")
            for ln, text in enumerate(lines, 1):
                if where == u"heading" and not HEADING_RE.match(text):
                    continue
                for needle, col in match_line(text, r):
                    findings.append((rel, ln, needle, text.strip()[:160], r[u"id"]))
    return findings, skipped, len(active)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite-root", default=None)
    ap.add_argument("--rules", default=None)
    ap.add_argument("--path", action="append", default=None, help="只检给定的文件（可重复）")
    ap.add_argument("--report", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    if args.selfcheck:
        return _selfcheck()
    suite = os.path.abspath(args.suite_root or os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    rpath = os.path.abspath(args.rules or os.path.join(suite, DEFAULT_RULES))
    try:
        doc = load_rules(rpath)
    except Exception as exc:
        sys.stdout.write("BAD-RULES %s\n" % ascii(str(exc)[:400]))
        return 2
    files = gather(doc, suite, args.path)
    if not files:
        sys.stdout.write("NO-FILES scope 里一个文件都没选中，规则没看任何东西\n")
        return 2
    findings, skipped, nrules = lint(doc, files)
    lines = [u"措辞规则检查（lj-skills/scripts/prose_lint.py）",
             u"规则文件：%s（schema=%s，启用 %d 条）"
             % (os.path.relpath(rpath, suite).replace(os.sep, u"/"), doc[u"schema"], nrules),
             u"检查范围：%d 个 markdown 文件，命中 %d 处，因规则 exclude 跳过 %d 次"
             % (len(files), len(findings), skipped),
             u"未写进规则文件的形状一律不判——这里报的每一处都能指回清单里的某一行。",
             u"",
             u"规则说明："]
    for r in doc[u"rules"]:
        if r.get(u"enabled", True):
            lines.append(u"  · %s：%s" % (r[u"id"], r[u"why"]))
    lines.append(u"")
    lines.append(u"[1] 命中清单的句段")
    if not findings:
        lines.append(u"  ✔ 零命中")
    by_rule = {}
    for rel, ln, needle, text, rid in findings:
        by_rule.setdefault(rid, []).append((rel, ln, needle, text))
    for rid in sorted(by_rule):
        lines.append(u"")
        lines.append(u"  ## %s（%d 处）" % (rid, len(by_rule[rid])))
        for rel, ln, needle, text in by_rule[rid][:60]:
            lines.append(u"    %s:%d ｜ 命中「%s」" % (rel, ln, needle))
            lines.append(u"      %s" % text)
        if len(by_rule[rid]) > 60:
            lines.append(u"    …另有 %d 处未列（按 --path 缩范围逐份看）"
                         % (len(by_rule[rid]) - 60))
    report = u"\n".join(lines) + u"\n"
    if args.report and args.report != u"-":
        io.open(args.report, "w", encoding="utf-8", newline="\n").write(report)
    elif args.report == u"-":
        sys.stdout.write(report)
    sys.stdout.write("PROSE files=%d rules=%d hits=%d problems=%d report=%s\n"
                     % (len(files), nrules, len(findings), len(findings),
                        ascii(os.path.basename(args.report) if args.report and
                              args.report != u"-" else u"stdout")))
    return 1 if findings else 0


def _selfcheck():
    """夹具全在临时目录里，规则文件另写一份小的——不许拿真规则文件当夹具（它会随人改规则而漂）。"""
    import shutil
    import tempfile
    counts = [0, 0]
    misses = []

    def case(name, fn):
        counts[0] += 1
        try:
            ok = bool(fn())
        except Exception as exc:
            ok = False
            name = name + u" | raised " + type(exc).__name__
        if not ok:
            misses.append(name)

    case(u"canary-must-miss", lambda: 1 == 2)
    case(u"明知为假的夹具确实被记过 miss", lambda: u"canary-must-miss" in misses)

    rules_doc = {
        u"schema": u"prose-rules-1",
        u"scope": {u"include": [u"*/SKILL.md", u"*/references/*.md"],
                   u"exclude": [u"skipme/*"]},
        u"rules": [
            {u"id": u"self-praise-paren", u"kind": u"literal", u"why": u"评价不该由标题提前宣布",
             u"terms": [u"（一句话）", u"（最省事）"], u"exclude": [u"career/SKILL.md"]},
            {u"id": u"third-person", u"kind": u"regex", u"why": u"正文不该对着第三方描述执行者",
             u"patterns": [u"发给学员之前", u"学员会\\S{0,4}"]},
            {u"id": u"coined-jargon", u"kind": u"literal", u"why": u"行业已有称呼",
             u"terms": [u"催收数据", u"赋能抓手"]},
            {u"id": u"off-switch", u"kind": u"literal", u"why": u"验证 enabled 开关",
             u"terms": [u"不该出现"], u"enabled": False},
        ],
    }
    tmp = tempfile.mkdtemp(prefix=u"proselint-selfcheck-")
    try:
        rpath = os.path.join(tmp, "rules.json")
        io.open(rpath, "w", encoding="utf-8", newline="\n").write(
            json.dumps(rules_doc, ensure_ascii=False))
        doc = load_rules(rpath)
        case(u"规则文件过契约", lambda: doc[u"schema"] == u"prose-rules-1")

        def write(rel, text):
            p = os.path.join(tmp, rel.replace(u"/", os.sep))
            d = os.path.dirname(p)
            if not os.path.isdir(d):
                os.makedirs(d)
            io.open(p, "w", encoding="utf-8", newline="\n").write(text)
            return (rel, p)

        bad = write(u"career/SKILL.md", u"# 标题\n这是（一句话）概括\n发给学员之前先确认\n")
        bad2 = write(u"proposal/SKILL.md", u"我们用催收数据来描述这批台账\n不该出现的词在这\n")
        clean = write(u"industry/SKILL.md", u"# 正常句子\n学员自己会读这一行，没人替他决定\n")
        skip = write(u"skipme/SKILL.md", u"（一句话）在这里不算命中\n")
        files = gather(doc, tmp, [])
        found, skipped, nrules = lint(doc, files)
        ids = sorted(set(f[4] for f in found))
        case(u"字面规则命中并带行号", lambda: (u"proposal/SKILL.md", 1) in
             [(f[0], f[1]) for f in found])
        case(u"正则规则命中人称错位", lambda: any(f[4] == u"third-person" for f in found))
        case(u"规则级 exclude 生效（career 那条只豁免自夸括号）",
             lambda: not any(f[0] == u"career/SKILL.md" and f[4] == u"self-praise-paren"
                             for f in found))
        case(u"enabled:false 的规则一条都不判",
             lambda: not any(f[4] == u"off-switch" for f in found))
        case(u"scope exclude 的文件不进检查", lambda: u"skipme/SKILL.md" not in
             [f[0] for f in files])
        case(u"干净样本零误报", lambda: not any(f[0] == u"industry/SKILL.md" for f in found))

        # 坏规则文件必须报错，不许静默少判
        def bad_rules(payload, want):
            p = os.path.join(tmp, "bad.json")
            io.open(p, "w", encoding="utf-8", newline="\n").write(
                json.dumps(payload, ensure_ascii=False))
            try:
                load_rules(p)
                return False
            except ValueError as exc:
                return want in str(exc)
        case(u"未知顶层键被拒", lambda: bad_rules(
            {u"schema": u"prose-rules-1", u"scope": {}, u"rules": [
                {u"id": u"a", u"kind": u"literal", u"why": u"w", u"terms": [u"x"]}],
             u"extra": 1}, u"顶层未知键"))
        case(u"schema 版本不认被拒", lambda: bad_rules(
            {u"schema": u"prose-rules-9", u"scope": {}, u"rules": [
                {u"id": u"a", u"kind": u"literal", u"why": u"w", u"terms": [u"x"]}]},
            u"schema 不认"))
        case(u"正则编不过被拒", lambda: bad_rules(
            {u"schema": u"prose-rules-1", u"scope": {}, u"rules": [
                {u"id": u"a", u"kind": u"regex", u"why": u"w", u"patterns": [u"学员("]}]},
            u"正则编不过"))
        case(u"空清单的规则被拒（防空转）", lambda: bad_rules(
            {u"schema": u"prose-rules-1", u"scope": {}, u"rules": [
                {u"id": u"a", u"kind": u"literal", u"why": u"w"}]}, u"等于空转"))
        case(u"缺 why 的规则被拒", lambda: bad_rules(
            {u"schema": u"prose-rules-1", u"scope": {}, u"rules": [
                {u"id": u"a", u"kind": u"literal", u"terms": [u"x"]}]}, u"缺 why"))
        # 标题限定：正文里的同一串不该被 where=heading 抓到
        hdoc = {u"schema": u"prose-rules-1", u"scope": {u"include": [], u"exclude": []},
                u"rules": [{u"id": u"hd", u"kind": u"literal", u"why": u"w",
                            u"terms": [u"（一句话）"], u"where": u"heading"}]}
        hfile = write(u"head/SKILL.md", u"正文里写（一句话）不算标题\n## 小节（一句话）\n")
        hf, _s, _n = lint(hdoc, [hfile])
        case(u"where=heading 只抓标题行", lambda: [f[1] for f in hf] == [2])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    real = [m for m in misses if m != u"canary-must-miss"]
    for m in real:
        sys.stdout.write("MISS %s\n" % ascii(m))
    sys.stdout.write("[prose-selfcheck] checks=%d misses=%d\n" % (counts[0], len(real)))
    return 1 if real else 0


if __name__ == "__main__":
    setup_streams()
    sys.exit(main())
