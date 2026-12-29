#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lj-ui-copy-skill 轻量候选扫描、运行态无障碍回归与规则注入工具。

设计原则：
  1. 核心命令只用 Python 标准库，零强制外部依赖（dom 子命令可选依赖 playwright）。
  2. `rules` / `--selfcheck` 是硬闸：契约不合格或夹具漏抓一律非零退出。
  3. `scan` 是提示模式（advisory）：只列出待过删字测试的候选位置并报告覆盖数
     `files=N hits=M`，默认退出码 0；防止把 regex 写成死板报错逼模型逃逸。
     传入 `--strict` 时有命中才返回 1（供受控夹具或团队显式启用）。
"""

import argparse
from collections import Counter
import importlib.util
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SUITE_DIR = os.path.dirname(SKILL_DIR)
DEFAULT_RULES = os.path.join(SKILL_DIR, "references", "ui-copy-rules.json")

SCHEMA_VERSION = "ui-copy-rules-1"
ALLOWED_TOP_KEYS = {"schema", "extensions", "ignore_dirs", "rules"}
ALLOWED_RULE_KEYS = {"id", "kind", "severity", "pattern", "why"}
ALLOWED_KINDS = {"regex", "literal"}
ALLOWED_SEVERITIES = {"candidate", "info"}

AGENTS_MARKER_START = "<!-- lj-ui-copy:start -->"
AGENTS_MARKER_END = "<!-- lj-ui-copy:end -->"
AGENTS_LINE_BUDGET = 200

ARIA_SEMANTIC_ROLES = (
    "button", "link", "textbox", "searchbox", "combobox", "checkbox",
    "radio", "switch", "tab", "menuitem", "heading", "navigation",
    "main", "dialog", "region", "alert", "form",
)
_ARIA_LINE_RE = re.compile(
    r"^\s*-\s*(" + "|".join(ARIA_SEMANTIC_ROLES) + r")\b(?:\s+\"([^\"]*)\")?",
    re.IGNORECASE,
)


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


def blank_non_markup_blocks(text):
    """把 <style>...</style> 与 <script>...</script> 内部置空并保留换行，避免 CSS/JS 字符串误报。"""
    def _repl(m):
        return re.sub(r"[^\n]", "", m.group(0))
    out = re.sub(r"<style\b[^>]*>.*?</style>", _repl, text, flags=re.IGNORECASE | re.DOTALL)
    out = re.sub(r"<script\b[^>]*>.*?</script>", _repl, out, flags=re.IGNORECASE | re.DOTALL)
    return out


def scan_lines(relpath, lines, compiled, include_info=True):
    """扫描行列表，返回 (relpath, lineno, rule_id, severity, matched, snippet) 元组列表。"""
    hits = []
    for lineno, line in lines:
        for rule, rx in compiled:
            sev = rule["severity"]
            if not include_info and sev == "info":
                continue
            if rule["kind"] == "regex":
                m = rx.search(line)
                if m:
                    hits.append((relpath, lineno, rule["id"], sev, m.group(0), line.strip()[:120]))
            else:
                if rule["pattern"] in line:
                    hits.append((relpath, lineno, rule["id"], sev, rule["pattern"], line.strip()[:120]))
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


def _build_git_diff_cmd(repo_dir, base=None, staged=False):
    cmd = ["git", "-C", repo_dir, "diff", "-U0", "--no-color"]
    if staged:
        cmd.append("--cached")
    elif base:
        cmd.append(base)
    return cmd


def collect_diff_added(repo_dir, exts, base=None, staged=False):
    ext_set = {e.lower() for e in exts}
    cmd = _build_git_diff_cmd(repo_dir, base=base, staged=staged)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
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


def extract_aria_entries(aria_yaml):
    """从 Playwright aria_snapshot YAML 提取交互控件与地标语义条目。"""
    entries = []
    for raw in (aria_yaml or "").splitlines():
        m = _ARIA_LINE_RE.match(raw)
        if not m:
            continue
        role = m.group(1).lower()
        name = (m.group(2) or "").strip()
        if name:
            entries.append('%s "%s"' % (role, name))
        else:
            # 仅对交互角色或结构地标保留无名占位（重复统计靠 Counter）
            entries.append(role)
    return entries


def diff_aria_snapshots(before_yaml, after_yaml):
    """对比改造前后 Aria Snapshot YAML，使用多重集精确核对缺失与新增语义。"""
    before_list = extract_aria_entries(before_yaml)
    after_list = extract_aria_entries(after_yaml)
    bc = Counter(before_list)
    ac = Counter(after_list)
    removed = []
    added = []
    for item in sorted(bc.keys() | ac.keys()):
        diff = bc[item] - ac[item]
        if diff > 0:
            removed.extend([item] * diff)
        elif diff < 0:
            added.extend([item] * (-diff))
    return {
        "before_count": len(before_list),
        "after_count": len(after_list),
        "removed": removed,
        "added": added,
    }


def _atomic_write_text(path, content):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def inject_agents_md(target_path, lang="zh", dry_run=False):
    """幂等地将 UI 文案规则块写入或更新到目标项目 AGENTS.md。"""
    if lang not in ("zh", "en"):
        raise ValueError("lang 仅支持 zh 或 en，收到: %r" % lang)
    rules_file = os.path.join(SKILL_DIR, "references", "agents-rules-%s.md" % lang)
    if not os.path.isfile(rules_file):
        raise ValueError("规则模板不存在: %s" % rules_file)
    with io.open(rules_file, encoding="utf-8") as fh:
        body = fh.read().strip()
    block = "%s\n%s\n%s" % (AGENTS_MARKER_START, body, AGENTS_MARKER_END)

    agents_path = os.path.join(target_path, "AGENTS.md") if os.path.isdir(target_path) else target_path
    if os.path.isfile(agents_path):
        with io.open(agents_path, encoding="utf-8", errors="replace") as fh:
            existing = fh.read()
        pattern = re.compile(
            re.escape(AGENTS_MARKER_START) + r".*?" + re.escape(AGENTS_MARKER_END),
            re.DOTALL,
        )
        if pattern.search(existing):
            updated = pattern.sub(lambda _m: block, existing, count=1)
            mode = "unchanged" if updated == existing else "updated"
        else:
            sep = "" if (not existing or existing.endswith("\n\n")) else ("\n" if existing.endswith("\n") else "\n\n")
            updated = existing + sep + block + "\n"
            mode = "appended"
    else:
        updated = block + "\n"
        mode = "created"

    if not dry_run and mode != "unchanged":
        _atomic_write_text(agents_path, updated)

    line_count = len(updated.splitlines())
    budget = "over-%d" % AGENTS_LINE_BUDGET if line_count > AGENTS_LINE_BUDGET else "ok"
    return {
        "path": os.path.abspath(agents_path),
        "mode": mode,
        "lang": lang,
        "lines": line_count,
        "budget": budget,
        "dry_run": bool(dry_run),
    }


def find_lessons_store():
    """定位套件共享 lessons_store.py。"""
    home = os.path.expanduser("~")
    candidates = [
        SUITE_DIR,
        os.path.join(home, ".agents", "skills"),
        os.path.join(home, ".qoder", "skills"),
        os.path.join(home, ".claude", "skills"),
        os.path.join(".agents", "skills"),
        os.path.join(".qoder", "skills"),
    ]
    for root in candidates:
        cand = os.path.normpath(os.path.join(root, "lj-skills", "scripts", "lessons_store.py"))
        if os.path.isfile(cand):
            return cand
    return None


def _run_lessons_cli(skill_name, argv):
    l_path = find_lessons_store()
    if not l_path:
        sys.stderr.write("[gate.py lessons] 找不到 lessons_store.py\n")
        sys.exit(2)
    spec = importlib.util.spec_from_file_location("lj_lessons_store", l_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rest = list(argv)
    if not rest:
        rest = ["list", "--skill", skill_name]
    elif rest[0] in ("record", "query", "list", "activate", "prune", "promote") and "--skill" not in rest:
        rest = [rest[0], "--skill", skill_name] + rest[1:]
    sys.exit(mod.main(rest))


ESCAPE_PATTERNS = (
    ("font-size-bump",
     re.compile(
         r"font-size\s*:\s*(?:13\.[1-9]\d*|14(?:\.0+)?)px"
         r"|text-\[(?:13\.[1-9]\d*|14)px\]"
         r"|\btext-sm\b(?=[^\n]*(?:muted|slate-[45]00|gray-[45]00|zinc-[45]00|neutral-[45]00|helper|hint|caption|subtext))",
         re.I,
     ),
     "疑似将小字微调到 13.x–14px / text-sm 绕过 <=13px 检查"),
    ("long-placeholder", re.compile(r'placeholder\s*=\s*["\'][^"\']{24,}["\']', re.I),
     "疑似将删除的冗余说明转塞进超长 placeholder"),
    ("title-dump-escape", re.compile(r'\btitle\s*=\s*["\'][^"\']{20,}["\']', re.I),
     "疑似将删除的冗余说明转塞进原生 title 属性"),
    ("jsx-noise-escape",
     re.compile(
         r"\{\s*/\*\s*(?:Render|Show|Display|渲染|显示|展示)\b"
         r"|<!--\s*(?:Render|Show|Display|渲染|显示|展示)\b",
         re.I,
     ),
     "疑似将可见小字改成无信息量的 JSX/HTML 行内流水账注释"),
)

_LONG_ACTION_TAGS = ("button", "Button", "a-button", "el-button", "a")
_SMALL_SIZE_REMOVED_RE = re.compile(r"\btext-xs\b|font-size\s*:\s*1[0-3]px|text-\[1[0-3]px\]", re.I)
_TEXT_SM_ADDED_RE = re.compile(r"\btext-sm\b", re.I)


def scan_escape_lines(lines):
    """支持单行逃逸规则与同一 hunk 内的跨行 button / Button / a-button / el-button / a 文案检测。"""
    hits = []
    seen = set()
    for ln, text in lines:
        for rule_id, rx, why in ESCAPE_PATTERNS:
            if rx.search(text):
                key = (ln, rule_id)
                if key not in seen:
                    seen.add(key)
                    hits.append((ln, rule_id, why, text.strip()[:100]))

    by_file = {}
    for loc, text in lines:
        file_key = loc.rsplit(":", 1)[0] if ":" in str(loc) else ""
        by_file.setdefault(file_key, []).append((loc, text))

    for _fk, items in by_file.items():
        buf = "\n".join(t for _, t in items)
        for tag in _LONG_ACTION_TAGS:
            tag_rx = re.compile(r"<%s\b[^>]*>(.*?)</%s>" % (re.escape(tag), re.escape(tag)), re.S)
            for m in tag_rx.finditer(buf):
                raw_inner = m.group(1)
                plain = re.sub(r"<[^>]+>", " ", raw_inner)
                plain = re.sub(r"\s+", " ", plain).strip()
                if len(plain) >= 18:
                    line_idx = buf[:m.start()].count("\n")
                    loc = items[min(line_idx, len(items) - 1)][0]
                    key = (loc, "long-button-copy")
                    if key not in seen:
                        seen.add(key)
                        hits.append((
                            loc,
                            "long-button-copy",
                            "疑似将说明句并入超长 <%s> 文案" % tag,
                            plain[:100],
                        ))
    return hits


def scan_escape_diff(added, removed):
    """在 added 行逃逸检测之外，额外检查同文件内 text-xs / <=13px 删行后紧接新增 text-sm 的提档逃逸。"""
    hits = scan_escape_lines(added)
    seen = {(h[0], h[1]) for h in hits}
    removed_small_files = set()
    for loc, text in removed:
        file_key = loc.rsplit(":", 1)[0] if ":" in str(loc) else ""
        if _SMALL_SIZE_REMOVED_RE.search(text):
            removed_small_files.add(file_key)
    for loc, text in added:
        file_key = loc.rsplit(":", 1)[0] if ":" in str(loc) else ""
        if file_key in removed_small_files and _TEXT_SM_ADDED_RE.search(text):
            key = (loc, "class-size-bump")
            if key not in seen:
                seen.add(key)
                hits.append((
                    loc,
                    "class-size-bump",
                    "疑似在同一文件中将 text-xs / <=13px 提档为 text-sm 规避检查",
                    text.strip()[:100],
                ))
    return hits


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

    include_info = not args.no_info
    hits = []
    file_count = 0
    try:
        if args.diff:
            diff_map = collect_diff_added(args.target, data["extensions"], base=args.base, staged=args.staged)
            file_count = len(diff_map)
            for relp in sorted(diff_map):
                hits.extend(scan_lines(relp, diff_map[relp], compiled, include_info=include_info))
        else:
            files = gather_files(args.target, data["extensions"], data["ignore_dirs"])
            file_count = len(files)
            base = args.target if os.path.isdir(args.target) else os.path.dirname(os.path.abspath(args.target))
            for fp in files:
                relp = os.path.relpath(fp, base).replace("\\", "/")
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    raw = fh.read()
                if os.path.splitext(fp)[1].lower() in {".html", ".htm", ".vue", ".svelte"}:
                    raw = blank_non_markup_blocks(raw)
                lines = list(enumerate(raw.splitlines(), 1))
                hits.extend(scan_lines(relp, lines, compiled, include_info=include_info))
    except ValueError as exc:
        print("SCAN-ERROR %s" % exc)
        return 2

    for relp, lineno, rid, sev, matched, snippet in hits:
        print("  %s:%d [%s:%s] %s | %s" % (relp, lineno, rid, sev, matched, snippet))
    active_rules = len([r for r, _rx in compiled if include_info or r["severity"] != "info"])
    print("UI-COPY-SCAN files=%d rules=%d hits=%d mode=%s" % (
        file_count, active_rules, len(hits), "diff" if args.diff else "path"))
    if args.strict and hits:
        return 1
    return 0


def cmd_dom(args):
    """运行态 DOM 小字清单、无名控件、WCAG 2.2 最小点击区与 Aria Snapshot 回归探测（可选依赖 playwright）。"""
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

    before_yaml = None
    if args.compare_aria:
        if not os.path.isfile(args.compare_aria):
            print("DOM-ERROR: --compare-aria 基线文件不存在: %s" % args.compare_aria)
            return 2
        with io.open(args.compare_aria, encoding="utf-8", errors="replace") as fh:
            before_yaml = fh.read()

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
          const isVisiblyHidden = (el, cs, rect) => {
            if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return true;
            if (rect.width === 0 || rect.height === 0) return true;
            if (el.classList && el.classList.contains('sr-only')) return true;
            if (el.closest && el.closest('.sr-only')) return true;
            if (rect.width <= 1 && rect.height <= 1) return true;
            return false;
          };
          const smallByFs = {};
          const smallItems = [];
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
            const rect = el.getBoundingClientRect();
            if (isVisiblyHidden(el, cs, rect)) continue;
            const fs = Math.round(parseFloat(cs.fontSize) * 10) / 10;
            if (fs <= 13.5) {
              smallCount += 1;
              smallByFs[fs] = (smallByFs[fs] || 0) + 1;
              if (smallItems.length < 200) {
                const cls = (typeof el.className === 'string' && el.className.trim())
                  ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.')
                  : '';
                smallItems.push({
                  fs,
                  tag: el.tagName.toLowerCase(),
                  cls,
                  text: txt.slice(0, 80)
                });
              }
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
          const unnamedControls = [];
          const tinyTargets = [];
          const controlNodes = document.querySelectorAll('button, a, [role="button"], input[type="checkbox"], input[type="radio"]');
          for (const ctrl of controlNodes) {
            const cs = getComputedStyle(ctrl);
            const rect = ctrl.getBoundingClientRect();
            if (isVisiblyHidden(ctrl, cs, rect)) continue;
            const tag = ctrl.tagName.toLowerCase();
            const isCheckOrRadio = tag === 'input' && (ctrl.type === 'checkbox' || ctrl.type === 'radio');
            const txt = (ctrl.innerText || ctrl.textContent || '').replace(/\\s+/g, ' ').trim();
            if (!isCheckOrRadio) {
              const hasAria = !!(ctrl.getAttribute('aria-label') || ctrl.getAttribute('aria-labelledby'));
              const hasDescLabel = !!ctrl.querySelector('[aria-label], img[alt]:not([alt=""])');
              if (!txt && !hasAria && !hasDescLabel) {
                unnamedControls.push({
                  tag,
                  id: ctrl.id || '',
                  cls: (typeof ctrl.className === 'string' ? ctrl.className.trim().slice(0, 40) : ''),
                });
              }
            }
            const isInlineLink = tag === 'a' && cs.display === 'inline' && !!ctrl.closest('p, li, td, th, dd');
            if (!isInlineLink && (rect.width < 24 || rect.height < 24)) {
              tinyTargets.push({
                tag,
                w: Math.round(rect.width * 10) / 10,
                h: Math.round(rect.height * 10) / 10,
                text: (txt || ctrl.getAttribute('aria-label') || '').slice(0, 40)
              });
            }
          }
          const stats = {
            ariaLabels: document.querySelectorAll('[aria-label]').length,
            ariaDescribedBy: document.querySelectorAll('[aria-describedby]').length,
            ariaExpanded: document.querySelectorAll('[aria-expanded]').length,
            srOnly: document.querySelectorAll('.sr-only').length,
          };
          return { smallCount, smallByFs, smallItems, unlabeledInputs, unnamedControls, tinyTargets, stats };
        }""")
        aria_snap = page.locator("body").aria_snapshot()
        browser.close()

    if args.save_aria:
        _atomic_write_text(args.save_aria, aria_snap + ("\n" if not aria_snap.endswith("\n") else ""))

    print("  small_by_fs=%s" % dict(sorted(report["smallByFs"].items())))
    print("  a11y_attrs=%s" % report["stats"])
    list_limit = max(0, args.list_small)
    for item in report["smallItems"][:list_limit]:
        print('  SMALL [%spx] <%s%s> "%s"' % (item["fs"], item["tag"], item["cls"], item["text"]))
    if list_limit and len(report["smallItems"]) > list_limit:
        print("  ... 另有 %d 条小字节点未展开（可用 --list-small 调大）" % (len(report["smallItems"]) - list_limit))
    for item in report["unlabeledInputs"]:
        print("  UNLABELED-INPUT <%s id=%r type=%r placeholder=%r>" % (
            item["tag"], item["id"], item["type"], item["placeholder"]))
    for item in report["unnamedControls"]:
        print("  UNNAMED-CONTROL <%s id=%r class=%r>" % (item["tag"], item["id"], item["cls"]))
    for item in report["tinyTargets"]:
        print('  TINY-TARGET <%s %sx%spx> "%s"' % (item["tag"], item["w"], item["h"], item["text"]))

    aria_suffix = ""
    if before_yaml is not None:
        adiff = diff_aria_snapshots(before_yaml, aria_snap)
        print("  aria_diff=before:%d after:%d removed:%d added:%d" % (
            adiff["before_count"], adiff["after_count"], len(adiff["removed"]), len(adiff["added"])))
        for entry in adiff["removed"][:30]:
            print("  ARIA-REMOVED: %s" % entry)
        aria_suffix = " aria_removed=%d" % len(adiff["removed"])

    print("UI-COPY-DOM small=%d unlabeled_inputs=%d unnamed_controls=%d tiny_targets=%d aria_chars=%d%s" % (
        report["smallCount"],
        len(report["unlabeledInputs"]),
        len(report["unnamedControls"]),
        len(report["tinyTargets"]),
        len(aria_snap),
        aria_suffix,
    ))
    return 0


def cmd_anti_escape(args):
    cmd = _build_git_diff_cmd(args.repo, base=None if args.staged else args.base, staged=args.staged)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        print("ANTI-ESCAPE ERROR: %s" % proc.stderr.decode("utf-8", "replace").strip())
        return 2
    added = []
    removed = []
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
        elif raw.startswith("-") and not raw.startswith("---"):
            removed.append((f"{cur_file}:0", raw[1:]))

    st_proc = subprocess.run(["git", "-C", args.repo, "status", "--porcelain"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    untracked = []
    if st_proc.returncode == 0:
        for ln in st_proc.stdout.decode("utf-8", "replace").splitlines():
            if ln.startswith("?? "):
                untracked.append(ln[3:].strip())
    hits = scan_escape_diff(added, removed)
    base_label = "STAGED" if args.staged else args.base
    print("ANTI-ESCAPE base=%s added_lines=%d removed_lines=%d hits=%d untracked=%d"
          % (base_label, len(added), len(removed), len(hits), len(untracked)))
    for loc, rule_id, why, snippet in hits[:30]:
        print("  [%s] %s — %s | %s" % (rule_id, loc, why, snippet))
    for uf in untracked[:10]:
        print("  [untracked] %s — 未跟踪文件未进 git diff，请另跑 scan 复核" % uf)
    return 1 if (args.strict and hits) else 0


def cmd_inject_agents(args):
    try:
        res = inject_agents_md(args.target, lang=args.lang, dry_run=args.dry_run)
    except ValueError as exc:
        print("AGENTS-INJECT-ERROR %s" % exc)
        return 2
    print("AGENTS-INJECT path=%s mode=%s lang=%s lines=%d budget=%s%s" % (
        res["path"], res["mode"], res["lang"], res["lines"], res["budget"],
        " dry_run=true" if res["dry_run"] else "",
    ))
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
    case("default rules load (>=7)", lambda: len(compiled) >= 7)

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

    # 3. Core scan rules + clean semantic ARIA
    dirty = [
        (1, '<p className="text-xs text-muted-foreground">点击后将导出当前筛选的数据</p>'),
        (2, '{/* Render export button */}'),
        (3, 'interface CardProps { title: string; helperText?: string; }'),
        (4, '<p className="text-slate-500 text-[0.75rem]">hint</p>'),
        (5, '<FormDescription>查看并管理您的账单设置</FormDescription>'),
        (6, '<a-typography-text type="secondary">View and manage your billing settings</a-typography-text>'),
        (7, '<el-text class="el-text--info">点击主线项目查看详情，点击右侧方钮折叠或展开模块</el-text>'),
        (8, '<Form.Item extra="补充说明" />'),
        (9, '<h2>四大痛点与五步事务链路</h2>'),
        (10, '<div className="card" onClick={openDetail}>项目</div>'),
        (11, '<button onClick={onDel}><TrashIcon /></button>'),
        (12, '<!-- Render sidebar list -->'),
    ]
    clean = [
        (1, '<button type="button" aria-label="导出当前筛选结果">导出</button>'),
        (2, '<p className="sr-only">仅统计已核销订单</p>'),
        (3, '/** 账单概览卡片，仅展示已出账账期。 */'),
        (4, '<span>10 个工作区、6 位专家、100% 溯源</span>'),
        (5, '<button aria-label="删除"><TrashIcon /></button>'),
    ]
    dirty_hits = scan_lines("dirty.tsx", dirty, compiled)
    dirty_ids = {h[2] for h in dirty_hits}
    clean_hits = scan_lines("clean.tsx", clean, compiled)
    no_info_ids = {h[2] for h in scan_lines("dirty.tsx", dirty, compiled, include_info=False)}
    case("catch muted-or-small-text", lambda: "muted-or-small-text" in dirty_ids)
    case("catch redundant-action-helper", lambda: "redundant-action-helper" in dirty_ids)
    case("catch jsx-inline-noise-comment", lambda: "jsx-inline-noise-comment" in dirty_ids)
    case("catch loose-helper-prop", lambda: "loose-helper-prop" in dirty_ids)
    case("catch tailwind/rem/antd/element/shadcn muted",
         lambda: sum(1 for h in dirty_hits if h[1] in (4, 5, 6, 7) and h[2] == "muted-or-small-text") == 4)
    case("catch AntD extra prop", lambda: any(h[1] == 8 and h[2] == "loose-helper-prop" for h in dirty_hits))
    case("catch zh+en AI interaction clichés",
         lambda: sum(1 for h in dirty_hits if h[1] in (5, 6, 7) and h[2] == "redundant-action-helper") == 3)
    case("catch ai-forced-number-cliche as info",
         lambda: any(h[1] == 9 and h[2] == "ai-forced-number-cliche" and h[3] == "info" for h in dirty_hits)
         and "ai-forced-number-cliche" not in no_info_ids)
    case("catch non-semantic clickable div", lambda: any(h[1] == 10 and h[2] == "non-semantic-clickable" for h in dirty_hits))
    case("catch icon-only button missing aria-label", lambda: any(h[1] == 11 and h[2] == "icon-button-missing-aria" for h in dirty_hits))
    case("catch HTML noise comment", lambda: any(h[1] == 12 and h[2] == "jsx-inline-noise-comment" for h in dirty_hits))
    case("clean semantic aria and real counts yield 0 hits", lambda: len(clean_hits) == 0)

    # 4. HTML <style> and <script> blocks ignored while line numbers stay exact
    sample_html = (
        "<!doctype html>\n"
        "<style>\n"
        ".muted { font-size: 12px; }\n"
        "</style>\n"
        "<script>\n"
        "const cfg = '四大痛点 text-xs';\n"
        "</script>\n"
        "<body>\n"
        "<p style=\"font-size: 12px\">redundant</p>\n"
        "</body>\n"
    )
    stripped_lines = list(enumerate(blank_non_markup_blocks(sample_html).splitlines(), 1))
    html_hits = scan_lines("sample.html", stripped_lines, compiled)
    case("strip <style> ignores CSS block", lambda: all(h[1] != 3 for h in html_hits))
    case("strip <script> ignores JS decoy", lambda: all(h[1] != 6 for h in html_hits))
    case("strip <style>/<script> preserves body line number",
         lambda: any(h[1] == 9 and h[2] == "muted-or-small-text" for h in html_hits))

    # 5. Aria Snapshot YAML diffing
    aria_before = (
        '- navigation "主导航"\n'
        '- heading "项目概览"\n'
        '- textbox "搜索"\n'
        '- paragraph: 点击后将导出\n'
        '- button "导出"\n'
        '- button "删除"\n'
        '- button "删除"\n'
    )
    aria_after_ok = (
        '- navigation "主导航"\n'
        '- heading "项目概览"\n'
        '- textbox "搜索"\n'
        '- button "导出"\n'
        '- button "删除"\n'
        '- button "删除"\n'
    )
    aria_after_bad = (
        '- navigation "主导航"\n'
        '- heading "项目概览"\n'
        '- button "删除"\n'
    )
    d_ok = diff_aria_snapshots(aria_before, aria_after_ok)
    d_bad = diff_aria_snapshots(aria_before, aria_after_bad)
    case("aria diff ignores deleted redundant paragraph",
         lambda: d_ok["removed"] == [] and d_ok["before_count"] == d_ok["after_count"])
    case("aria diff catches removed button/textbox/duplicate count",
         lambda: 'button "导出"' in d_bad["removed"]
         and 'textbox "搜索"' in d_bad["removed"]
         and d_bad["removed"].count('button "删除"') == 1)

    # 6. Anti-escape (including PascalCase <Button>, <el-button>, title dump, HTML comment, text-xs->text-sm)
    esc_hits = {h[1] for h in scan_escape_diff(
        added=[
            ("a:1", '<input placeholder="请在此处输入您的详细说明信息用于后续筛选与导出操作" />'),
            ("a:2", '<p style="font-size: 14px">hint</p>'),
            ("a:3", '{/* Render submit button */}'),
            ("a:4", '<!-- Render sidebar menu -->'),
            ("a:5", '<span title="点击这里可以查看并管理您当前筛选出的全部历史订单明细">明细</span>'),
            ("b:1", '<Button>'),
            ("b:2", '  确定并立即保存当前所有筛选配置到本地草稿箱'),
            ("b:3", '</Button>'),
            ("c:1", '<el-button>点击此按钮将立即把全部数据同步到远端归档库</el-button>'),
            ("d:1", '<p className="text-sm">提示</p>'),
        ],
        removed=[
            ("d:0", '<p className="text-xs">提示</p>'),
        ],
    )}
    case("anti-escape catches placeholder/bump/comments/title/Button/el-button/class-bump",
         lambda: {
             "long-placeholder", "font-size-bump", "jsx-noise-escape",
             "title-dump-escape", "long-button-copy", "class-size-bump",
         }.issubset(esc_hits))

    # 7. Idempotent inject-agents & line budget warning
    with tempfile.TemporaryDirectory() as td:
        target = os.path.join(td, "AGENTS.md")
        r1 = inject_agents_md(target, lang="zh")
        r2 = inject_agents_md(target, lang="zh")
        with io.open(target, encoding="utf-8") as fh:
            txt = fh.read()
        with io.open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(txt.replace("禁止冗余解释性文案", "OLD"))
        r3 = inject_agents_md(target, lang="zh")
        big = os.path.join(td, "BIG_AGENTS.md")
        with io.open(big, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(["line %d" % i for i in range(195)]) + "\n")
        r4 = inject_agents_md(big, lang="en")
        case("inject-agents create/unchanged/update idempotent",
             lambda: r1["mode"] == "created" and r2["mode"] == "unchanged" and r3["mode"] == "updated")
        case("inject-agents flags over-200 line budget",
             lambda: r4["mode"] == "appended" and r4["budget"] == "over-200")

    # 8. lessons_store locator & isolated list execution
    l_path = find_lessons_store()
    lessons_ok = False
    if l_path:
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ)
            env["LJ_LESSONS_DIR"] = td
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                [sys.executable, os.path.abspath(__file__), "lessons", "list"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
            )
            lessons_ok = (proc.returncode == 0)
    case("lessons passthrough runs cleanly against isolated store", lambda: lessons_ok)

    print("[ui-copy-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL %s" % f)
    return 1 if fails else 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) > 1 and sys.argv[1] == "lessons":
        _run_lessons_cli("lj-ui-copy-skill", sys.argv[2:])

    ap = argparse.ArgumentParser(description="lj-ui-copy-skill scanner, ARIA diff & rules tool")
    ap.add_argument("--selfcheck", action="store_true", help="运行规则契约与夹具自检")
    sub = ap.add_subparsers(dest="cmd")

    p_rules = sub.add_parser("rules", help="校验 ui-copy-rules.json 契约")
    p_rules.add_argument("--rules", default=DEFAULT_RULES)

    p_scan = sub.add_parser("scan", help="扫描候选微文案、AI 凑数编号词与行内噪声注释")
    p_scan.add_argument("target", help="目标文件、目录，或配合 --diff 传入 git 仓库目录")
    p_scan.add_argument("--diff", action="store_true", help="只扫描 git diff 新增行")
    p_scan.add_argument("--base", default=None, help="配合 --diff 指定比较基线（如 HEAD~1）")
    p_scan.add_argument("--staged", action="store_true", help="配合 --diff 仅扫描已暂存变更")
    p_scan.add_argument("--no-info", action="store_true", help="忽略 info 级提示规则（如 ai-forced-number-cliche）")
    p_scan.add_argument("--rules", default=DEFAULT_RULES)
    p_scan.add_argument("--strict", action="store_true", help="有命中时返回非零退出码")

    p_dom = sub.add_parser("dom", help="运行态 DOM 小字清单、无障碍回归与点击目标探测（需 playwright）")
    p_dom.add_argument("target", help="本地 HTML 文件路径或 http(s)/file URL")
    p_dom.add_argument("--width", type=int, default=1280)
    p_dom.add_argument("--height", type=int, default=900)
    p_dom.add_argument("--list-small", type=int, default=25, help="展开打印的小字节点上限")
    p_dom.add_argument("--save-aria", default=None, help="保存当前页面 Aria Snapshot YAML")
    p_dom.add_argument("--compare-aria", default=None, help="与改造前 Aria Snapshot YAML 对比语义缺失")

    p_ae = sub.add_parser("anti-escape", help="审计 git diff 是否存在微文案逃逸")
    p_ae.add_argument("repo", nargs="?", default=".")
    p_ae.add_argument("--base", default="HEAD")
    p_ae.add_argument("--staged", action="store_true", help="仅检查已暂存变更")
    p_ae.add_argument("--strict", action="store_true")

    p_inj = sub.add_parser("inject-agents", help="幂等写入或更新目标项目 AGENTS.md UI 文案规则块")
    p_inj.add_argument("target", help="目标项目目录或 AGENTS.md 文件路径")
    p_inj.add_argument("--lang", choices=("zh", "en"), default="zh")
    p_inj.add_argument("--dry-run", action="store_true")

    sub.add_parser("lessons", help="管理 UI 微文案跨项目经验库（透传 lessons_store.py）")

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
    if args.cmd == "inject-agents":
        sys.exit(cmd_inject_agents(args))
    ap.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
