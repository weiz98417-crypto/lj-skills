#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export_pdf.py — 把一页纸决策摘要（Markdown）转为可打印 A4 HTML，并优先调用本机 Edge/Chrome headless 导出 PDF。

零第三方 Python 依赖：只用标准库 + 系统已装的 Chromium 内核浏览器（找不到浏览器时仍产出高质量 A4 打印 HTML 并明确告知）。

用法:
  python scripts/export_pdf.py <一页纸.md> [--out 输出.pdf] [--html-only]
  python scripts/export_pdf.py --selfcheck
"""

import argparse
import html
import io
import os
import re
import shutil
import subprocess
import sys


def _emit(text):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write((text + "\n").encode("utf-8"))
        buf.flush()
    else:
        sys.stdout.write(text + "\n")


def find_browser():
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


_SAFE_LINK_RE = re.compile(r"\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+)\)")


def _inline(text):
    esc = html.escape(text)
    esc = _SAFE_LINK_RE.sub(r'<a href="\2">\1</a>', esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def md_to_html(md_text, title="AI 项目一页纸决策摘要"):
    lines = (md_text or "").splitlines()
    body = []
    in_ul = False
    in_ol = False
    in_table = False
    in_code = False
    code_buf = []
    table_header_done = False

    def close_blocks():
        nonlocal in_ul, in_ol, in_table, table_header_done
        if in_ul:
            body.append("</ul>")
            in_ul = False
        if in_ol:
            body.append("</ol>")
            in_ol = False
        if in_table:
            body.append("</tbody></table>")
            in_table = False
            table_header_done = False

    for raw in lines:
        s = raw.strip()
        if s.startswith("```"):
            if in_code:
                body.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
                code_buf = []
                in_code = False
            else:
                close_blocks()
                in_code = True
            continue
        if in_code:
            code_buf.append(raw)
            continue
        if not s:
            close_blocks()
            continue
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s[1:-1].split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells):
                continue
            if not in_table:
                if in_ul:
                    body.append("</ul>")
                    in_ul = False
                if in_ol:
                    body.append("</ol>")
                    in_ol = False
                body.append("<table>")
                in_table = True
                table_header_done = False
            if not table_header_done:
                body.append("<thead><tr>" + "".join("<th>%s</th>" % _inline(c) for c in cells) + "</tr></thead><tbody>")
                table_header_done = True
            else:
                body.append("<tr>" + "".join("<td>%s</td>" % _inline(c) for c in cells) + "</tr>")
            continue
        if in_table:
            body.append("</tbody></table>")
            in_table = False
            table_header_done = False
        if s.startswith("### "):
            close_blocks()
            body.append("<h3>%s</h3>" % _inline(s[4:]))
        elif s.startswith("## "):
            close_blocks()
            body.append("<h2>%s</h2>" % _inline(s[3:]))
        elif s.startswith("# "):
            close_blocks()
            body.append("<h1>%s</h1>" % _inline(s[2:]))
        elif s.startswith("> "):
            close_blocks()
            body.append("<blockquote>%s</blockquote>" % _inline(s[2:]))
        elif re.match(r"^[-*]\s+", s):
            if in_ol:
                body.append("</ol>")
                in_ol = False
            if not in_ul:
                body.append("<ul>")
                in_ul = True
            body.append("<li>%s</li>" % _inline(re.sub(r"^[-*]\s+", "", s)))
        elif re.match(r"^\d+\.\s+", s):
            if in_ul:
                body.append("</ul>")
                in_ul = False
            if not in_ol:
                body.append("<ol>")
                in_ol = True
            body.append("<li>%s</li>" % _inline(re.sub(r"^\d+\.\s+", "", s)))
        elif re.match(r"^-{3,}$", s):
            close_blocks()
            body.append("<hr/>")
        else:
            close_blocks()
            body.append("<p>%s</p>" % _inline(s))
    if in_code:
        body.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
    close_blocks()

    css = (
        "@page { size: A4; margin: 12mm 14mm; }\n"
        "body { font-family: 'Microsoft YaHei', 'PingFang SC', 'Noto Sans CJK SC', sans-serif; "
        "font-size: 9.5pt; line-height: 1.48; color: #1f2937; margin: 0; }\n"
        "h1 { font-size: 16pt; margin: 0 0 8px; padding-bottom: 5px; border-bottom: 2px solid #0f172a; }\n"
        "h2 { font-size: 11.5pt; margin: 11px 0 4px; color: #0f172a; border-left: 3px solid #2563eb; padding-left: 6px; }\n"
        "h3 { font-size: 10pt; margin: 8px 0 3px; color: #334155; }\n"
        "p { margin: 3px 0; }\n"
        "ul, ol { margin: 3px 0 6px; padding-left: 18px; }\n"
        "blockquote { margin: 6px 0; padding: 5px 9px; background: #f1f5f9; border-left: 3px solid #64748b; font-size: 8.8pt; color: #334155; }\n"
        "table { width: 100%; border-collapse: collapse; margin: 5px 0 7px; font-size: 8.6pt; }\n"
        "th, td { border: 1px solid #cbd5e1; padding: 4px 6px; text-align: left; }\n"
        "th { background: #f8fafc; font-weight: 600; }\n"
        "code { background: #f1f5f9; padding: 0 3px; border-radius: 2px; font-size: 8.6pt; }\n"
        "pre { background: #f8fafc; border: 1px solid #e2e8f0; padding: 6px 8px; font-size: 8.2pt; overflow-x: auto; }\n"
        "a { color: #2563eb; text-decoration: none; }\n"
        "hr { border: 0; border-top: 1px solid #e2e8f0; margin: 8px 0; }\n"
    )
    return (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'/>"
        f"<title>{html.escape(title)}</title><style>{css}</style></head>"
        f"<body>{''.join(body)}</body></html>"
    )


def _selfcheck():
    doc = md_to_html(
        "# 标题\n\n| A | B |\n|---|---|\n| 1 | **2** |\n\n"
        "- 要点\n\n1. 第一步\n2. 第二步\n\n"
        "```python\nprint(1)\n```\n\n"
        "[官网](https://example.com) [坏](javascript:alert(1))\n\n> 注记"
    )
    checks = [
        "<h1>标题</h1>" in doc,
        "<table>" in doc,
        "<strong>2</strong>" in doc,
        "<ul><li>要点</li></ul>" in doc,
        "<ol><li>第一步</li><li>第二步</li></ol>" in doc,
        "<pre><code>print(1)</code></pre>" in doc,
        '<a href="https://example.com">官网</a>' in doc,
        "javascript:alert" not in doc or '<a href="javascript:' not in doc,
        "<blockquote>注记</blockquote>" in doc,
        "size: A4" in doc,
    ]
    misses = sum(1 for c in checks if not c)
    _emit("[export-pdf-selfcheck] checks=%d misses=%d" % (len(checks), misses))
    return 0 if misses == 0 else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="一页纸 Markdown → A4 打印 HTML/PDF")
    ap.add_argument("input")
    ap.add_argument("--out", default="")
    ap.add_argument("--html-only", action="store_true")
    ns = ap.parse_args(args_in)

    if not os.path.isfile(ns.input):
        _emit(f"✘ 输入文件不存在：{ns.input}")
        return 2
    with io.open(ns.input, encoding="utf-8", errors="replace") as fh:
        md = fh.read()
    base = os.path.splitext(ns.out or ns.input)[0]
    html_path = base + ".html"
    pdf_path = ns.out if ns.out.lower().endswith(".pdf") else (base + ".pdf")
    title = os.path.basename(base)
    with io.open(html_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(md_to_html(md, title=title))
    if ns.html_only:
        _emit(f"✔ 已生成 A4 HTML：{html_path}")
        return 0
    browser = find_browser()
    if not browser:
        _emit(f"⚠ 未检测到 Edge/Chrome，已生成可打印 A4 HTML：{html_path}")
        return 0
    file_url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
    cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
           f"--print-to-pdf={os.path.abspath(pdf_path)}", file_url]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    except Exception as exc:
        _emit(f"⚠ PDF 导出异常（{exc}），保留 A4 HTML：{html_path}")
        return 1
    if proc.returncode == 0 and os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0:
        _emit(f"✔ 已导出 A4 PDF：{pdf_path}（{os.path.getsize(pdf_path)} B）")
        return 0
    _emit(f"⚠ PDF 导出未产出有效文件，保留 A4 HTML：{html_path}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
