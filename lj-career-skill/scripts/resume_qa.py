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
_SUITE_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "lj-skills", "scripts")
for _p in (_HERE, _SUITE_SCRIPTS):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
import print_clean

try:
    import lessons_store as LS
except Exception:
    LS = None

SKILL_NAME = "lj-career-skill"


def _record_qa_lessons(report, project, base_dir=None, as_of=None):
    """把简历 QA 的真实失败项写入共享运行时经验库（candidate -> 跨 2 项目自动 active）。"""
    if LS is None or not isinstance(report, dict) or report.get("ok"):
        return []
    recorded = []
    hits = report.get("print_clean_hits") or []
    if hits:
        res = LS.record(
            SKILL_NAME,
            "resume",
            "简历成稿含内部禁词或占位标记",
            f"print_clean 命中 {len(hits)} 条：{str(hits[0])[:60]}",
            "交付 HTML/PDF 简历前必须跑 resume_qa.py，清除主张账本、待确认与占位符等内部词。",
            source_project=project,
            evidence=str(report.get("input") or ""),
            base_dir=base_dir,
            as_of=as_of,
        )
        recorded.append({"id": res["lesson"]["id"], "status": res["lesson"]["status"], "trigger": res["lesson"]["trigger"]})

    errs = (report.get("layout") or {}).get("errors") or []
    for err in errs:
        msg = str(err)
        if "页数超标" in msg:
            res = LS.record(
                SKILL_NAME,
                "resume",
                "简历 PDF 超页溢出",
                msg,
                "单页简历须压缩冗余经历或行距，保证导出 PDF 页数不超过目标上限。",
                source_project=project,
                evidence=str(report.get("pdf") or report.get("input") or ""),
                base_dir=base_dir,
                as_of=as_of,
            )
            recorded.append({"id": res["lesson"]["id"], "status": res["lesson"]["status"], "trigger": res["lesson"]["trigger"]})
        elif "最小字号过小" in msg:
            res = LS.record(
                SKILL_NAME,
                "resume",
                "简历正文最小字号低于可读下限",
                msg,
                "不得靠把字号压到下限以下硬塞单页，应通过删减低相关经历控制版面。",
                source_project=project,
                evidence=str(report.get("pdf") or report.get("input") or ""),
                base_dir=base_dir,
                as_of=as_of,
            )
            recorded.append({"id": res["lesson"]["id"], "status": res["lesson"]["status"], "trigger": res["lesson"]["trigger"]})
    return recorded


def _query_resume_lessons(base_dir=None, top_k=5, max_chars=600):
    if LS is None:
        return []
    try:
        return LS.query(
            SKILL_NAME,
            scopes=["resume", "general"],
            top_k=top_k,
            max_chars=max_chars,
            base_dir=base_dir,
            bump_hits=False,
        )
    except Exception:
        return []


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
    import shutil
    import tempfile

    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    hits_bad = print_clean.check_text("主张账本待确认")
    hits_good = print_clean.check_text("主导检索系统改造，将响应延迟从 800ms 降至 120ms。")
    ok("forbidden terms detected", bool(hits_bad))
    ok("clean resume wording passes", not hits_good)

    tmp = tempfile.mkdtemp(prefix="lj_rqa_")
    try:
        ldir = os.path.join(tmp, "lessons")
        bad_html = os.path.join(tmp, "bad.html")
        good_html = os.path.join(tmp, "good.html")
        with io.open(bad_html, "w", encoding="utf-8") as fh:
            fh.write("<html><body><p>主张账本 待确认</p></body></html>")
        with io.open(good_html, "w", encoding="utf-8") as fh:
            fh.write("<html><body><p>主导检索系统改造，将响应延迟从 800ms 降至 120ms。</p></body></html>")

        # 离线验证禁词失败 -> 记录 candidate -> 跨第 2 个项目升格 active
        bad_rep = {
            "ok": False,
            "input": bad_html,
            "pdf": None,
            "print_clean_hits": print_clean.check_text(print_clean.extract_text(pathlib.Path(bad_html))[0]),
            "layout": {"available": False, "errors": [], "warnings": []},
        }
        rec1 = _record_qa_lessons(bad_rep, "cand-a", base_dir=ldir, as_of="2026-12-28")
        ok("first project QA failure records candidate lesson",
           LS is not None and len(rec1) == 1 and rec1[0]["status"] == "candidate")

        rec2 = _record_qa_lessons(bad_rep, "cand-b", base_dir=ldir, as_of="2026-12-28")
        ok("second distinct project auto-promotes lesson to active",
           LS is not None and len(rec2) == 1 and rec2[0]["status"] == "active")

        good_rep = {
            "ok": True,
            "input": good_html,
            "pdf": None,
            "print_clean_hits": print_clean.check_text(print_clean.extract_text(pathlib.Path(good_html))[0]),
            "layout": {"available": False, "errors": [], "warnings": []},
        }
        rec_ok = _record_qa_lessons(good_rep, "cand-c", base_dir=ldir, as_of="2026-12-28")
        ok("clean QA report records zero lessons", len(rec_ok) == 0)

        active = _query_resume_lessons(base_dir=ldir, top_k=5, max_chars=600)
        ok("resume lessons query returns promoted active guardrail",
           len(active) == 1 and "resume_qa.py" in active[0].get("guardrail", ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[resume-qa-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="简历一键 Print QA")
    ap.add_argument("target")
    ap.add_argument("--max-pages", type=int, default=1)
    ap.add_argument("--min-font-pt", type=float, default=7.5)
    ap.add_argument("--pdf-out", default="")
    ap.add_argument("--record-lessons", action="store_true", help="将失败原因写入共享经验库")
    ap.add_argument("--project", default="", help="来源项目/候选人代号（缺省取文件名）")
    ap.add_argument("--lessons-dir", default="", help="自定义经验库目录")
    ap.add_argument("--no-lessons", action="store_true", help="不附带活跃避坑经验提示")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(args_in)

    report, rc = run_qa(ns.target, max_pages=ns.max_pages,
                        min_font_pt=ns.min_font_pt, pdf_out=ns.pdf_out)
    ldir = ns.lessons_dir or None
    proj = ns.project or pathlib.Path(ns.target).stem or "resume-qa"
    recorded = []
    if ns.record_lessons and "error" not in report:
        recorded = _record_qa_lessons(report, proj, base_dir=ldir)
        report["lessons_recorded"] = recorded
    active_lessons = [] if ns.no_lessons else _query_resume_lessons(base_dir=ldir)
    if not ns.no_lessons:
        report["active_lessons"] = [
            {"id": x.get("id"), "scope": x.get("scope"), "guardrail": x.get("guardrail")}
            for x in active_lessons
        ]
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
    if recorded:
        _emit(f"  经验入库：{len(recorded)} 条")
        for item in recorded:
            _emit(f"    - {item['id']} [{item['status']}] {item['trigger']}")
    if active_lessons and LS is not None:
        _emit(f"  历史避坑经验（{len(active_lessons)} 条）：")
        for item in active_lessons:
            _emit("    " + LS.format_lesson_line(item))
    return rc


if __name__ == "__main__":
    sys.exit(main())
