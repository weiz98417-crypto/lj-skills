#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lj-ui-copy-skill 轻量候选扫描与规则契约自检。

设计原则：
  1. 只用 Python 标准库，零外部依赖。
  2. `rules` / `--selfcheck` 是硬闸：契约不合格或夹具漏抓一律非零退出。
  3. `scan` 是提示模式（advisory）：只列出待过删字测试的候选位置并报告覆盖数
     `files=N hits=M`，默认退出码 0；防止把 regex 写成死板报错逼模型逃逸。
     传入 `--strict` 时有命中才返回 1（供受控夹具或团队显式启用）。
"""

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
DEFAULT_RULES = os.path.join(SKILL_DIR, "references", "ui-copy-rules.json")

SCHEMA_VERSION = "ui-copy-rules-1"
ALLOWED_TOP_KEYS = {"schema", "extensions", "ignore_dirs", "rules"}
ALLOWED_RULE_KEYS = {"id", "kind", "severity", "pattern", "why"}
ALLOWED_KINDS = {"regex", "literal"}
ALLOWED_SEVERITIES = {"candidate", "info"}


def load_rules(path):
    if not os.path.isfile(path):
        raise ValueError("规则文件不存在: %s" % path)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("规则文件根节点必须是 JSON 对象")
    extra_top = sorted(set(data.keys()) - ALLOWED_TOP_KEYS)
    missing_top = sorted(ALLOWED_TOP_KEYS - set(data.keys()))
    if extra_top:
        raise ValueError("顶层含未知键: %s" % ", ".join(extra_top))
    if missing_top:
        raise ValueError("顶层缺必填键: %s" % ", ".join(missing_top))
    if data["schema"] != SCHEMA_VERSION:
        raise ValueError("schema 不匹配: 期望 %s，实际 %r" % (SCHEMA_VERSION, data["schema"]))
    if not isinstance(data["extensions"], list) or not data["extensions"]:
        raise ValueError("extensions 必须为非空数组")
    if not isinstance(data["ignore_dirs"], list):
        raise ValueError("ignore_dirs 必须为数组")
    rules = data["rules"]
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules 必须为非空数组")

    compiled = []
    seen_ids = set()
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError("rules[%d] 必须是对象" % idx)
        extra = sorted(set(rule.keys()) - ALLOWED_RULE_KEYS)
        missing = sorted(ALLOWED_RULE_KEYS - set(rule.keys()))
        if extra:
            raise ValueError("rules[%d] 含未知键: %s" % (idx, ", ".join(extra)))
        if missing:
            raise ValueError("rules[%d] 缺必填键: %s" % (idx, ", ".join(missing)))
        rid = rule["id"]
        if not isinstance(rid, str) or not rid.strip():
            raise ValueError("rules[%d].id 必须是非空字符串" % idx)
        if rid in seen_ids:
            raise ValueError("rules[%d].id 重复: %s" % (idx, rid))
        seen_ids.add(rid)
        if rule["kind"] not in ALLOWED_KINDS:
            raise ValueError("rules[%d].kind 非法: %r" % (idx, rule["kind"]))
        if rule["severity"] not in ALLOWED_SEVERITIES:
            raise ValueError("rules[%d].severity 非法: %r" % (idx, rule["severity"]))
        if not isinstance(rule["why"], str) or not rule["why"].strip():
            raise ValueError("rules[%d].why 必须是非空字符串" % idx)
        pat = rule["pattern"]
        if not isinstance(pat, str) or not pat:
            raise ValueError("rules[%d].pattern 必须是非空字符串" % idx)
        if rule["kind"] == "regex":
            try:
                rx = re.compile(pat, re.IGNORECASE)
            except re.error as exc:
                raise ValueError("rules[%d].pattern 正则编译失败: %s" % (idx, exc))
        else:
            rx = None
        compiled.append((rule, rx))
    return data, compiled


def scan_lines(relpath, lines, compiled):
    hits = []
    for lineno, line in lines:
        for rule, rx in compiled:
            if rule["kind"] == "regex":
                m = rx.search(line)
                if m:
                    hits.append((relpath, lineno, rule["id"], m.group(0), line.strip()[:120]))
            else:
                if rule["pattern"] in line:
                    hits.append((relpath, lineno, rule["id"], rule["pattern"], line.strip()[:120]))
    return hits


def gather_files(target, exts, ignore_dirs):
    ext_set = {e.lower() for e in exts}
    ignore_set = set(ignore_dirs)
    if os.path.isfile(target):
        return [target]
    if not os.path.isdir(target):
        raise ValueError("目标路径不存在: %s" % target)
    out = []
    for dp, dns, fns in os.walk(target):
        dns[:] = sorted(d for d in dns if d not in ignore_set)
        for fn in sorted(fns):
            if os.path.splitext(fn)[1].lower() in ext_set:
                out.append(os.path.join(dp, fn))
    return out


def collect_diff_added(repo_dir, exts):
    ext_set = {e.lower() for e in exts}
    r = subprocess.run(
        ["git", "-C", repo_dir, "diff", "-U0", "--no-color"],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if r.returncode != 0:
        raise ValueError("git diff 执行失败: %s" % r.stderr.strip())
    by_file = {}
    cur_file = None
    cur_line = 0
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    for raw in r.stdout.splitlines():
        if raw.startswith("+++ b/"):
            cand = raw[6:].strip()
            cur_file = cand if os.path.splitext(cand)[1].lower() in ext_set else None
            continue
        if raw.startswith("+++ "):
            cur_file = None
            continue
        m = hunk_re.match(raw)
        if m:
            cur_line = int(m.group(1))
            continue
        if cur_file and raw.startswith("+") and not raw.startswith("+++"):
            by_file.setdefault(cur_file, []).append((cur_line, raw[1:]))
            cur_line += 1
    return by_file


def cmd_rules(args):
    try:
        data, compiled = load_rules(args.rules)
    except ValueError as exc:
        print("RULES-FAIL %s" % exc)
        return 1
    print("UI-COPY-RULES schema=%s rules=%d extensions=%d problems=0" % (
        data["schema"], len(compiled), len(data["extensions"])))
    return 0


def cmd_scan(args):
    try:
        data, compiled = load_rules(args.rules)
    except ValueError as exc:
        print("SCAN-ERROR %s" % exc)
        return 2

    hits = []
    file_count = 0
    try:
        if args.diff:
            diff_map = collect_diff_added(args.target, data["extensions"])
            file_count = len(diff_map)
            for relp in sorted(diff_map):
                hits.extend(scan_lines(relp, diff_map[relp], compiled))
        else:
            files = gather_files(args.target, data["extensions"], data["ignore_dirs"])
            file_count = len(files)
            base = args.target if os.path.isdir(args.target) else os.path.dirname(os.path.abspath(args.target))
            for fp in files:
                relp = os.path.relpath(fp, base).replace("\\", "/")
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    lines = list(enumerate(fh.read().splitlines(), 1))
                hits.extend(scan_lines(relp, lines, compiled))
    except ValueError as exc:
        print("SCAN-ERROR %s" % exc)
        return 2

    for relp, lineno, rid, matched, snippet in hits:
        print("  %s:%d [%s] %s | %s" % (relp, lineno, rid, matched, snippet))
    print("UI-COPY-SCAN files=%d rules=%d hits=%d mode=%s" % (
        file_count, len(compiled), len(hits), "diff" if args.diff else "path"))
    if args.strict and hits:
        return 1
    return 0


def cmd_selfcheck(args):
    import tempfile

    counted = [0]
    fails = []

    def case(label, fn):
        counted[0] += 1
        try:
            ok = bool(fn())
        except Exception:
            ok = False
        if not ok:
            fails.append(label)

    case("__canary__", lambda: False)
    if "__canary__" not in fails:
        print("INSTRUMENT-VACUOUS: case() failed to catch canary")
        print("[ui-copy-selfcheck] checks=%d misses=1" % counted[0])
        return 1
    fails = []

    # 1. Default rule file valid
    _, compiled = load_rules(DEFAULT_RULES)
    case("default rules load", lambda: len(compiled) >= 4)

    # 2. Malformed rule files rejected
    with tempfile.TemporaryDirectory() as td:
        def write_json(name, obj):
            p = os.path.join(td, name)
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(obj, fh, ensure_ascii=False)
            return p

        def rejected(p):
            try:
                load_rules(p)
                return False
            except ValueError:
                return True

        bad_schema = write_json("bad_schema.json", {
            "schema": "wrong-0", "extensions": [".tsx"], "ignore_dirs": [],
            "rules": [{"id": "a", "kind": "literal", "severity": "candidate", "pattern": "x", "why": "w"}],
        })
        bad_key = write_json("bad_key.json", {
            "schema": SCHEMA_VERSION, "extensions": [".tsx"], "ignore_dirs": [], "oops": 1,
            "rules": [{"id": "a", "kind": "literal", "severity": "candidate", "pattern": "x", "why": "w"}],
        })
        empty_why = write_json("empty_why.json", {
            "schema": SCHEMA_VERSION, "extensions": [".tsx"], "ignore_dirs": [],
            "rules": [{"id": "a", "kind": "literal", "severity": "candidate", "pattern": "x", "why": "  "}],
        })
        bad_regex = write_json("bad_regex.json", {
            "schema": SCHEMA_VERSION, "extensions": [".tsx"], "ignore_dirs": [],
            "rules": [{"id": "a", "kind": "regex", "severity": "candidate", "pattern": "[unclosed", "why": "w"}],
        })
        case("reject wrong schema", lambda: rejected(bad_schema))
        case("reject unknown top key", lambda: rejected(bad_key))
        case("reject empty why", lambda: rejected(empty_why))
        case("reject invalid regex", lambda: rejected(bad_regex))

    # 3. Scan catches expected candidates and skips clean semantic ARIA
    dirty = [
        (1, '<p className="text-xs text-muted-foreground">点击后将导出当前筛选的数据</p>'),
        (2, '{/* Render export button */}'),
        (3, 'interface CardProps { title: string; helperText?: string; }'),
    ]
    clean = [
        (1, '<button type="button" aria-label="导出当前筛选结果">导出</button>'),
        (2, '<p className="sr-only">仅统计已核销订单</p>'),
        (3, '/** 账单概览卡片，仅展示已出账账期。 */'),
    ]
    dirty_ids = {h[2] for h in scan_lines("dirty.tsx", dirty, compiled)}
    clean_hits = scan_lines("clean.tsx", clean, compiled)
    case("catch muted-or-small-text", lambda: "muted-or-small-text" in dirty_ids)
    case("catch redundant-action-helper", lambda: "redundant-action-helper" in dirty_ids)
    case("catch jsx-inline-noise-comment", lambda: "jsx-inline-noise-comment" in dirty_ids)
    case("catch loose-helper-prop", lambda: "loose-helper-prop" in dirty_ids)
    case("clean semantic aria yields 0 hits", lambda: len(clean_hits) == 0)

    print("[ui-copy-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL %s" % f)
    return 1 if fails else 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="lj-ui-copy-skill scanner & rules validator")
    ap.add_argument("--selfcheck", action="store_true", help="运行规则契约与夹具自检")
    sub = ap.add_subparsers(dest="cmd")

    p_rules = sub.add_parser("rules", help="校验 ui-copy-rules.json 契约")
    p_rules.add_argument("--rules", default=DEFAULT_RULES)

    p_scan = sub.add_parser("scan", help="扫描候选微文案与行内噪声注释")
    p_scan.add_argument("target", help="目标文件、目录，或配合 --diff 传入 git 仓库目录")
    p_scan.add_argument("--diff", action="store_true", help="只扫描 git diff 新增行")
    p_scan.add_argument("--rules", default=DEFAULT_RULES)
    p_scan.add_argument("--strict", action="store_true", help="有命中时返回非零退出码")

    args = ap.parse_args()
    if args.selfcheck:
        sys.exit(cmd_selfcheck(args))
    if args.cmd == "rules":
        sys.exit(cmd_rules(args))
    if args.cmd == "scan":
        sys.exit(cmd_scan(args))
    ap.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
