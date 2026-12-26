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


def blank_style_blocks(text):
    """把 <style>...</style> 内部置空并保留换行，避免 CSS 声明误命中，同时不漂移行号。"""
    def _repl(m):
        return re.sub(r"[^\n]", "", m.group(0))
    return re.sub(r"<style\b[^>]*>.*?</style>", _repl, text, flags=re.IGNORECASE | re.DOTALL)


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
                    raw = fh.read()
                if os.path.splitext(fp)[1].lower() in {".html", ".htm", ".vue", ".svelte"}:
                    raw = blank_style_blocks(raw)
                lines = list(enumerate(raw.splitlines(), 1))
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


def cmd_dom(args):
    """运行态 DOM 与无障碍树探测（可选依赖 playwright；未安装时明说并退出 2）。"""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("DOM-UNAVAILABLE: 未安装 playwright（pip install playwright）；纯静态 HTML 可继续用 scan 模式。")
        return 2

    target = args.target
    if re.match(r"^https?://", target, re.I) or target.lower().startswith("file://"):
        url = target
    elif os.path.isfile(target):
        url = "file:///" + os.path.abspath(target).replace("\\", "/")
    else:
        print("DOM-ERROR: 目标文件或 URL 不存在: %s" % target)
        return 2

    with sync_playwright() as p:
        browser = None
        last_err = None
        for ch in ("msedge", "chrome", None):
            try:
                kw = {"channel": ch} if ch else {}
                browser = p.chromium.launch(**kw)
                break
            except Exception as exc:
                last_err = exc
        if browser is None:
            print("DOM-UNAVAILABLE: 找不到可用的 Edge/Chrome/Chromium (%s)" % last_err)
            return 2
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        page.goto(url, wait_until="networkidle")
        report = page.evaluate("""() => {
          const smallByFs = {};
          let smallCount = 0;
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
          let el;
          while ((el = walker.nextNode())) {
            if (['SCRIPT','STYLE','NOSCRIPT','SVG','PATH'].includes(el.tagName)) continue;
            const txt = Array.from(el.childNodes)
              .filter(n => n.nodeType === 3)
              .map(n => n.nodeValue.trim())
              .filter(Boolean)
              .join(' ');
            if (!txt) continue;
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0) continue;
            const fs = Math.round(parseFloat(cs.fontSize) * 10) / 10;
            if (fs <= 13.5) {
              smallCount += 1;
              smallByFs[fs] = (smallByFs[fs] || 0) + 1;
            }
          }
          const unlabeledInputs = [];
          for (const inp of document.querySelectorAll('input, textarea, select')) {
            if (inp.type === 'hidden') continue;
            const id = inp.id;
            const hasLabel = id && !!document.querySelector('label[for="' + CSS.escape(id) + '"]');
            const wrapped = !!inp.closest('label');
            const aria = inp.getAttribute('aria-label') || inp.getAttribute('aria-labelledby');
            if (!hasLabel && !wrapped && !aria) {
              unlabeledInputs.push({
                tag: inp.tagName.toLowerCase(),
                id: id || '',
                type: inp.type || '',
                placeholder: (inp.getAttribute('placeholder') || '').slice(0, 60)
              });
            }
          }
          const stats = {
            ariaLabels: document.querySelectorAll('[aria-label]').length,
            ariaDescribedBy: document.querySelectorAll('[aria-describedby]').length,
            ariaExpanded: document.querySelectorAll('[aria-expanded]').length,
            srOnly: document.querySelectorAll('.sr-only').length,
          };
          return { smallCount, smallByFs, unlabeledInputs, stats };
        }""")
        aria_snap = page.locator("body").aria_snapshot()
        browser.close()

    print("  small_by_fs=%s" % dict(sorted(report["smallByFs"].items())))
    print("  a11y_attrs=%s" % report["stats"])
    for item in report["unlabeledInputs"]:
        print("  UNLABELED-INPUT <%s id=%r type=%r placeholder=%r>" % (
            item["tag"], item["id"], item["type"], item["placeholder"]))
    print("UI-COPY-DOM small=%d unlabeled_inputs=%d aria_chars=%d" % (
        report["smallCount"], len(report["unlabeledInputs"]), len(aria_snap)))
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

    # 4. HTML <style> blocks ignored while line numbers stay exact and inline style still hits
    sample_html = (
        "<!doctype html>\n"
        "<style>\n"
        ".muted { font-size: 12px; }\n"
        "</style>\n"
        "<body>\n"
        "<p style=\"font-size: 12px\">redundant</p>\n"
        "</body>\n"
    )
    stripped_lines = list(enumerate(blank_style_blocks(sample_html).splitlines(), 1))
    html_hits = scan_lines("sample.html", stripped_lines, compiled)
    case("strip <style> ignores CSS block", lambda: all(h[1] != 3 for h in html_hits))
    case("strip <style> preserves body line number", lambda: any(h[1] == 6 and h[2] == "muted-or-small-text" for h in html_hits))
    esc_hits = {h[1] for h in scan_escape_lines([
        ("a:1", '<input placeholder="请在此处输入您的详细说明信息用于后续筛选与导出操作" />'),
        ("a:2", '<p style="font-size: 14px">hint</p>'),
        ("a:3", '{/* Render submit button */}'),
        ("b:1", '<button>'),
        ("b:2", '  确定并立即保存当前所有筛选配置到本地草稿箱'),
        ("b:3", '</button>'),
    ])}
    case("anti-escape catches placeholder/bump/comment/multiline-button",
         lambda: {"long-placeholder", "font-size-bump", "jsx-noise-escape", "long-button-copy"}.issubset(esc_hits))

    print("[ui-copy-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL %s" % f)
    return 1 if fails else 0


ESCAPE_PATTERNS = (
    ("font-size-bump", re.compile(r"font-size\s*:\s*(?:13\.[1-9]\d*|14(?:\.0+)?)px|text-\[(?:13\.[1-9]\d*|14)px\]", re.I),
     "疑似将小字微调到 13.x–14px 绕过 <=13px 检查"),
    ("long-placeholder", re.compile(r'placeholder\s*=\s*["\'][^"\']{24,}["\']', re.I),
     "疑似将删除的冗余说明转塞进超长 placeholder"),
    ("jsx-noise-escape", re.compile(r"\{\s*/\*\s*(?:Render|Show|Display|渲染|展示)\b", re.I),
     "疑似将可见小字改成无信息量的 JSX 行内流水账注释"),
    ("long-button-copy", re.compile(r"<button\b[^>]*>[^<]{18,}</button>", re.I | re.S),
     "疑似将说明句并入超长按钮文案"),
)


def scan_escape_lines(lines):
    """支持单行规则与同一 hunk 内的跨行 <button>...</button> 重组检测。"""
    hits = []
    seen = set()
    for ln, text in lines:
        for rule_id, rx, why in ESCAPE_PATTERNS:
            if rule_id == "long-button-copy":
                continue
            if rx.search(text):
                key = (ln, rule_id)
                if key not in seen:
                    seen.add(key)
                    hits.append((ln, rule_id, why, text.strip()[:100]))
    # 跨行/单行 button 文案合并检测（按文件分组）
    by_file = {}
    for loc, text in lines:
        file_key = loc.rsplit(":", 1)[0] if ":" in str(loc) else ""
        by_file.setdefault(file_key, []).append((loc, text))
    btn_rx = ESCAPE_PATTERNS[-1][1]
    btn_why = ESCAPE_PATTERNS[-1][2]
    for _fk, items in by_file.items():
        buf = "\n".join(t for _, t in items)
        for m in btn_rx.finditer(buf):
            inner = re.sub(r"\s+", " ", re.sub(r"^<button\b[^>]*>|</button>$", "", m.group(0), flags=re.I)).strip()
            if len(inner) >= 18:
                line_idx = buf[:m.start()].count("\n")
                loc = items[min(line_idx, len(items) - 1)][0]
                key = (loc, "long-button-copy")
                if key not in seen:
                    seen.add(key)
                    hits.append((loc, "long-button-copy", btn_why, inner[:100]))
    return hits


def cmd_anti_escape(args):
    import subprocess
    cmd = ["git", "-C", args.repo, "diff", "-U0", args.base]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        print("ANTI-ESCAPE ERROR: %s" % proc.stderr.decode("utf-8", "replace").strip())
        return 2
    added = []
    cur_file = ""
    cur_ln = 0
    for raw in proc.stdout.decode("utf-8", "replace").splitlines():
        if raw.startswith("+++ b/"):
            cur_file = raw[6:].strip()
        elif raw.startswith("@@ "):
            m = re.search(r"\+(\d+)", raw)
            cur_ln = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            added.append((f"{cur_file}:{cur_ln}", raw[1:]))
            cur_ln += 1
    st_proc = subprocess.run(["git", "-C", args.repo, "status", "--porcelain"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    untracked = []
    if st_proc.returncode == 0:
        for ln in st_proc.stdout.decode("utf-8", "replace").splitlines():
            if ln.startswith("?? "):
                untracked.append(ln[3:].strip())
    hits = scan_escape_lines(added)
    print("ANTI-ESCAPE base=%s added_lines=%d hits=%d untracked=%d"
          % (args.base, len(added), len(hits), len(untracked)))
    for loc, rule_id, why, snippet in hits[:30]:
        print("  [%s] %s — %s | %s" % (rule_id, loc, why, snippet))
    for uf in untracked[:10]:
        print("  [untracked] %s — 未跟踪文件未进 git diff，请另跑 scan 复核" % uf)
    return 1 if (args.strict and hits) else 0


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

    p_dom = sub.add_parser("dom", help="运行态 DOM 小字与无障碍树探测（单文件 HTML / 动态页，需 playwright）")
    p_dom.add_argument("target", help="本地 HTML 文件路径或 http(s)/file URL")
    p_dom.add_argument("--width", type=int, default=1280)
    p_dom.add_argument("--height", type=int, default=900)

    p_ae = sub.add_parser("anti-escape", help="审计 git diff 新增行是否存在微文案逃逸（超长 placeholder / 微调字号 / 行内噪声注释）")
    p_ae.add_argument("repo", nargs="?", default=".")
    p_ae.add_argument("--base", default="HEAD")
    p_ae.add_argument("--strict", action="store_true")

    args = ap.parse_args()
    if args.selfcheck:
        sys.exit(cmd_selfcheck(args))
    if args.cmd == "rules":
        sys.exit(cmd_rules(args))
    if args.cmd == "scan":
        sys.exit(cmd_scan(args))
    if args.cmd == "dom":
        sys.exit(cmd_dom(args))
    if args.cmd == "anti-escape":
        sys.exit(cmd_anti_escape(args))
    ap.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
