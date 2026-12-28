#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""atoms_refresh.py — 零依赖内容级自动探活与安全续期引擎（2026-12-28）。

为什么不能只靠裸 HTTP 200 自动续期：
  · 政务/高校网站常返回「软 404」（HTTP 200 但正文是「页面不存在/已删除」或空壳跳转）；
  · 国内部分老旧政务网 https 握手失败（如 SSLV3_ALERT_HANDSHAKE_FAILURE），但同路径 http 原文完好；
  · 历史 PDF 样本（如工信部实践样本）没必要全量下载几 MB，Range bytes=0-1023 校验 `%PDF-` + 条件请求 304 即可；
  · 续期只更新 status / accessed_on / review_days / review_due / 必要备注，绝不碰 effect_quote、benchmark_note、
    material_file、material_entry、source_url，且落盘后立即跑 atoms_check.py，不通过自动回滚原文件。

用法:
  python lj-skills/scripts/atoms_refresh.py --line industry|proposal|efficiency|all [--as-of YYYY-MM-DD]
                                            [--due-within 14] [--include-needs-recheck] [--all-active]
                                            [--review-days auto|keep|90|365] [--dry-run] [--json]
  python lj-skills/scripts/atoms_refresh.py --selfcheck
"""

import argparse
import collections
import concurrent.futures
import datetime
import html as _html_mod
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
SUITE_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import lines_registry
import refcheck as RC

try:
    import auto_refresh as AR
except Exception:
    AR = None

REVIEW_DAYS_OK = (7, 31, 90, 365)
NO_EFFECT = "该样本未给量化效果"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 lj-skills-refresh/2.14.8"
)
STATIC_GOV_HOSTS = (
    "zjtx.miit.gov.cn",
    "ggzyzx.jl.gov.cn",
    "www.ggzyzx.jl.gov.cn",
    "ccgp-hubei.gov.cn",
    "www.ccgp-hubei.gov.cn",
    "sz.gov.cn",
    "www.sz.gov.cn",
    "jxj.beijing.gov.cn",
    "kfqgw.beijing.gov.cn",
    "ggzyfw.beijing.gov.cn",
    "eps.ctg.com.cn",
)
SOFT_404_MARKERS = (
    "页面不存在",
    "您访问的页面不存在",
    "信息已删除",
    "文章已删除",
    "该页面已失效",
    "404 not found",
    "file not found",
    "找不到该页面",
)
RETRY_CURL_MARKS = ("SSL", "EOF", "HANDSHAKE", "403", "429", "503", "urlopen", "RemoteDisconnected", "timed out")
TLS_FAIL_MARKS = ("SSL", "HANDSHAKE", "EOF", "CERTIFICATE", "curl_000", "protocol")
PROJ_CODE_RE = re.compile(r"\b([A-Z]{2,}[A-Za-z0-9]*\d{5,})\b")
TITLE_PREFIX_RE = re.compile(r"^(?:公告|原子)\s*[A-Za-z]\d+[：:]\s*")
TITLE_CODE_TAIL_RE = re.compile(r"[（(][A-Za-z0-9_-]{6,}[)）]\s*$")
TAG_RE = re.compile(r"<(?:script|style)[^>]*>.*?</(?:script|style)>|<[^>]+>", re.I | re.S)
FAIL_NOTE_RE = re.compile(r"\s*\[\d{4}-\d{2}-\d{2} 复访失败：[^\]]*\]")
RECOVER_NOTE_RE = re.compile(r"\s*\[\d{4}-\d{2}-\d{2} 复访恢复[^\]]*\]")
CONTENT_RANGE_TOTAL_RE = re.compile(r"/(\d+)\s*$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CHARSET_RE = re.compile(r"charset=[\"']?([a-zA-Z0-9_-]+)", re.I)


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


def _atomic_write_text(path, text):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _default_cache_path():
    env = (os.environ.get("LJ_LIVENESS_CACHE") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "liveness-cache.json")


def load_cache(path):
    if not path or not os.path.isfile(path):
        return {"schema": "liveness-cache-1", "entries": {}}
    try:
        with io.open(path, encoding="utf-8-sig", errors="replace") as fh:
            doc = json.load(fh)
        if isinstance(doc, dict) and isinstance(doc.get("entries"), dict):
            return doc
    except Exception:
        pass
    return {"schema": "liveness-cache-1", "entries": {}}


def save_cache(path, doc):
    if not path:
        return
    try:
        _atomic_write_text(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    except Exception:
        pass


def cache_is_fresh(entry, as_of_str, ttl_days):
    if not isinstance(entry, dict) or not entry.get("checked_on"):
        return False
    if not ISO_RE.match(str(entry["checked_on"])):
        return False
    try:
        d_chk = datetime.date.fromisoformat(entry["checked_on"])
        d_now = datetime.date.fromisoformat(as_of_str)
    except ValueError:
        return False
    return 0 <= (d_now - d_chk).days <= max(0, int(ttl_days))


def is_pdf_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.path.lower().endswith(".pdf")
    except Exception:
        return str(url or "").lower().endswith(".pdf")


def decode_html_bytes(raw_bytes, content_type=""):
    if not raw_bytes:
        return ""
    hint = ""
    m = CHARSET_RE.search(content_type or "")
    if m:
        hint = m.group(1).lower()
    if not hint:
        head = raw_bytes[:2048].decode("ascii", "ignore")
        m2 = CHARSET_RE.search(head)
        if m2:
            hint = m2.group(1).lower()
    if hint in ("gb2312", "gbk", "gb18030"):
        return raw_bytes.decode("gb18030", "replace")
    if hint in ("utf-8", "utf8"):
        return raw_bytes.decode("utf-8", "replace")
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("gb18030", "replace")


def html_to_plain(html_text):
    text = TAG_RE.sub(" ", html_text or "")
    text = _html_mod.unescape(text)
    return text


def verify_pdf_response(status, head_bytes, content_type="", content_range="", content_length=""):
    """校验 PDF Range/GET 响应：304 通过；200/206 必须为真实 %PDF- 文件头或无 HTML 伪装的 PDF 流。"""
    if status == 304:
        return True, {"kind": "pdf", "status": 304, "total_bytes": None, "reason": "304 Not Modified"}
    if status not in (200, 206):
        return False, {"kind": "pdf", "status": status, "reason": f"HTTP {status}"}
    data = head_bytes or b""
    if not data:
        return False, {"kind": "pdf", "status": status, "reason": "空响应体"}
    low_head = data[:256].lstrip().lower()
    if low_head.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
        return False, {"kind": "pdf", "status": status, "reason": "伪装 HTML 错误页而非 PDF"}
    ct = (content_type or "").lower()
    has_magic = data.lstrip()[:5] == b"%PDF-"
    if not has_magic and "application/pdf" not in ct:
        return False, {"kind": "pdf", "status": status, "reason": f"既非 %PDF- 头也非 application/pdf ({ct or 'unknown'})"}
    total = None
    m = CONTENT_RANGE_TOTAL_RE.search(content_range or "")
    if m:
        total = int(m.group(1))
    elif (content_length or "").strip().isdigit():
        total = int(content_length.strip())
    return True, {
        "kind": "pdf",
        "status": status,
        "total_bytes": total,
        "has_magic": has_magic,
        "reason": "PDF magic ok" if has_magic else "application/pdf ok",
    }


def _extract_html_anchors(atom):
    """提取用于内容级核验的正文锚点：量化引句核心子串 > 硬项目编号 > 清洗后的标题核心词。"""
    anchors = []
    eq = str(atom.get("effect_quote") or "").strip()
    if eq and eq != NO_EFFECT:
        cleaned = re.sub(r"^[「『\"'\s]+|[」』\"'\s。！？；;，,]+$", "", eq)
        parts = [p.strip() for p in re.split(r"[，,。；;、\s]+", cleaned) if len(RC.norm(p)) >= 4]
        if len(RC.norm(cleaned)) >= 4:
            anchors.append(("quote", cleaned))
        for p in parts:
            if len(RC.norm(p)) >= 6:
                anchors.append(("quote_part", p))
        # 数字+单位短锚点（如 4985000.00元 / 33.87万元 / 12个月）
        for m in re.findall(r"\d+(?:\.\d+)?\s*(?:万元|亿元|元|个月|个场景|个|%|％)", eq):
            if len(RC.norm(m)) >= 4:
                anchors.append(("quote_num", m))

    title = str(atom.get("title") or "").strip()
    for code in PROJ_CODE_RE.findall(title):
        anchors.append(("proj_code", code))
    core = TITLE_PREFIX_RE.sub("", title)
    core = TITLE_CODE_TAIL_RE.sub("", core).strip()
    if len(RC.norm(core)) >= 8:
        anchors.append(("title", core))
        n_core = RC.norm(core)
        if len(n_core) >= 12:
            anchors.append(("title_prefix", n_core[:12]))
    return anchors


def verify_html_content(html_text, atom, require_anchor=False):
    """检验 HTML 非空、非软 404，并比对引句/项目编号/标题锚点。"""
    raw = html_text or ""
    if len(raw.encode("utf-8", "ignore")) < 800:
        # 短页极可能是跳转空壳或错误页；除非带强锚点否则拒绝
        plain_short = html_to_plain(raw)
        low_short = plain_short.lower()
        if any(m in low_short for m in SOFT_404_MARKERS):
            return False, None, "软 404 页面"
        if not require_anchor:
            return False, None, f"页面过短 ({len(raw)} chars)"
    plain = html_to_plain(raw)
    low = plain.lower()
    if len(RC.norm(plain)) < 250 and any(m in low for m in SOFT_404_MARKERS):
        return False, None, "软 404 页面"
    # 标题区命中软 404 直接拦截
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    if title_m:
        t_low = _html_mod.unescape(title_m.group(1)).lower()
        if any(m in t_low for m in SOFT_404_MARKERS) or re.match(r"^\s*404\b", t_low):
            return False, None, f"标题命中软 404 ({t_low.strip()[:30]})"

    norm_body = RC.norm(plain)
    norm_body_nocomma = norm_body.replace(",", "").replace("，", "")
    for kind, anc in _extract_html_anchors(atom):
        na = RC.norm(anc)
        if not na:
            continue
        if na in norm_body or na.replace(",", "").replace("，", "") in norm_body_nocomma:
            return True, f"{kind}:{anc[:24]}", "anchor_hit"
    if require_anchor:
        return False, None, "http_fallback 未命中正文锚点"
    return False, None, "未命中引句/项目号/标题锚点"


def _find_curl():
    return shutil.which("curl.exe") or shutil.which("curl")


def _http_fetch_urllib(url, is_pdf=False, etag="", last_modified="", timeout=18):
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if is_pdf:
        headers["Range"] = "bytes=0-1023"
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(url, headers=headers)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(2048 if is_pdf else 1_500_000)
            hdr = {k.lower(): v for k, v in resp.headers.items()}
            return {
                "ok": True,
                "status": int(getattr(resp, "status", 200)),
                "body": raw,
                "headers": hdr,
                "client": "urllib",
                "err": "",
            }
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            hdr = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            return {"ok": True, "status": 304, "body": b"", "headers": hdr, "client": "urllib", "err": ""}
        return {
            "ok": False,
            "status": int(exc.code),
            "body": b"",
            "headers": {},
            "client": "urllib",
            "err": f"HTTP {exc.code}",
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "body": b"",
            "headers": {},
            "client": "urllib",
            "err": f"{type(exc).__name__}: {str(exc)[:120]}",
        }


def _http_fetch_curl(url, is_pdf=False, etag="", last_modified="", timeout=20):
    curl = _find_curl()
    if not curl:
        return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "curl", "err": "curl 不可用"}
    cmd = [
        curl, "-sSL", "--max-time", str(max(10, int(timeout))),
        "-A", UA,
        "-D", "-",
        "-w", "\n__LJ_HTTP__:%{http_code}__",
    ]
    if is_pdf:
        cmd += ["-r", "0-1023"]
    if etag:
        cmd += ["-H", f"If-None-Match: {etag}"]
    if last_modified:
        cmd += ["-H", f"If-Modified-Since: {last_modified}"]
    cmd.append(url)
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=int(timeout) + 8)
    except Exception as exc:
        return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "curl", "err": f"curl_exc: {exc}"}
    out = proc.stdout or b""
    marker = b"\n__LJ_HTTP__:"
    pos = out.rfind(marker)
    if pos == -1:
        return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "curl", "err": "curl_000: 无状态码"}
    tail = out[pos + len(marker):].decode("ascii", "replace").replace("__", "").strip()
    code = int(tail) if tail.isdigit() else 0
    payload = out[:pos]
    if code == 0:
        err_s = (proc.stderr or b"").decode("utf-8", "replace").strip()[:100]
        return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "curl", "err": f"curl_000: {err_s or '连接失败'}"}
    # 按最后一段 HTTP 响应头分离 body（兼容重定向）
    hdr_sep = payload.rfind(b"\r\n\r\n")
    sep_len = 4
    if hdr_sep == -1:
        hdr_sep = payload.rfind(b"\n\n")
        sep_len = 2
    headers = {}
    body = payload
    if hdr_sep != -1 and payload.startswith(b"HTTP/"):
        hdr_block = payload[:hdr_sep]
        last_http = hdr_block.rfind(b"HTTP/")
        if last_http != -1:
            hdr_block = hdr_block[last_http:]
        for line in hdr_block.decode("iso-8859-1", "replace").splitlines()[1:]:
            if ":" in line:
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
        body = payload[hdr_sep + sep_len:]
    if is_pdf and len(body) > 4096:
        body = body[:4096]
    return {
        "ok": code in (200, 206, 304),
        "status": code,
        "body": body,
        "headers": headers,
        "client": "curl",
        "err": "" if code in (200, 206, 304) else f"HTTP {code}",
    }


def fetch_url_once(url, is_pdf=False, etag="", last_modified="", timeout=18, allow_http_fallback=True):
    """返回 (fetch_dict, transport)。按 urllib -> curl -> http_fallback 顺序探测。"""
    res = _http_fetch_urllib(url, is_pdf=is_pdf, etag=etag, last_modified=last_modified, timeout=timeout)
    if res["ok"] and res["status"] in (200, 206, 304):
        return res, "urllib"

    err_all = res["err"]
    need_curl = any(m.lower() in err_all.lower() for m in RETRY_CURL_MARKS) or res["status"] in (0, 403, 429, 503)
    if need_curl:
        c_res = _http_fetch_curl(url, is_pdf=is_pdf, etag=etag, last_modified=last_modified, timeout=timeout)
        if c_res["ok"] and c_res["status"] in (200, 206, 304):
            return c_res, "curl"
        err_all = f"{err_all} | {c_res['err']}"

    if allow_http_fallback and url.startswith("https://") and any(m.lower() in err_all.lower() for m in TLS_FAIL_MARKS):
        http_url = "http://" + url[len("https://"):]
        h_res = _http_fetch_urllib(http_url, is_pdf=is_pdf, etag=etag, last_modified=last_modified, timeout=timeout)
        if h_res["ok"] and h_res["status"] in (200, 206, 304):
            return h_res, "http_fallback"
        h_curl = _http_fetch_curl(http_url, is_pdf=is_pdf, etag=etag, last_modified=last_modified, timeout=timeout)
        if h_curl["ok"] and h_curl["status"] in (200, 206, 304):
            return h_curl, "http_fallback"
        err_all = f"{err_all} | http_fallback:{h_res['err']}"

    res["err"] = err_all
    return res, "failed"


def choose_review_days(atom, policy="auto"):
    """决定本次复核通过后的 review_days，返回值严格落在 REVIEW_DAYS_OK 内。"""
    cur = atom.get("review_days")
    cur_ok = cur if (isinstance(cur, int) and cur in REVIEW_DAYS_OK) else 90
    if policy == "keep":
        return cur_ok
    if policy in ("90", "365"):
        return int(policy)
    # policy == "auto"
    url = str(atom.get("source_url") or "")
    host = urllib.parse.urlparse(url).netloc.lower()
    src_type = str(atom.get("source_type") or "")
    if is_pdf_url(url) and (host.endswith(".gov.cn") or host in STATIC_GOV_HOSTS):
        return 365
    if host in STATIC_GOV_HOSTS and any(k in src_type for k in ("官方", "公告", "政府", "公开", "采购", "文件")):
        return 365
    if host in STATIC_GOV_HOSTS and str(atom.get("type") or "") in ("data", "policy", "case"):
        return 365
    return cur_ok


def should_select_atom(atom, as_of_str, due_within=14, include_needs_recheck=False, all_active=False):
    st = str(atom.get("status") or "").strip().lower()
    if st == "retired":
        return False
    url = str(atom.get("source_url") or "").strip()
    if not url.startswith(("http://", "https://")):
        return False
    if st == "needs_recheck":
        return bool(include_needs_recheck)
    if st != "active":
        return False
    if all_active:
        return True
    due = str(atom.get("review_due") or "").strip()
    if not ISO_RE.match(due):
        return False
    d_due = datetime.date.fromisoformat(due)
    d_now = datetime.date.fromisoformat(as_of_str)
    return (d_due - d_now).days <= int(due_within)


def _apply_refresh_result(atom, ok, transport, detail, as_of_str, policy="auto"):
    """按零篡改铁律更新原子状态与复核日期；返回 True 表示发生实质字段变更。"""
    changed = False
    if ok:
        new_days = choose_review_days(atom, policy=policy)
        new_due = (datetime.date.fromisoformat(as_of_str) + datetime.timedelta(days=new_days)).isoformat()
        old_status = atom.get("status")
        for k, v in (("status", "active"), ("accessed_on", as_of_str), ("review_days", new_days), ("review_due", new_due)):
            if atom.get(k) != v:
                atom[k] = v
                changed = True
        note = str(atom.get("note") or "")
        if old_status == "needs_recheck" or FAIL_NOTE_RE.search(note):
            note_clean = FAIL_NOTE_RE.sub("", note)
            note_clean = RECOVER_NOTE_RE.sub("", note_clean).strip()
            rec_tag = f"[{as_of_str} 复访恢复（{transport}，{detail}）]"
            new_note = f"{note_clean} {rec_tag}".strip() if note_clean else rec_tag
            if new_note != note:
                atom["note"] = new_note
                changed = True
    else:
        if atom.get("status") != "needs_recheck":
            atom["status"] = "needs_recheck"
            changed = True
        note = str(atom.get("note") or "")
        fail_tag = f"[{as_of_str} 复访失败：{detail}]"
        if fail_tag not in note:
            note_clean = FAIL_NOTE_RE.sub("", note).strip()
            atom["note"] = f"{note_clean} {fail_tag}".strip() if note_clean else fail_tag
            changed = True
    return changed


def _verify_atom_against_fetch(atom, fetch_res, transport):
    """返回 (ok, detail)。http_fallback 必须严格命中正文锚点。"""
    if not fetch_res.get("ok"):
        return False, fetch_res.get("err") or "fetch failed"
    url = str(atom.get("source_url") or "")
    hdr = fetch_res.get("headers") or {}
    if is_pdf_url(url):
        ok_pdf, meta = verify_pdf_response(
            fetch_res["status"],
            fetch_res.get("body") or b"",
            content_type=hdr.get("content-type", ""),
            content_range=hdr.get("content-range", ""),
            content_length=hdr.get("content-length", ""),
        )
        if not ok_pdf:
            return False, meta.get("reason") or "pdf check failed"
        tb = meta.get("total_bytes")
        return True, f"pdf_{meta['status']}" + (f"_{tb}B" if tb else "")
    if fetch_res["status"] == 304 and transport != "http_fallback":
        return True, "304_not_modified"
    html_text = decode_html_bytes(fetch_res.get("body") or b"", hdr.get("content-type", ""))
    ok_html, anchor, reason = verify_html_content(
        html_text, atom, require_anchor=(transport == "http_fallback")
    )
    if not ok_html:
        return False, reason
    return True, f"{anchor}"


def _is_host_transport_error(fres):
    """判定是否属于主机级不可达/网关故障（超时、502/503/504、连接断开），用于触发单域名熔断。"""
    if fres.get("ok"):
        return False
    st = int(fres.get("status") or 0)
    if st in (502, 503, 504):
        return True
    err = str(fres.get("err") or "").lower()
    return any(tok in err for tok in ("timed out", "timeout", "curl_000", "remotedisconnected", "connection refused", "connection reset", "name or service not known", "http 502", "http 503", "http 504"))


def _host_in_backoff(down_hosts, host, as_of_str, backoff_days):
    if not host or backoff_days <= 0 or not isinstance(down_hosts, dict):
        return False, None
    rec = down_hosts.get(host)
    if not isinstance(rec, dict) or not rec.get("failed_on"):
        return False, None
    try:
        d_fail = datetime.date.fromisoformat(str(rec["failed_on"])[:10])
        d_now = datetime.date.fromisoformat(as_of_str)
    except ValueError:
        return False, None
    age = (d_now - d_fail).days
    if 0 <= age < int(backoff_days):
        return True, rec
    return False, None


def refresh_atom_file(
    atoms_path,
    skill_dir,
    as_of_str,
    due_within=14,
    include_needs_recheck=False,
    all_active=False,
    review_policy="auto",
    dry_run=False,
    allow_http_fallback=True,
    workers=6,
    per_host=2,
    timeout=18,
    cache_path="",
    cache_ttl_days=7,
    run_gate_check=True,
    fetcher=None,
    line_name="",
    overlay_mode=False,
    overlay_path="",
    host_fail_threshold=2,
    host_backoff_days=7,
    force_hosts=False,
):
    """刷新单个 JSONL 原子文件。overlay_mode=True 时绝不改动原 JSONL，仅写入 atoms-overlay.json。"""
    with io.open(atoms_path, encoding="utf-8") as fh:
        orig_text = fh.read()
    rows = [json.loads(ln) for ln in orig_text.splitlines() if ln.strip()]

    ov_doc = None
    if overlay_mode and AR is not None:
        ov_doc = AR.load_overlay(overlay_path or None)

    selected = []
    for idx, r in enumerate(rows):
        check_row = AR.merge_atom_with_overlay(line_name, r, ov_doc) if (ov_doc is not None and line_name) else r
        if should_select_atom(
            check_row, as_of_str, due_within=due_within,
            include_needs_recheck=include_needs_recheck, all_active=all_active,
        ):
            selected.append((idx, r))

    if not selected:
        return {
            "file": atoms_path,
            "total": len(rows),
            "selected": 0,
            "verified": 0,
            "failed": 0,
            "changed": 0,
            "overlay_mode": overlay_mode,
            "rolled_back": False,
            "gate_rc": 0,
            "samples_failed": [],
        }

    cache_doc = load_cache(cache_path) if cache_path else {"schema": "liveness-cache-1", "entries": {}}
    cache_entries = cache_doc.setdefault("entries", {})
    down_hosts = cache_doc.setdefault("down_hosts", {})
    uniq_urls = sorted({r["source_url"] for _i, r in selected})
    use_fetch = fetcher or (
        lambda u, pdf, et, lm: fetch_url_once(
            u, is_pdf=pdf, etag=et, last_modified=lm,
            timeout=timeout, allow_http_fallback=allow_http_fallback,
        )
    )

    host_sems = collections.defaultdict(lambda: threading.Semaphore(max(1, int(per_host))))
    host_lock = threading.Lock()
    host_fail_counts = collections.Counter()
    host_tripped = {}
    url_results = {}
    url_transports = {}

    def _job(url):
        pdf = is_pdf_url(url)
        cent = cache_entries.get(url) or {}
        if fetcher is None and cache_is_fresh(cent, as_of_str, cache_ttl_days) and cent.get("pdf_ok"):
            return url, {
                "ok": True, "status": 304, "body": b"",
                "headers": {}, "client": "cache", "err": "",
            }, "cache"
        host = urllib.parse.urlparse(url).netloc.lower()
        with host_lock:
            if host in host_tripped:
                return url, {
                    "ok": False, "status": 0, "body": b"", "headers": {},
                    "client": "circuit", "err": f"host_circuit_open:{host} ({host_tripped[host]})",
                }, "host_circuit_open"
        if not force_hosts:
            in_bo, bo_rec = _host_in_backoff(down_hosts, host, as_of_str, host_backoff_days)
            if in_bo:
                return url, {
                    "ok": False, "status": 0, "body": b"", "headers": {},
                    "client": "backoff", "err": f"host_backoff_skip:{host} (failed_on={bo_rec.get('failed_on')})",
                }, "host_backoff"
        with host_sems[host]:
            with host_lock:
                if host in host_tripped:
                    return url, {
                        "ok": False, "status": 0, "body": b"", "headers": {},
                        "client": "circuit", "err": f"host_circuit_open:{host} ({host_tripped[host]})",
                    }, "host_circuit_open"
            fres, trans = use_fetch(url, pdf, cent.get("etag", ""), cent.get("last_modified", ""))
            with host_lock:
                if fres.get("ok"):
                    host_fail_counts[host] = 0
                    down_hosts.pop(host, None)
                elif _is_host_transport_error(fres):
                    host_fail_counts[host] += 1
                    if host_fail_threshold > 0 and host_fail_counts[host] >= int(host_fail_threshold):
                        reason = str(fres.get("err") or "transport_error")[:80]
                        host_tripped[host] = reason
                        down_hosts[host] = {"failed_on": as_of_str, "reason": reason}
            return url, fres, trans

    max_w = max(1, min(12, int(workers or 6), len(uniq_urls)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as pool:
        for url, fres, trans in pool.map(_job, uniq_urls):
            url_results[url] = fres
            url_transports[url] = trans
            if fres.get("ok") and trans != "cache":
                hdr = fres.get("headers") or {}
                pdf_ok = False
                if is_pdf_url(url):
                    pdf_ok, _m = verify_pdf_response(
                        fres["status"], fres.get("body") or b"",
                        hdr.get("content-type", ""), hdr.get("content-range", ""), hdr.get("content-length", ""),
                    )
                cache_entries[url] = {
                    "checked_on": as_of_str,
                    "status": fres["status"],
                    "transport": trans,
                    "etag": hdr.get("etag", ""),
                    "last_modified": hdr.get("last-modified", ""),
                    "pdf_ok": pdf_ok,
                }

    verified = 0
    failed = 0
    changed = 0
    transports = collections.Counter()
    samples_failed = []
    overlay_updates = {}

    for idx, r in selected:
        url = r["source_url"]
        fres = url_results[url]
        trans = url_transports[url]
        ok, detail = _verify_atom_against_fetch(r, fres, trans)
        if ok:
            verified += 1
            transports[trans] += 1
        else:
            failed += 1
            if len(samples_failed) < 20:
                samples_failed.append({"id": r.get("id"), "url": url, "reason": detail})
        work_row = dict(r) if overlay_mode else r
        if _apply_refresh_result(work_row, ok, trans, detail, as_of_str, policy=review_policy):
            changed += 1
            if overlay_mode:
                overlay_updates[str(r.get("id") or "")] = {
                    "status": work_row.get("status"),
                    "accessed_on": work_row.get("accessed_on"),
                    "review_days": work_row.get("review_days"),
                    "review_due": work_row.get("review_due"),
                    "note": work_row.get("note", ""),
                    "overlay_transport": trans,
                    "checked_at": as_of_str,
                }

    rolled_back = False
    gate_rc = 0
    if not dry_run and overlay_mode:
        if AR is not None and overlay_updates and line_name:
            ov_doc = AR.load_overlay(overlay_path or None)
            ov_lines = ov_doc.setdefault("lines", {})
            line_map = ov_lines.setdefault(line_name, {})
            line_map.update(overlay_updates)
            AR.save_overlay(ov_doc, path=overlay_path or None)
    elif not dry_run and changed > 0:
        new_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
        _atomic_write_text(atoms_path, new_text)
        if run_gate_check:
            chk_script = os.path.join(_HERE, "atoms_check.py")
            proc = subprocess.run(
                [sys.executable, chk_script, "--skill-dir", skill_dir],
                cwd=SUITE_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )
            gate_rc = proc.returncode
            if gate_rc != 0:
                _atomic_write_text(atoms_path, orig_text)
                rolled_back = True

    if not dry_run and cache_path and fetcher is None:
        save_cache(cache_path, cache_doc)

    return {
        "file": atoms_path,
        "total": len(rows),
        "selected": len(selected),
        "unique_urls": len(uniq_urls),
        "verified": verified,
        "failed": failed,
        "changed": changed,
        "overlay_mode": overlay_mode,
        "transports": dict(transports),
        "rolled_back": rolled_back,
        "gate_rc": gate_rc,
        "samples_failed": samples_failed,
    }


def merge_overlay_into_file(atoms_path, skill_dir, line_name, overlay_path="", run_gate_check=True):
    """作者发版工具：把运行态 atoms-overlay.json 安全合回源码仓 JSONL 并过 atoms_check.py。"""
    if AR is None:
        return {"ok": False, "error": "缺少 auto_refresh.py"}
    ov_doc = AR.load_overlay(overlay_path or None)
    line_map = (ov_doc.get("lines") or {}).get(line_name) or {}
    if not line_map:
        return {"ok": True, "merged": 0, "rolled_back": False, "gate_rc": 0}
    with io.open(atoms_path, encoding="utf-8") as fh:
        orig_text = fh.read()
    rows = [json.loads(ln) for ln in orig_text.splitlines() if ln.strip()]
    merged = 0
    for i, r in enumerate(rows):
        after = AR.merge_atom_with_overlay(line_name, r, ov_doc)
        if after.get("overlay_applied"):
            after.pop("overlay_applied", None)
            after.pop("overlay_transport", None)
            after.pop("checked_at", None)
            if after != r:
                rows[i] = after
                merged += 1
    if merged == 0:
        return {"ok": True, "merged": 0, "rolled_back": False, "gate_rc": 0}
    new_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    _atomic_write_text(atoms_path, new_text)
    gate_rc = 0
    rolled_back = False
    if run_gate_check:
        chk_script = os.path.join(_HERE, "atoms_check.py")
        proc = subprocess.run(
            [sys.executable, chk_script, "--skill-dir", skill_dir],
            cwd=SUITE_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        gate_rc = proc.returncode
        if gate_rc != 0:
            _atomic_write_text(atoms_path, orig_text)
            rolled_back = True
    return {"ok": not rolled_back, "merged": merged, "rolled_back": rolled_back, "gate_rc": gate_rc}


def _selfcheck():
    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    # 1. PDF Range 校验：合法 %PDF- 通过
    p_ok, p_meta = verify_pdf_response(206, b"%PDF-1.7\n...", "application/pdf", "bytes 0-1023/123456", "")
    ok("pdf valid %PDF- passes with total_bytes", p_ok and p_meta["total_bytes"] == 123456)
    # 2. 伪装 HTML 的 200 拦截
    p_bad, _ = verify_pdf_response(200, b"<!DOCTYPE html><html>404</html>", "text/html", "", "")
    ok("fake HTML 200 rejected as PDF", not p_bad)
    # 3. 304 Not Modified 通过
    p_304, _ = verify_pdf_response(304, b"", "", "", "")
    ok("pdf 304 conditional cache accepted", p_304)
    # 4. 软 404 拦截
    atom_b = {
        "id": "jl-b01",
        "title": "公告 B1：高质量发展-双一流任务-2026年光学工程建设项目（JLSZC20260069801）",
        "effect_quote": "中标金额：4985000.00元",
        "type": "data",
        "source_type": "官方政府采购公告",
        "source_url": "https://www.ggzyzx.jl.gov.cn/jyxx/zfcg/zbggzfcg/202609/t20260924_3672477.html",
        "review_days": 31,
    }
    s_ok, _, s_reason = verify_html_content("<html><title>404 Not Found</title><body>页面不存在</body></html>", atom_b)
    ok("soft 404 page rejected", not s_ok and "404" in s_reason)
    # 5. HTML 量化引句命中
    long_html = "<html><body>" + ("公告正文" * 200) + "<p>中标金额：4985000.00元</p></body></html>"
    h_ok, h_anc, _ = verify_html_content(long_html, atom_b, require_anchor=True)
    ok("html quote anchor matched", h_ok and h_anc.startswith("quote"))
    # 6. 项目编号锚点命中
    code_html = "<html><body>" + ("政务公告内容" * 200) + "<p>项目编号 JLSZC20260069801</p></body></html>"
    c_ok, c_anc, _ = verify_html_content(code_html, atom_b, require_anchor=True)
    ok("html project code anchor matched", c_ok and c_anc.startswith("proj_code"))
    # 7. http_fallback 未命中锚点时必须拒绝
    miss_html = "<html><body>" + ("无关导航页内容" * 200) + "</body></html>"
    m_ok, _, _ = verify_html_content(miss_html, atom_b, require_anchor=True)
    ok("http_fallback rejects page without content anchor", not m_ok)
    # 8. choose_review_days("auto") 对静态公文/PDF 返回 365，对动态商业工具保持原值
    pdf_atom = {
        "source_url": "https://zjtx.miit.gov.cn/hy/sample.pdf",
        "source_type": "官方",
        "type": "data",
        "review_days": 31,
    }
    dyn_atom = {
        "source_url": "https://open.bigmodel.cn/pricing",
        "source_type": "官方（厂商定价）",
        "type": "data",
        "review_days": 7,
    }
    ok("auto review_days sets 365 for static gov pdf/notices and keeps dynamic",
       choose_review_days(pdf_atom, "auto") == 365
       and choose_review_days(atom_b, "auto") == 365
       and choose_review_days(dyn_atom, "auto") == 7)
    # 9. retired 条目绝对跳过
    ret_atom = dict(atom_b, status="retired", review_due="2026-10-14")
    ok("retired atom skipped even with include_needs_recheck",
       not should_select_atom(ret_atom, "2026-12-28", due_within=365, include_needs_recheck=True))
    # 10. 缓存 TTL 判定
    ok("cache freshness respects TTL",
       cache_is_fresh({"checked_on": "2026-12-25"}, "2026-12-28", 7)
       and not cache_is_fresh({"checked_on": "2026-12-01"}, "2026-12-28", 7))
    # 11. 离线模拟 JSONL 续期 + 降级备注 + 绝不篡改受保护字段
    tmp = tempfile.mkdtemp(prefix="lj_ar_")
    try:
        fp = os.path.join(tmp, "atoms.jsonl")
        rec_ok = dict(atom_b, status="needs_recheck", accessed_on="2026-10-06", review_due="2026-11-06",
                      note="原备注 [2026-12-28 复访失败：TLS 失败]")
        rec_bad = dict(pdf_atom, id="zjtx-z01", status="active", accessed_on="2026-10-05", review_due="2026-11-05")
        rec_ret = dict(dyn_atom, id="wfai-z01", status="retired", accessed_on="2026-10-07", review_due="2026-10-14")
        orig = "\n".join(json.dumps(x, ensure_ascii=False) for x in (rec_ok, rec_bad, rec_ret)) + "\n"
        _atomic_write_text(fp, orig)

        def fake_fetch(url, is_pdf, _et, _lm):
            if "ggzyzx.jl.gov.cn" in url:
                return {"ok": True, "status": 200, "body": long_html.encode("utf-8"),
                        "headers": {"content-type": "text/html"}, "client": "urllib", "err": ""}, "http_fallback"
            return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "urllib", "err": "HTTP 404"}, "failed"

        res = refresh_atom_file(
            fp, tmp, "2026-12-28", due_within=14, include_needs_recheck=True,
            review_policy="auto", run_gate_check=False, fetcher=fake_fetch,
        )
        after = [json.loads(l) for l in io.open(fp, encoding="utf-8") if l.strip()]
        ok("offline refresh updates ok->active(365d), bad->needs_recheck, skips retired",
           res["selected"] == 2 and res["verified"] == 1 and res["failed"] == 1
           and after[0]["status"] == "active" and after[0]["review_days"] == 365
           and after[0]["review_due"] == "2027-12-28" and "复访恢复" in after[0]["note"]
           and after[0]["effect_quote"] == atom_b["effect_quote"]
           and after[1]["status"] == "needs_recheck" and "复访失败" in after[1]["note"]
           and after[2]["status"] == "retired")

        # 12. 编码探测（GB18030 / UTF-8）
        gb_bytes = "<html><meta charset=gb2312><body>中标金额：4985000.00元</body></html>".encode("gb18030")
        ok("gb2312/gb18030 html decoded cleanly", "中标金额" in decode_html_bytes(gb_bytes))

        # 13. 模拟门禁失败自动回滚：用不存在的 skill_dir 触发 atoms_check.py rc != 0
        _atomic_write_text(fp, orig)
        res_rb = refresh_atom_file(
            fp, os.path.join(tmp, "nonexistent-skill"), "2026-12-28", due_within=14,
            include_needs_recheck=True, review_policy="auto", run_gate_check=True, fetcher=fake_fetch,
        )
        ok("gate failure automatically rolls back atoms file",
           res_rb["rolled_back"] is True and res_rb["gate_rc"] != 0
           and io.open(fp, encoding="utf-8").read() == orig)

        # 14. --overlay 模式绝不改动静态 JSONL，结果只写入 overlay.json
        ov_fp = os.path.join(tmp, "atoms-overlay.json")
        res_ov = refresh_atom_file(
            fp, tmp, "2026-12-28", due_within=14, include_needs_recheck=True,
            review_policy="auto", run_gate_check=False, fetcher=fake_fetch,
            line_name="proposal", overlay_mode=True, overlay_path=ov_fp,
        )
        ov_after = AR.load_overlay(ov_fp) if AR is not None else {}
        ok("overlay mode leaves static jsonl untouched and writes overlay",
           AR is not None and res_ov["changed"] == 2
           and io.open(fp, encoding="utf-8").read() == orig
           and (ov_after.get("lines") or {}).get("proposal", {}).get("jl-b01", {}).get("status") == "active")

        # 15. --merge-overlay 将叠加层安全合回 JSONL（不带临时 overlay_transport/checked_at 字段）
        m_res = merge_overlay_into_file(fp, tmp, "proposal", overlay_path=ov_fp, run_gate_check=False)
        merged_rows = [json.loads(l) for l in io.open(fp, encoding="utf-8") if l.strip()]
        ok("merge_overlay applies verified updates and strips runtime metadata",
           m_res["ok"] is True and m_res["merged"] == 2
           and merged_rows[0]["status"] == "active"
           and merged_rows[0]["review_due"] == "2027-12-28"
           and "overlay_transport" not in merged_rows[0]
           and merged_rows[1]["status"] == "needs_recheck"
           and merged_rows[2]["status"] == "retired")

        # 16. 主机熔断：连续 2 次超时后第 3 条直接短路为 host_circuit_open，不再发起请求
        cb_fp = os.path.join(tmp, "cb.jsonl")
        cb_cache = os.path.join(tmp, "cb-cache.json")
        cb_rows = [
            dict(atom_b, id=f"jl-t0{i}", status="active", accessed_on="2026-10-01",
                 review_due="2026-11-01", source_url=f"http://down.example.gov.cn/n{i}.html")
            for i in range(1, 4)
        ]
        _atomic_write_text(cb_fp, "\n".join(json.dumps(x, ensure_ascii=False) for x in cb_rows) + "\n")
        cb_calls = [0]

        def _timeout_fetch(_u, _p, _e, _l):
            cb_calls[0] += 1
            return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "urllib", "err": "TimeoutError: timed out"}, "failed"

        cb_res = refresh_atom_file(
            cb_fp, tmp, "2026-12-28", due_within=14, per_host=1, workers=1,
            cache_path=cb_cache, run_gate_check=False, fetcher=_timeout_fetch,
            host_fail_threshold=2, host_backoff_days=7,
        )
        ok("host circuit breaker trips after threshold and short-circuits remaining URLs",
           cb_calls[0] == 2 and cb_res["failed"] == 3
           and any("host_circuit_open" in s["reason"] for s in cb_res["samples_failed"]))

        # 17. 退避窗口内跳过 down_hosts，满 7 天后自动恢复探测
        bo_calls = [0]

        def _probe_fetch(_u, _p, _e, _l):
            bo_calls[0] += 1
            return {"ok": False, "status": 0, "body": b"", "headers": {}, "client": "urllib", "err": "HTTP 502"}, "failed"

        # 注入 down_hosts 缓存后当日再跑：0 次外发
        _atomic_write_text(cb_cache, json.dumps({
            "schema": "liveness-cache-1",
            "entries": {},
            "down_hosts": {"down.example.gov.cn": {"failed_on": "2026-12-28", "reason": "timed out"}},
        }))
        bo_res = refresh_atom_file(
            cb_fp, tmp, "2026-12-29", due_within=14, include_needs_recheck=True,
            per_host=1, workers=1, cache_path=cb_cache, run_gate_check=False, fetcher=_probe_fetch,
            host_fail_threshold=2, host_backoff_days=7,
        )
        bo_after = refresh_atom_file(
            cb_fp, tmp, "2027-01-05", due_within=14, include_needs_recheck=True,
            per_host=1, workers=1, cache_path=cb_cache, run_gate_check=False, fetcher=_probe_fetch,
            host_fail_threshold=2, host_backoff_days=7,
        )
        ok("down_hosts backoff skips within window and resumes after expiry",
           bo_calls[0] == 2
           and all("host_backoff_skip" in s["reason"] for s in bo_res["samples_failed"])
           and bo_after["failed"] == 3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[atoms-refresh-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="零依赖内容级原子探活与安全续期引擎")
    ap.add_argument("--line", default="all", choices=("industry", "proposal", "efficiency", "all"))
    ap.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--due-within", type=int, default=14)
    ap.add_argument("--include-needs-recheck", action="store_true")
    ap.add_argument("--all-active", action="store_true")
    ap.add_argument("--review-days", default="auto", choices=("auto", "keep", "90", "365"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-http-fallback", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--per-host", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=18)
    ap.add_argument("--cache", default=_default_cache_path())
    ap.add_argument("--cache-ttl-days", type=int, default=7)
    ap.add_argument("--host-fail-threshold", type=int, default=2, help="单域名连续超时/502 达此数即本轮熔断")
    ap.add_argument("--host-backoff-days", type=int, default=7, help="故障域名退避天数（期内跳过后台重试）")
    ap.add_argument("--force-hosts", action="store_true", help="忽略 down_hosts 退避强制重探")
    ap.add_argument("--overlay", action="store_true", help="仅写入运行态 atoms-overlay.json，不改动静态 JSONL")
    ap.add_argument("--overlay-path", default="", help="自定义 overlay 文件路径")
    ap.add_argument("--merge-overlay", action="store_true", help="将 atoms-overlay.json 合并回源码仓 JSONL")
    ap.add_argument("--release-lock-task", default="", help="后台运行结束时释放 auto_refresh 锁")
    ap.add_argument("--report", default="")
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(args_in)

    if not ISO_RE.match(ns.as_of):
        _emit(f"BAD-ARG --as-of 须为 YYYY-MM-DD：{ns.as_of}")
        return 2

    reg = lines_registry.load_lines(_HERE)["lines"]
    target_lines = ["industry", "proposal", "efficiency"] if ns.line == "all" else [ns.line]
    rc_exit = 0
    try:
        if ns.merge_overlay:
            merge_results = []
            for ln in target_lines:
                entry = reg.get(ln) or {}
                sk_dir = os.path.join(SUITE_ROOT, entry.get("skill_dir", ""))
                for rel in entry.get("atoms_rel") or []:
                    ap_file = os.path.join(sk_dir, rel.replace("/", os.sep))
                    if not os.path.isfile(ap_file):
                        continue
                    mr = merge_overlay_into_file(
                        ap_file, entry["skill_dir"], ln,
                        overlay_path=ns.overlay_path, run_gate_check=not ns.dry_run,
                    )
                    mr["line"] = ln
                    mr["file"] = ap_file
                    merge_results.append(mr)
                    if not mr.get("ok"):
                        rc_exit = 1
            if ns.json:
                _emit(json.dumps({"merged": merge_results}, ensure_ascii=False, indent=2))
            else:
                for mr in merge_results:
                    _emit(f"MERGE line={mr['line']} merged={mr.get('merged', 0)} rolled_back={mr.get('rolled_back')} gate_rc={mr.get('gate_rc')}")
            return rc_exit

        summaries = []
        any_rollback = False
        for ln in target_lines:
            entry = reg.get(ln) or {}
            sk_dir = os.path.join(SUITE_ROOT, entry.get("skill_dir", ""))
            for rel in entry.get("atoms_rel") or []:
                ap_file = os.path.join(sk_dir, rel.replace("/", os.sep))
                if not os.path.isfile(ap_file):
                    continue
                s = refresh_atom_file(
                    ap_file,
                    entry["skill_dir"],
                    ns.as_of,
                    due_within=ns.due_within,
                    include_needs_recheck=ns.include_needs_recheck,
                    all_active=ns.all_active,
                    review_policy=ns.review_days,
                    dry_run=ns.dry_run,
                    allow_http_fallback=not ns.no_http_fallback,
                    workers=ns.workers,
                    per_host=ns.per_host,
                    timeout=ns.timeout,
                    cache_path=ns.cache,
                    cache_ttl_days=ns.cache_ttl_days,
                    run_gate_check=not ns.dry_run,
                    line_name=ln,
                    overlay_mode=ns.overlay,
                    overlay_path=ns.overlay_path,
                    host_fail_threshold=ns.host_fail_threshold,
                    host_backoff_days=ns.host_backoff_days,
                    force_hosts=ns.force_hosts,
                )
                s["line"] = ln
                summaries.append(s)
                if s.get("rolled_back"):
                    any_rollback = True

        if ns.report:
            lines_out = [f"原子自动探活与续期报告（as_of={ns.as_of}, policy={ns.review_days}, dry_run={ns.dry_run}, overlay={ns.overlay}）", ""]
            for s in summaries:
                lines_out.append(
                    f"[{s['line']}] {os.path.basename(s['file'])}: selected={s['selected']} "
                    f"verified={s['verified']} failed={s['failed']} changed={s['changed']} "
                    f"transports={s.get('transports', {})} rolled_back={s['rolled_back']}"
                )
                for sf in s.get("samples_failed") or []:
                    lines_out.append(f"  - {sf['id']} | {sf['reason']} | {sf['url']}")
            _atomic_write_text(ns.report, "\n".join(lines_out) + "\n")

        if ns.json:
            _emit(json.dumps({"as_of": ns.as_of, "dry_run": ns.dry_run, "overlay": ns.overlay, "results": summaries}, ensure_ascii=False, indent=2))
        else:
            for s in summaries:
                _emit(
                    f"REFRESH line={s['line']} file={os.path.basename(s['file'])} "
                    f"selected={s['selected']} urls={s.get('unique_urls', 0)} "
                    f"verified={s['verified']} failed={s['failed']} changed={s['changed']} "
                    f"overlay={s.get('overlay_mode', False)} "
                    f"transports={json.dumps(s.get('transports', {}), ensure_ascii=False)} "
                    f"rolled_back={s['rolled_back']} gate_rc={s['gate_rc']}"
                )
                for sf in s.get("samples_failed") or []:
                    _emit(f"  ⚠ {sf['id']}: {sf['reason']} ({sf['url']})")
        rc_exit = 1 if any_rollback else 0
        return rc_exit
    except Exception:
        rc_exit = 1
        raise
    finally:
        if ns.release_lock_task and AR is not None:
            try:
                AR.release_lock(ns.release_lock_task, rc=rc_exit)
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
