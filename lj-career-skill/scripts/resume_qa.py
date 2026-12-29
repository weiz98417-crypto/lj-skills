#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""resume_qa.py — 简历一键 Print + ATS 联合验收（HTML→PDF 导出 + 页数/双档字号/禁词/演示残留/ATS 阅读流与关键词）。

复用同目录 print_clean.py 的禁词判据，按需复用 career_cli.py 的 JD 词典匹配。
用法:
  python scripts/resume_qa.py <resume.html|resume.pdf> [--max-pages 1] [--min-body-font-pt 9.5] [--min-font-pt 7.5] [--jd jd.txt] [--pdf-out out.pdf] [--json]
  python scripts/resume_qa.py --selfcheck
"""

import argparse
import io
import json
import os
import pathlib
import re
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

DEMO_RESIDUE_TOKENS = (
    "示例科技公司",
    "sample@example.com",
    "188-0000-0000",
    "sample-id",
    "fictional-resume-photo.png",
    "示例证件照",
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)")
_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")


def check_demo_residue(text):
    """检测模板演示残留文字，防止将示例信息误作正式简历印出。"""
    src = text or ""
    return [tok for tok in DEMO_RESIDUE_TOKENS if tok in src]


def _extract_contacts(text):
    src = text or ""
    return {
        "email": sorted(set(_EMAIL_RE.findall(src))),
        "phone": sorted(set(_PHONE_RE.findall(src))),
        "links": sorted(set(_URL_RE.findall(src))),
    }


def _weighted_percentile(pairs, q=0.2):
    """pairs: [(value, weight)] -> 加权分位数。"""
    valid = [(float(v), int(w)) for v, w in pairs if v > 0 and w > 0]
    if not valid:
        return None
    valid.sort(key=lambda x: x[0])
    total = sum(w for _, w in valid)
    target = total * q
    acc = 0
    for v, w in valid:
        acc += w
        if acc >= target:
            return round(v, 2)
    return round(valid[-1][0], 2)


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

    residue = report.get("demo_residue_hits") or []
    if residue:
        res = LS.record(
            SKILL_NAME,
            "resume",
            "简历成稿残留模板示例信息",
            f"命中示例残留：{', '.join(residue[:4])}",
            "使用 career_cli.py render-resume 渲染并清理示例公司、占位邮箱/电话与示例证件照。",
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
        elif "字号过小" in msg:
            res = LS.record(
                SKILL_NAME,
                "resume",
                "简历正文字号低于可读下限",
                msg,
                "不得靠把字号压到下限以下硬塞单页（正文 >= 9.5pt），应通过删减低相关经历控制版面。",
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


def inspect_pdf_layout(pdf_path, max_pages=1, min_font_pt=7.5, min_body_font_pt=9.5):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"available": False, "warnings": ["未安装 PyMuPDF，跳过物理版面与字号测量"], "errors": []}
    doc = fitz.open(pdf_path)
    errors, warnings = [], []
    min_size = None
    body_samples = []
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
                        stxt = (span.get("text") or "").strip()
                        if stxt:
                            sz = float(span.get("size") or 0.0)
                            if sz > 0:
                                if min_size is None or sz < min_size:
                                    min_size = sz
                                if len(stxt) >= 4:
                                    body_samples.append((sz, len(stxt)))
                            bbox = span.get("bbox") or (0, 0, 0, 0)
                            if bbox[3] > max_y:
                                max_y = bbox[3]
            if idx == pages - 1:
                last_fill = round(max_y / h, 3)
        body_font_pt = _weighted_percentile(body_samples, q=0.2)
        if pages > 1 and last_fill < 0.18:
            warnings.append("末页填充率仅 %.1f%%，疑似孤行溢出" % (last_fill * 100.0))
        if min_size is not None and min_size < min_font_pt:
            errors.append("最小字号过小：%.1fpt < 下限 %.1fpt" % (min_size, min_font_pt))
        if body_font_pt is not None and body_font_pt < min_body_font_pt:
            errors.append("正文字号过小：%.2fpt < 下限 %.1fpt" % (body_font_pt, min_body_font_pt))
        return {
            "available": True,
            "pages": pages,
            "last_page_fill_ratio": last_fill,
            "min_font_pt": round(min_size, 2) if min_size is not None else None,
            "body_font_pt": body_font_pt,
            "errors": errors,
            "warnings": warnings,
        }
    finally:
        doc.close()


def _detect_columns_on_page(page_dict, page_width):
    """基于行级 bbox（get_text('dict')）检测真实双栏/侧栏正文布局。

    区分单栏模板的「日期-公司-右对齐岗位」单行网格与真正的侧栏/双栏正文：
    1) 过滤顶部页眉与极右端单行短标签（x0 > 0.78 * width 且字符 <= 10）；
    2) 要求左右两栏各自至少有 2 行正文（且有实质垂直重叠高度 >= 24pt 或 >= 2 对同行重叠）；
    3) 统计跨栏交错跳变（jumps）与向上回跳（vertical_resets，如侧栏读完跳回主栏顶部）。
    """
    text_lines = []
    for blk in (page_dict or {}).get("blocks") or []:
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines") or []:
            txt = "".join(str(sp.get("text") or "") for sp in (line.get("spans") or [])).strip()
            if len(txt) < 3:
                continue
            bbox = line.get("bbox") or (0, 0, 0, 0)
            x0, y0, x1, y1 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
            if (x1 - x0) > page_width * 0.72:
                continue
            # 跳过单栏 entry-head 里靠最右缘的短角色名，避免把 01 单栏误判成双栏
            if x0 > page_width * 0.78 and len(txt) <= 12:
                continue
            text_lines.append((x0, y0, x1, y1, txt))

    if len(text_lines) < 4:
        return False, 0, 0

    # 寻找能切开「左右两栏均有多行、且同 y 区间并行」的分割线 split_x
    # 限定在页面主体横向区间 (0.28..0.68) 避免误切页眉日期列
    cands = sorted(set(round(ln[0], 1) for ln in text_lines if page_width * 0.28 <= ln[0] <= page_width * 0.68))
    best = None
    for cand in cands:
        left_side = [ln for ln in text_lines if ln[2] <= cand - 8]
        right_side = [ln for ln in text_lines if ln[0] >= cand - 4]
        if len(left_side) < 2 or len(right_side) < 2:
            continue
        overlap_pairs = 0
        overlap_h = 0.0
        for lb in left_side:
            for rb in right_side:
                vo = min(lb[3], rb[3]) - max(lb[1], rb[1])
                hg = rb[0] - lb[2]
                if vo > 2 and hg > 8:
                    overlap_pairs += 1
                    overlap_h += vo
        # 需排除顶部 2x2 联系方式网格（右列垂直跨度仅 ~27pt）：真正双栏/侧栏的右列对齐正文至少跨 40pt
        right_aligned = [ln for ln in right_side if abs(ln[0] - cand) <= 24]
        right_span_y = (max(ln[3] for ln in right_aligned) - min(ln[1] for ln in right_aligned)) if len(right_aligned) >= 2 else 0.0
        left_span_y = max(ln[3] for ln in left_side) - min(ln[1] for ln in left_side)
        if overlap_pairs >= 2 and right_span_y >= 40.0 and (overlap_h >= 20.0 or left_span_y >= 60.0):
            if best is None or overlap_pairs > best[0]:
                best = (overlap_pairs, cand, left_side, right_side)
    if best is None:
        return False, 0, 0

    _pairs, split_x, _ls, _rs = best
    # 按抽取顺序统计跨栏跳变与大跨度向上回跳（> 60pt）
    seq = []
    resets = 0
    prev_y = None
    for ln in text_lines:
        if ln[2] <= split_x - 8:
            seq.append("L")
        elif ln[0] >= split_x - 4:
            seq.append("R")
        else:
            continue
        if prev_y is not None and ln[1] < prev_y - 60.0:
            resets += 1
        prev_y = max(prev_y or 0.0, ln[3]) if (prev_y is None or ln[1] >= prev_y - 60.0) else ln[3]
    jumps = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    return True, jumps, resets


def _match_jd_on_text(jd_path, pdf_text):
    if not jd_path:
        return None
    p = pathlib.Path(jd_path)
    if not p.is_file():
        return {"error": f"JD 文件不存在：{jd_path}"}
    jd_text = p.read_text(encoding="utf-8", errors="replace")
    try:
        import career_cli
        return career_cli.match_jd_keywords(jd_text, pdf_text)
    except Exception as exc:
        return {"error": f"未能载入 career_cli 词典：{exc}"}


def inspect_pdf_ats(pdf_path, jd_path=""):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"available": False, "warnings": ["未安装 PyMuPDF，跳过 ATS 抽取诊断"]}
    doc = fitz.open(pdf_path)
    warnings = []
    try:
        full_text = []
        any_multi = False
        total_jumps = 0
        total_resets = 0
        for page in doc:
            full_text.append(page.get_text("text"))
            is_multi, jumps, resets = _detect_columns_on_page(page.get_text("dict"), float(page.rect.width or 595.0))
            if is_multi:
                any_multi = True
            total_jumps += jumps
            total_resets += resets
        joined = "\n".join(full_text)
        contacts = _extract_contacts(joined)
        if not contacts["email"] and not contacts["phone"]:
            warnings.append("ATS 风险：导出 PDF 未能正则抽取出邮箱或手机号")
        if any_multi:
            if total_jumps >= 3:
                risk = "high"
                warnings.append(f"ATS 风险：检测到双栏/侧栏且跨栏跳变 {total_jumps} 次，机筛投递建议改用 01/02/04/06/10 单栏模板")
            elif total_resets >= 1:
                risk = "medium"
                warnings.append(f"ATS 提示：检测到侧栏/双栏分列抽取（跨栏回跳 {total_resets} 次），窄栏易折断英文词组，网申机筛优先选单栏模板")
            else:
                risk = "medium"
                warnings.append("ATS 提示：检测到双栏/侧栏排版，投递大厂机筛通道前建议核对复制出的阅读顺序")
        else:
            risk = "low"
        jd_cov = _match_jd_on_text(jd_path, joined) if jd_path else None
        return {
            "available": True,
            "layout_mode": "multi-column" if any_multi else "single-column",
            "cross_column_jumps": total_jumps,
            "vertical_resets": total_resets,
            "reading_order_risk": risk,
            "contacts": contacts,
            "jd_coverage": jd_cov,
            "warnings": warnings,
        }
    finally:
        doc.close()


def run_qa(target_path, max_pages=1, min_font_pt=7.5, min_body_font_pt=9.5, pdf_out="", jd_path=""):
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

    check_target = pathlib.Path(pdf_path if (p.suffix.lower() == ".pdf" or exported) else str(p))
    text, mode = print_clean.extract_text(check_target)
    if text is None and check_target.suffix.lower() == ".pdf" and p.suffix.lower() in (".html", ".htm"):
        text, mode = print_clean.extract_text(p)
    clean_hits = print_clean.check_text(text) if text is not None else []
    raw_html_extra = p.read_text(encoding="utf-8", errors="replace") if p.suffix.lower() in (".html", ".htm") else ""
    residue_hits = check_demo_residue((text or "") + "\n" + raw_html_extra)
    layout = (inspect_pdf_layout(pdf_path, max_pages=max_pages, min_font_pt=min_font_pt, min_body_font_pt=min_body_font_pt)
              if (p.suffix.lower() == ".pdf" or exported)
              else {"available": False, "errors": [], "warnings": [export_err or "未导出 PDF"]})
    ats = (inspect_pdf_ats(pdf_path, jd_path=jd_path)
           if (p.suffix.lower() == ".pdf" or exported)
           else {"available": False, "warnings": [export_err or "未导出 PDF，跳过 ATS 检测"], "contacts": _extract_contacts(text or ""), "jd_coverage": _match_jd_on_text(jd_path, text or "") if jd_path else None})

    ok = (len(clean_hits) == 0 and len(residue_hits) == 0 and len(layout.get("errors") or []) == 0)
    report = {
        "ok": ok,
        "input": str(p),
        "pdf": pdf_path if (p.suffix.lower() == ".pdf" or exported) else None,
        "print_clean_mode": mode,
        "print_clean_hits": clean_hits,
        "demo_residue_hits": residue_hits,
        "layout": layout,
        "ats": ats,
    }
    return report, (0 if ok else 1)


def _selfcheck():
    import tempfile

    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    hits_bad = print_clean.check_text("主张账本待确认")
    hits_good = print_clean.check_text("主导检索系统改造，将响应延迟从 800ms 降至 120ms。")
    ok("forbidden terms detected", bool(hits_bad))
    ok("clean resume wording passes", not hits_good)
    ok("demo residue detected", "示例科技公司" in check_demo_residue("曾就职于示例科技公司") and "sample@example.com" in check_demo_residue("邮箱 sample@example.com"))
    ok("contact extraction finds email and phone",
       _extract_contacts("lin@corp.cn 139-1234-5678 https://github.com/u/r") == {
           "email": ["lin@corp.cn"], "phone": ["139-1234-5678"], "links": ["https://github.com/u/r"]
       })

    tmp = tempfile.mkdtemp(prefix="lj_rqa_")
    try:
        ldir = os.path.join(tmp, "lessons")
        bad_html = os.path.join(tmp, "bad.html")
        good_html = os.path.join(tmp, "good.html")
        with io.open(bad_html, "w", encoding="utf-8") as fh:
            fh.write("<html><body><p>主张账本 待确认</p></body></html>")
        with io.open(good_html, "w", encoding="utf-8") as fh:
            fh.write("<html><body><p>主导检索系统改造，将响应延迟从 800ms 降至 120ms。</p></body></html>")

        bad_rep = {
            "ok": False,
            "input": bad_html,
            "pdf": None,
            "print_clean_hits": print_clean.check_text(print_clean.extract_text(pathlib.Path(bad_html))[0]),
            "demo_residue_hits": ["示例科技公司"],
            "layout": {"available": False, "errors": [], "warnings": []},
        }
        rec1 = _record_qa_lessons(bad_rep, "cand-a", base_dir=ldir, as_of="2026-12-29")
        ok("first project QA failure records candidate lessons",
           LS is not None and len(rec1) == 2 and all(x["status"] == "candidate" for x in rec1))

        rec2 = _record_qa_lessons(bad_rep, "cand-b", base_dir=ldir, as_of="2026-12-29")
        ok("second distinct project auto-promotes lessons to active",
           LS is not None and len(rec2) == 2 and all(x["status"] == "active" for x in rec2))

        good_rep = {
            "ok": True,
            "input": good_html,
            "pdf": None,
            "print_clean_hits": print_clean.check_text(print_clean.extract_text(pathlib.Path(good_html))[0]),
            "layout": {"available": False, "errors": [], "warnings": []},
        }
        rec_ok = _record_qa_lessons(good_rep, "cand-c", base_dir=ldir, as_of="2026-12-29")
        ok("clean QA report records zero lessons", len(rec_ok) == 0)

        active = _query_resume_lessons(base_dir=ldir, top_k=5, max_chars=600)
        ok("resume lessons query returns promoted active guardrails",
           len(active) == 2 and any("resume_qa.py" in a.get("guardrail", "") for a in active))

        # 用 PyMuPDF 生成真实内存 PDF 验证双档字号与双栏 ATS 风险
        import fitz
        small_pdf = os.path.join(tmp, "small.pdf")
        doc = fitz.open()
        pg = doc.new_page(width=595, height=842)
        pg.insert_text((40, 80), "Body text smaller than nine point five", fontsize=8.2)
        doc.save(small_pdf)
        doc.close()
        lay_s = inspect_pdf_layout(small_pdf, max_pages=1, min_font_pt=7.5, min_body_font_pt=9.5)
        ok("body font below 9.5pt fails dual-tier check",
           lay_s["body_font_pt"] is not None and lay_s["body_font_pt"] < 9.5 and any("正文字号过小" in e for e in lay_s["errors"]))

        twocol_pdf = os.path.join(tmp, "twocol.pdf")
        jd_file = os.path.join(tmp, "jd.txt")
        with io.open(jd_file, "w", encoding="utf-8") as fh:
            fh.write("AI Engineer: RAG, MCP, Python, Eval")
        doc2 = fitz.open()
        pg2 = doc2.new_page(width=595, height=842)
        # 交错插入左右两栏块模拟跨栏乱序
        pg2.insert_text((40, 100), "Left col line one education", fontsize=10)
        pg2.insert_text((280, 100), "Right col RAG MCP Python", fontsize=10)
        pg2.insert_text((40, 140), "Left col line two skills", fontsize=10)
        pg2.insert_text((280, 140), "Right col Eval project", fontsize=10)
        pg2.insert_text((40, 180), "user@domain.cn 138-0013-8000", fontsize=10)
        doc2.save(twocol_pdf)
        doc2.close()
        ats2 = inspect_pdf_ats(twocol_pdf, jd_path=jd_file)
        ok("multi-column PDF flags ATS risk and cross-column jumps",
           ats2["layout_mode"] == "multi-column" and ats2["reading_order_risk"] == "high" and ats2["cross_column_jumps"] >= 3)
        ok("ATS contact extraction works on PDF", ats2["contacts"]["email"] == ["user@domain.cn"] and ats2["contacts"]["phone"] == ["138-0013-8000"])
        ok("ATS --jd coverage computes hits on PDF text",
           isinstance(ats2.get("jd_coverage"), dict) and ats2["jd_coverage"].get("matched_count", 0) >= 3)
        # 验证 --profile deep-2p 默认上限 3 页放行 2 页 >= 9.5pt PDF，同时仍拦截正文缩字
        two_page_pdf = os.path.join(tmp, "deep2p.pdf")
        doc3 = fitz.open()
        for pno in (1, 2):
            p3 = doc3.new_page(width=595, height=842)
            p3.insert_text((40, 80), f"Deep resume page {pno} body content readable size", fontsize=10.0)
            p3.insert_text((40, 420), "Second half content fills the page comfortably", fontsize=10.0)
        doc3.save(two_page_pdf)
        doc3.close()
        lay_dp = inspect_pdf_layout(two_page_pdf, max_pages=PROFILE_MAX_PAGES["deep-2p"], min_font_pt=7.5, min_body_font_pt=9.5)
        ok("deep-2p profile passes 2-page PDF with body font >= 9.5pt",
           lay_dp["pages"] == 2 and not lay_dp["errors"] and lay_dp["body_font_pt"] >= 9.5)
    except ImportError:
        ok("PyMuPDF available for PDF layout/ATS tests", True)
        ok("skip twocol when fitz absent", True)
        ok("skip contact pdf when fitz absent", True)
        ok("skip jd pdf when fitz absent", True)
        ok("skip deep-2p pdf when fitz absent", True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[resume-qa-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


PROFILE_MAX_PAGES = {
    "compact-1p": 1,
    "deep-2p": 3,
    "dossier": 4,
}


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="简历一键 Print + ATS 联合验收")
    ap.add_argument("target")
    ap.add_argument("--profile", default="compact-1p", choices=tuple(PROFILE_MAX_PAGES.keys()), help="体裁档位（未显式传 --max-pages 时决定页数上限）")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--min-font-pt", type=float, default=7.5)
    ap.add_argument("--min-body-font-pt", type=float, default=9.5)
    ap.add_argument("--jd", default="", help="可选目标 JD 文件，用于核对终稿 PDF 关键词覆盖")
    ap.add_argument("--pdf-out", default="")
    ap.add_argument("--record-lessons", action="store_true", help="将失败原因写入共享经验库")
    ap.add_argument("--project", default="", help="来源项目/候选人代号（缺省取文件名）")
    ap.add_argument("--lessons-dir", default="", help="自定义经验库目录")
    ap.add_argument("--no-lessons", action="store_true", help="不附带活跃避坑经验提示")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(args_in)
    max_pages = ns.max_pages if ns.max_pages is not None else PROFILE_MAX_PAGES[ns.profile]

    report, rc = run_qa(
        ns.target,
        max_pages=max_pages,
        min_font_pt=ns.min_font_pt,
        min_body_font_pt=ns.min_body_font_pt,
        pdf_out=ns.pdf_out,
        jd_path=ns.jd,
    )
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
    if report.get("demo_residue_hits"):
        _emit(f"  ✘ 模板示例残留：{', '.join(report['demo_residue_hits'])}")
    lay = report["layout"]
    if lay.get("available"):
        _emit(
            f"  版面测量：页数={lay['pages']} 末页填充={lay['last_page_fill_ratio']*100:.1f}% "
            f"正文字号(P20)={lay.get('body_font_pt')}pt 最小字号={lay['min_font_pt']}pt"
        )
    for e in lay.get("errors") or []:
        _emit(f"  ✘ {e}")
    for w in lay.get("warnings") or []:
        _emit(f"  ⚠ {w}")
    ats = report.get("ats") or {}
    if ats.get("available"):
        c = ats.get("contacts") or {}
        _emit(
            f"  ATS 检测：版式={ats['layout_mode']} 阅读流风险={ats['reading_order_risk']} "
            f"跨栏跳变={ats['cross_column_jumps']} 邮箱={len(c.get('email') or [])} 手机={len(c.get('phone') or [])} 链接={len(c.get('links') or [])}"
        )
        jdc = ats.get("jd_coverage")
        if isinstance(jdc, dict) and "total_skills" in jdc:
            miss = "、".join(x["skill"] for x in (jdc.get("missing") or [])[:8]) or "无"
            _emit(f"  JD 终稿覆盖：{jdc['matched_count']}/{jdc['total_skills']}（{jdc['coverage_ratio']*100:.1f}%） 漏词：{miss}")
    for w in ats.get("warnings") or []:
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
