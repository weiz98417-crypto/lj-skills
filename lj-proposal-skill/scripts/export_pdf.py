#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export_pdf.py — 把立项一页纸或完整提案（Markdown）转为高管级 A4 打印 HTML 与 PDF（零第三方依赖）。

支持两种版式主题：
  · --theme exec（默认）：高管决策看板版。检测到一页纸核心字段时，自动在页首提炼关键决策指标卡
    （首年/分项投入、中性场景产出与回收期、退出红线、国企双账标识），对【】小节与表格启用防断页和清晰层次；
  · --theme plain：简洁公文排版。

用法:
  python scripts/export_pdf.py <一页纸或报告.md> [--out 输出.pdf] [--theme exec|plain] [--html-only]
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
_BRACKET_HEAD_RE = re.compile(r"^【([^】]+)】(.*)$")
_DECOR_LINE_RE = re.compile(r"^[━─═\-]{6,}$")


def _inline(text):
    esc = html.escape(text)
    esc = _SAFE_LINK_RE.sub(r'<a href="\2">\1</a>', esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    esc = esc.replace("【未核验·估算】", '<span class="tag-est">未核验·估算</span>')
    esc = re.sub(r"\[(Adopt|Trial|Assess|Hold)\]", r'<span class="tag-ring ring-\1">\1</span>', esc)
    return esc


def _clean_short(text, limit=30):
    s = re.sub(r"【未核验·估算】", "", str(text or "")).strip(" ，；。、：:")
    if len(s) <= limit:
        return s
    cut = s[:limit]
    for sep in ("；", "，", "。", " · ", " "):
        idx = cut.rfind(sep)
        if idx >= limit // 2:
            return cut[:idx].rstrip(" ，；。、：:")
    cut = re.sub(r"[0-9.%]+$", "", cut).rstrip(" ，；。、：:<>")
    return (cut or s[: limit - 1]) + "…"


def _extract_exec_kpis(md_text):
    """从一页纸正文中非侵入提取最多 4 项关键决策指标用于顶部概览条（提取精确数值，避免截断半句）。"""
    txt = md_text or ""
    if "【场景痛点】" not in txt and "【投入】" not in txt:
        return "", []

    proj_title = ""
    for ln in txt.splitlines():
        s = ln.strip()
        m = re.match(r"^(?:#+\s*)?项目名称[:：]\s*(.+)$", s)
        if m:
            proj_title = m.group(1).strip()
            break

    cards = []
    # 1) 投入：优先提取首年总计或期初金额 + 稳态年运维金额
    m_cap = re.search(r"一次性[:：]\s*([^\n]+)", txt)
    m_opx = re.search(r"年运维[:：]\s*([^\n]+)", txt)
    if m_cap:
        cap_line = m_cap.group(1)
        m_y1 = re.search(r"首年总(?:计|成本|预算)[^0-9]*([0-9]+(?:\.[0-9]+)?\s*万(?:元)?)", cap_line)
        m_c0 = re.search(r"([0-9]+(?:\.[0-9]+)?\s*万(?:元)?)", cap_line)
        if m_y1:
            cap_val = "首年 " + m_y1.group(1).replace(" ", "")
        elif m_c0:
            cap_val = "期初 " + m_c0.group(1).replace(" ", "")
        else:
            cap_val = _clean_short(cap_line.split("=")[-1], 16)
        sub_parts = []
        if m_c0 and m_y1:
            sub_parts.append("期初 " + m_c0.group(1).replace(" ", ""))
        if m_opx:
            m_o0 = re.search(r"([0-9]+(?:\.[0-9]+)?\s*万(?:元)?(?:/年)?)", m_opx.group(1))
            sub_parts.append("年运维 " + (m_o0.group(1).replace(" ", "") if m_o0 else _clean_short(m_opx.group(1), 14)))
        cards.append(("期初与运维投入", cap_val, " · ".join(sub_parts) or "建设与运维投入"))

    # 2) 中性场景产出与回本
    m_neu = re.search(r"^\s*中性[:：]\s*([^\n]+)", txt, re.M)
    if m_neu:
        neu_raw = m_neu.group(1).strip()
        m_pb = re.search(r"(?:回收期|回本时间)[^\d]*([0-9]+(?:\.[0-9]+)?\s*个?月)", neu_raw)
        pb_val = m_pb.group(1).replace(" ", "") if m_pb else "见正文测算"
        sub_bits = []
        m_ben = re.search(r"(?:年节省/增收|年省|年增收|年收益)[^0-9]*([0-9]+(?:\.[0-9]+)?\s*万(?:元)?)", neu_raw)
        m_roi = re.search(r"ROI\s*([0-9]+(?:\.[0-9]+)?%)", neu_raw, re.I)
        m_npv = re.search(r"NPV\s*([0-9.-]+\s*万(?:元)?)", neu_raw, re.I)
        if m_ben:
            sub_bits.append("年效 " + m_ben.group(1).replace(" ", ""))
        if m_roi:
            sub_bits.append("ROI " + m_roi.group(1))
        if m_npv:
            sub_bits.append("NPV " + m_npv.group(1).replace(" ", ""))
        cards.append(("中性回本周期", pb_val, " · ".join(sub_bits) if sub_bits else _clean_short(neu_raw, 28)))

    # 3) 退出红线（按分句完整提取，避免数字腰斩）
    m_exit = re.search(r"^\s*退出[:：]\s*([^\n]+)", txt, re.M)
    if m_exit:
        ex_line = m_exit.group(1).strip()
        first_clause = re.split(r"[，；。]", ex_line)[0].strip()
        first_clause = re.sub(r"^(?:首期\s*)?\d+\s*天试点结束时", "", first_clause).strip()
        cards.append(("止损退出红线", "量化触发停机", _clean_short(first_clause, 28)))

    # 4) 治理/口径标签
    is_soe = ("【政治账】" in txt and "【经济账】" in txt)
    m_dt = re.search(r"验证于(20\d{2}-\d{2}-\d{2})", txt)
    dt_str = m_dt.group(1) if m_dt else "待补日期"
    cards.append(("评审口径", "国企政治账+经济账" if is_soe else "商业投资回报", f"核验日期 {dt_str}"))
    return proj_title, cards[:4]


def md_to_html(md_text, title="AI 项目一页纸决策摘要", theme="exec"):
    lines = (md_text or "").splitlines()
    body = []
    in_ul = False
    in_ol = False
    in_table = False
    in_code = False
    in_sec_card = False
    code_buf = []
    table_header_done = False

    proj_title, kpi_cards = _extract_exec_kpis(md_text) if theme == "exec" else ("", [])
    if theme == "exec" and (proj_title or kpi_cards):
        banner = ['<header class="exec-banner">']
        if proj_title:
            banner.append(f'<div class="exec-kicker">AI 项目立项决策摘要</div><h1>{html.escape(proj_title)}</h1>')
        if kpi_cards:
            banner.append('<div class="kpi-grid">')
            for lbl, val, sub in kpi_cards:
                banner.append(
                    '<div class="kpi-card">'
                    f'<div class="kpi-label">{html.escape(lbl)}</div>'
                    f'<div class="kpi-val">{html.escape(val)}</div>'
                    f'<div class="kpi-sub">{html.escape(sub)}</div>'
                    '</div>'
                )
            banner.append("</div>")
        banner.append("</header>")
        body.append("".join(banner))

    def close_lists_and_tables():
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

    def close_sec_card():
        nonlocal in_sec_card
        close_lists_and_tables()
        if in_sec_card:
            body.append("</section>")
            in_sec_card = False

    for raw in lines:
        s = raw.strip()
        if s.startswith("```"):
            if in_code:
                body.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
                code_buf = []
                in_code = False
            else:
                close_lists_and_tables()
                in_code = True
            continue
        if in_code:
            code_buf.append(raw)
            continue
        if not s:
            close_lists_and_tables()
            continue
        if theme == "exec" and _DECOR_LINE_RE.match(s):
            close_sec_card()
            continue
        if theme == "exec" and proj_title and re.match(r"^项目名称[:：]\s*", s):
            continue

        m_bh = _BRACKET_HEAD_RE.match(s) if theme == "exec" else None
        if m_bh:
            close_sec_card()
            sec_name = m_bh.group(1).strip()
            rest = m_bh.group(2).strip()
            cls = "sec-card"
            if sec_name in ("政治账", "经济账"):
                cls += " sec-soe"
            elif "风险" in sec_name:
                cls += " sec-risk"
            elif sec_name == "申请事项":
                cls += " sec-ask"
            body.append(f'<section class="{cls}"><h2 class="sec-title">{html.escape(sec_name)}</h2>')
            in_sec_card = True
            if rest:
                body.append("<p>%s</p>" % _inline(rest))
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
            close_lists_and_tables()
            body.append("<h3>%s</h3>" % _inline(s[4:]))
        elif s.startswith("## "):
            close_sec_card()
            body.append("<h2>%s</h2>" % _inline(s[3:]))
        elif s.startswith("# "):
            close_sec_card()
            body.append("<h1>%s</h1>" % _inline(s[2:]))
        elif s.startswith("> "):
            close_lists_and_tables()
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
            close_sec_card()
            body.append("<hr/>")
        else:
            close_lists_and_tables()
            body.append("<p>%s</p>" % _inline(s))
    if in_code:
        body.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
    close_sec_card()

    css = (
        "@page { size: A4; margin: 10mm 12mm; }\n"
        "* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }\n"
        "body { font-family: 'Microsoft YaHei', 'PingFang SC', 'Noto Sans CJK SC', sans-serif; "
        "font-size: 9.2pt; line-height: 1.46; color: #1e293b; margin: 0; background: #ffffff; }\n"
        "h1 { font-size: 15pt; margin: 0 0 6px; padding-bottom: 4px; border-bottom: 2px solid #0f172a; color: #0f172a; }\n"
        "h2 { font-size: 11pt; margin: 9px 0 4px; color: #0f172a; border-left: 3px solid #1d4ed8; padding-left: 6px; page-break-after: avoid; }\n"
        "h3 { font-size: 9.8pt; margin: 7px 0 3px; color: #334155; page-break-after: avoid; }\n"
        "p { margin: 2.5px 0; }\n"
        "ul, ol { margin: 2.5px 0 5px; padding-left: 18px; }\n"
        "li { margin: 1.5px 0; }\n"
        "blockquote { margin: 5px 0; padding: 5px 9px; background: #f8fafc; border-left: 3px solid #64748b; font-size: 8.5pt; color: #334155; page-break-inside: avoid; }\n"
        "table { width: 100%; border-collapse: collapse; margin: 5px 0 7px; font-size: 8.4pt; page-break-inside: avoid; }\n"
        "th, td { border: 1px solid #cbd5e1; padding: 4px 6px; text-align: left; vertical-align: top; }\n"
        "th { background: #f1f5f9; font-weight: 700; color: #0f172a; }\n"
        "code { background: #f1f5f9; padding: 0 3px; border-radius: 2px; font-size: 8.4pt; }\n"
        "pre { background: #f8fafc; border: 1px solid #e2e8f0; padding: 6px 8px; font-size: 8pt; overflow-x: auto; page-break-inside: avoid; }\n"
        "a { color: #1d4ed8; text-decoration: none; }\n"
        "hr { border: 0; border-top: 1px solid #e2e8f0; margin: 7px 0; }\n"
        ".exec-banner { background: #0f172a; color: #f8fafc; padding: 10px 14px; border-radius: 6px; margin-bottom: 8px; page-break-inside: avoid; }\n"
        ".exec-banner h1 { color: #ffffff; border-bottom: 1px solid #334155; font-size: 13.5pt; margin: 2px 0 8px; padding-bottom: 5px; }\n"
        ".exec-kicker { font-size: 7.8pt; letter-spacing: 0.06em; color: #93c5fd; font-weight: 600; }\n"
        ".kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; }\n"
        ".kpi-card { background: #1e293b; border: 1px solid #334155; border-radius: 5px; padding: 6px 8px; }\n"
        ".kpi-label { font-size: 7.5pt; color: #94a3b8; }\n"
        ".kpi-val { font-size: 10.2pt; font-weight: 700; color: #f8fafc; margin: 2px 0; }\n"
        ".kpi-sub { font-size: 7.2pt; color: #cbd5e1; line-height: 1.3; }\n"
        ".sec-card { border: 1px solid #e2e8f0; border-left: 3.5px solid #1d4ed8; border-radius: 5px; padding: 6px 10px; margin-bottom: 6px; background: #ffffff; page-break-inside: avoid; }\n"
        ".sec-card.sec-soe { border-left-color: #b45309; background: #fffbeb; }\n"
        ".sec-card.sec-risk { border-left-color: #dc2626; background: #fef2f2; }\n"
        ".sec-card.sec-ask { border-left-color: #059669; background: #ecfdf5; }\n"
        ".sec-title { border-left: 0; padding-left: 0; margin: 0 0 3px; font-size: 10pt; color: #0f172a; }\n"
        ".tag-est { display: inline-block; background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; padding: 0 4px; border-radius: 3px; font-size: 7.8pt; font-weight: 600; }\n"
        ".tag-ring { display: inline-block; padding: 0 5px; border-radius: 3px; font-size: 7.8pt; font-weight: 700; }\n"
        ".ring-Adopt { background: #dcfce7; color: #166534; }\n"
        ".ring-Trial { background: #dbeafe; color: #1e40af; }\n"
        ".ring-Assess { background: #fef3c7; color: #92400e; }\n"
        ".ring-Hold { background: #fee2e2; color: #991b1b; }\n"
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
        "[官网](https://example.com) [坏](javascript:alert(1))\n\n> 注记",
        theme="plain",
    )
    exec_doc = md_to_html(
        "━━━━━━━━━━\n项目名称：智能对账立项\n━━━━━━━━━━\n"
        "【场景痛点】\n单据核对耗时【未核验·估算】1200小时\n"
        "【投入】\n一次性：建设与初始化 28.0万（含隐性成本 4.24万，首年总计 46.59万）\n"
        "年运维：14.35万/年（含模型 Token 0.29万 + 人工接管 8.06万）\n"
        "【产出】\n保守：年省18万，回收期11月\n中性：年省68.0万，ROI 170.9%，回收期8.2月（3年NPV 74.65万）\n乐观：年省88万，回收期6.3月\n"
        "【政治账】\n安全：数据不出域\n【经济账】\n利润总额：净增\n"
        "【最大风险+退出条件】\n退出：首期 90 天试点结束时核心准确率 < 85% 或人工接管率 > 35%，由项目负责人发起关停\n"
        "技术标注：RAG [Adopt] · 验证于2026-12-27\n",
        theme="exec",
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
        "exec-banner" in exec_doc and "kpi-grid" in exec_doc,
        "sec-soe" in exec_doc and "ring-Adopt" in exec_doc and "tag-est" in exec_doc,
        "首年 46.59万" in exec_doc and "年运维 14.35万/年" in exec_doc and "35%" in exec_doc,
    ]
    misses = sum(1 for c in checks if not c)
    _emit("[export-pdf-selfcheck] checks=%d misses=%d" % (len(checks), misses))
    return 0 if misses == 0 else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="立项一页纸/提案 Markdown → 高管版 A4 HTML/PDF")
    ap.add_argument("input")
    ap.add_argument("--out", default="")
    ap.add_argument("--theme", choices=("exec", "plain"), default="exec")
    ap.add_argument("--html-only", action="store_true")
    ns = ap.parse_args(args_in)

    if not os.path.isfile(ns.input):
        _emit(f"✘ 输入文件不存在：{ns.input}")
        return 2
    with io.open(ns.input, encoding="utf-8-sig", errors="replace") as fh:
        md = fh.read()
    base = os.path.splitext(ns.out or ns.input)[0]
    html_path = base + ".html"
    pdf_path = ns.out if ns.out.lower().endswith(".pdf") else (base + ".pdf")
    title = os.path.basename(base)
    with io.open(html_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(md_to_html(md, title=title, theme=ns.theme))
    if ns.html_only:
        _emit(f"✔ 已生成 A4 HTML（theme={ns.theme}）：{html_path}")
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
        _emit(f"✔ 已导出 A4 PDF（theme={ns.theme}）：{pdf_path}（{os.path.getsize(pdf_path)} B）")
        return 0
    _emit(f"⚠ PDF 导出未产出有效文件，保留 A4 HTML：{html_path}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
