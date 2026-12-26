#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""resume_qa.py — 简历一键 Print QA（HTML→PDF 导出 + 页数/末页填充率/最小字号/禁词联合验收）。

复用同目录 print_clean.py 的禁词判据，不另抄一份规则。
用法:
  python scripts/resume_qa.py <resume.html|resume.pdf> [--max-pages 1] [--min-font-pt 7.5] [--pdf-out out.pdf] [--json]
  python scripts/resume_qa.py --selfcheck
"""

import argparse
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import print_clean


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
    for c in (
        shutil.which("msedge"), shutil.which("chrome"), shutil.which("google-chrome"),
        shutil.which("chromium"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ):
        if c and os.path.isfile(c):
            return c
    return None


def render_pdf(html_path, pdf_path):
    browser = find_browser()
    if not browser:
        return False, "未检测到 Edge/Chrome headless"
    url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
    cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
           "--print-to-pdf=%s" % os.path.abspath(pdf_path), url]
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    except Exception as exc:
        return False, str(exc)
    if p.returncode == 0 and os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0:
        return True, pdf_path
    return False, "浏览器未生成有效 PDF"


def inspect_pdf_layout(pdf_path, max_pages=1, min_font_pt=7.5):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"available": False, "warnings": ["未安装 PyMuPDF，跳过物理版面与字号测量"], "errors": []}
    doc = fitz.open(pdf_path)
    errors, warnings = [], []
    min_size = None
    last_fill = 0.0
    try:
        pages = len(doc)
        if pages > max_pages:
            errors.append("页数超标：%d 页 > 上限 %d 页" % (pages, max_pages))
        for idx, page in enumerate(doc):
            h = max(1.0, page.rect.height)
            max_y = 0.0
            d = page.get_text("dict")
            for blk in d.get("blocks") or []:
                for line in blk.get("lines") or []:
                    for span in line.get("spans") or []:
                        if (span.get("text") or "").strip():
                            sz = float(span.get("size") or 0.0)
                            if sz > 0 and (min_size is None or sz < min_size):
                                min_size = sz
                            bbox = span.get("bbox") or (0, 0, 0, 0)
                            if bbox[3] > max_y:
                                max_y = bbox[3]
            if idx == pages - 1:
                last_fill = round(max_y / h, 3)
        if pages > 1 and last_fill < 0.18:
            warnings.append("末页填充率仅 %.1f%%，疑似孤行溢出" % (last_fill * 100.0))
        if min_size is not None and min_size < min_font_pt:
            errors.append("最小字号过小：%.1fpt < 下限 %.1fpt" % (min_size, min_font_pt))
        return {
            "available": True,
            "pages": pages,
            "last_page_fill_ratio": last_fill,
            "min_font_pt": round(min_size, 2) if min_size is not None else None,
            "errors": errors,
            "warnings": warnings,
        }
    finally:
        doc.close()


def run_qa(target_path, max_pages=1, min_font_pt=7.5, pdf_out=""):
    p = pathlib.Path(target_path)
    if not p.is_file():
        return {"ok": False, "error": "文件不存在：%s" % target_path}, 2

    pdf_path = str(p)
    exported = False
    export_err = ""
    if p.suffix.lower() in (".html", ".htm"):
        out_p = pdf_out or str(p.with_suffix(".pdf"))
        ok, info = render_pdf(str(p), out_p)
        if ok:
            pdf_path = out_p
            exported = True
        else:
            export_err = info

    # 禁词检查（有 PDF 查 PDF，否则回退查 HTML 近似）
    check_target = pathlib.Path(pdf_path if (p.suffix.lower() == ".pdf" or exported) else str(p))
    text, mode = print_clean.extract_text(check_target)
    if text is None and check_target.suffix.lower() == ".pdf" and p.suffix.lower() in (".html", ".htm"):
        text, mode = print_clean.extract_text(p)
    clean_hits = print_clean.check_text(text) if text is not None else []
    layout = (inspect_pdf_layout(pdf_path, max_pages=max_pages, min_font_pt=min_font_pt)
              if (p.suffix.lower() == ".pdf" or exported)
              else {"available": False, "errors": [], "warnings": [export_err or "未导出 PDF"]})

    ok = (len(clean_hits) == 0 and len(layout.get("errors") or []) == 0)
    report = {
        "ok": ok,
        "input": str(p),
        "pdf": pdf_path if (p.suffix.lower() == ".pdf" or exported) else None,
        "print_clean_mode": mode,
        "print_clean_hits": clean_hits,
        "layout": layout,
    }
    return report, (0 if ok else 1)


def _selfcheck():
    # 只测纯文本禁词与报告结构，不强依赖浏览器
    hits_bad = print_clean.check_text("主张账本待确认")
    hits_good = print_clean.check_text("主导检索系统改造，将响应延迟从 800ms 降至 120ms。")
    ok = bool(hits_bad) and not hits_good
    _emit("[resume-qa-selfcheck] checks=2 misses=%d" % (0 if ok else 1))
    return 0 if ok else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="简历一键 Print QA")
    ap.add_argument("target")
    ap.add_argument("--max-pages", type=int, default=1)
    ap.add_argument("--min-font-pt", type=float, default=7.5)
    ap.add_argument("--pdf-out", default="")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(args_in)

    report, rc = run_qa(ns.target, max_pages=ns.max_pages,
                        min_font_pt=ns.min_font_pt, pdf_out=ns.pdf_out)
    if ns.json:
        _emit(json.dumps(report, ensure_ascii=False, indent=2))
        return rc
    if "error" in report:
        _emit("✘ %s" % report["error"])
        return rc
    tag = "✔ 通过" if report["ok"] else "✘ 未通过"
    _emit(f"{tag} · {report['input']}")
    if report.get("pdf"):
        _emit(f"  PDF：{report['pdf']}")
    _emit(f"  禁词检查（{report['print_clean_mode']}）：命中 {len(report['print_clean_hits'])} 条")
    for h in report["print_clean_hits"][:8]:
        _emit(f"    - {h}")
    lay = report["layout"]
    if lay.get("available"):
        _emit(f"  版面测量：页数={lay['pages']} 末页填充={lay['last_page_fill_ratio']*100:.1f}% 最小字号={lay['min_font_pt']}pt")
    for e in lay.get("errors") or []:
        _emit(f"  ✘ {e}")
    for w in lay.get("warnings") or []:
        _emit(f"  ⚠ {w}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
