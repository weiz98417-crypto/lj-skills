#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""grounding.py — 落地铁证：把原子层的引句一路回指到「当初真抓下来的那份页面存档」。

为什么这把闸要在包里（以前它住在 lj-proposal-skill-workspace/_atoms_ground.py，交付出去的安装里没有）：
lj-skills/scripts/atoms_check.py 只能保证 原子 → 素材层 逐字一致；素材层自己说的还是不是页面原文，
它查不到 —— 素材层就是它眼里的原文。少了这一把，「蒸馏」和「转述」就分不开：2026-10-07 那轮扩量
一次进了 30 + 54 条，全靠抓取存档才分清哪些句子真有页面原话撑着。

三把闸的顺序（不能省，也不能只看条数）：
  1. atoms_check.py   —— 缺字段 / 编号形状 / 逐字回指到素材层 / 能不能当行业基准 / 空层
  2. 本文件           —— 素材层的引句逐字回指到抓取存档（落地铁证）
  3. link_liveness.py —— 条目里的出处链接今天还打得开

判法不在本文件里另写一份：逐字比对、剥排版、编码兜底、素材条目定位全在 refcheck.py（与
atoms_check 共用同一份）。本文件只负责「把原文取出来」与怎么报告。

用法:
  python lj-skills/scripts/grounding.py --skill proposal
  python lj-skills/scripts/grounding.py --skill efficiency [--since 2026-10-07] [--report 文件]
  python lj-skills/scripts/grounding.py --skill industry --atoms <别处的.jsonl> --archive <目录>
退出码: 0 全部落地 / 1 有引句在任何存档里都找不到 / 2 没有存档可对照（不猜，直接出声）
        3 只审了局部（--since 缩小了范围）却不承认 —— 局部审计不是全层绿
"""

import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))          # …/lj-skills/scripts
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import refcheck as RC                          # 判据共用一份，载不到就大声失败
import lines_registry                          # 线表也只有一份契约校验
from pathutil import safe_relpath              # 报告路径只是给人看的，跨盘时不许把结论一起弄崩

SUITE = os.path.dirname(os.path.dirname(_HERE))               # 套件根（lj-skills 的上一级）


def _rel(p):
    return os.path.join(*[seg for seg in str(p).replace("\\", "/").split("/") if seg])


# 三条线各有哪些原子层/素材层/抓取存档、默认报告落在哪，读 lj-skills/scripts/lines.json 那一份总表：
# atoms_check 与 link_liveness 原先各抄一份（kb_dir_rel、LINE_DEFAULTS、这份 SKILLS），三处互相
# 引用同一条线却分别漂过。契约校验只有 lines_registry.py 一份实现；总表不满足就大声失败。
# 总表里没有 ground 段的线（career）不在这把闸的适用范围内，它的逐字回指由自己的 gate.py atoms 管。
def _load_ground_lines():
    registry = lines_registry.load_lines(_HERE)
    out = {}
    for name, entry in registry["lines"].items():
        ground = entry.get("ground")
        if not ground:
            continue
        out[name] = {
            "atoms": _rel(ground["atoms"]),
            "material": _rel(ground["material"]),
            "archives": [_rel(a) for a in ground["archives"]],
            "report": _rel(ground["report"]),
        }
    return out


SKILLS = _load_ground_lines()

# 只有自称「页面原文/量化效果/口径读数」的那几行才算引句。素材层里 依据 / 能否当行业基准 /
# 对应场景 这些行是本层作者自己的话（里面用『』是为了给出「这句能撑住什么说法」的示例），
# 拿去对照存档必然全 miss —— 那会把工具的免责句当成假阳性。
QUOTE_RE = re.compile(u"[\\u300c\\u300e\\u3010]([^\\u300d\\u300f\\u3011]{4,}?)[\\u300d\\u300f\\u3011]")
PAGE_LINE_RE = re.compile(
    u"^-\\s*(?:[^：:]{0,20}(?:量化效果|效果读数|口径原文|单价读数|公告原文|页面原文|程序事实))"
    u"|^-\\s*[^：:]{0,20}[：:][^：:]{0,20}逐字回指")


def quoted_spans(entry_text):
    out = []
    for ln in (entry_text or u"").splitlines():
        if not PAGE_LINE_RE.search(ln):
            continue
        for m in QUOTE_RE.finditer(ln):
            span = m.group(1).strip()
            if span and span not in out:
                out.append(span)
    return out


def load_rows(path):
    rows = []
    for line in RC.read_any(path).splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def file_token_hits(entry_text, corpus):
    """无引句条目的兜底：条目里那些硬标识符（公告文号/项目编号）只要出现在任一存档里，
    就说明这一页确实被存过 —— 无引句条目本来也只声称「这一页存在」。"""
    ids = sorted({x for x in re.findall(r"[A-Za-z][A-Za-z0-9]{5,}|\d{4,}", entry_text or u"")
                  if len(x) >= 7})
    for token in ids[:40]:
        nt = RC.norm(RC.strip_markup(token))
        if len(nt) < 7:
            continue
        for name, blob in corpus:
            if nt in blob:
                return name
    return None


def user_archive_dir(skill):
    """用户级可复现本地存档目录（不进 Git / 交付包，遵守 ADR 0002）。"""
    env = (os.environ.get("LJ_GROUNDING_DIR") or "").strip()
    root = os.path.abspath(env) if env else os.path.join(os.path.expanduser("~"), ".lj-skills", "grounding-archives")
    return os.path.join(root, skill)


def default_report_path(skill, conf):
    cand = os.path.join(SUITE, conf["report"])
    if os.path.isdir(os.path.dirname(cand)):
        return cand
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "reports", os.path.basename(conf["report"]))


def _pdf_bytes_to_text(raw_bytes):
    """用 PyMuPDF 从内存 PDF 字节提取逐页文本并插入 【PAGE N】 标记（契合 refcheck 剥离规则）。"""
    try:
        import fitz
    except ImportError:
        return None, "missing_pymupdf"
    doc = fitz.open(stream=raw_bytes, filetype="pdf")
    try:
        parts = []
        for idx, page in enumerate(doc, 1):
            parts.append(u"【PAGE %d】\n%s" % (idx, page.get_text("text") or u""))
        return u"\n".join(parts), None
    except Exception as exc:
        return None, str(exc)
    finally:
        doc.close()


def _archive_filename_for_url(url, is_pdf):
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    if is_pdf:
        base = urllib.parse.unquote(urllib.parse.urlparse(url).path.split("/")[-1])
        stem = re.sub(r"\.pdf$", "", base, flags=re.I)
        stem = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip() or digest
        return f"{stem}.txt"
    return f"{digest}.html"


def hydrate_archives(skill, atoms_path, dest_dir, workers=6, per_host=2, timeout=18,
                     force=False, host_fail_threshold=2):
    """按需抓取该线 active 原子的 source_url 到用户级本地存档目录（PDF 抽纯文本，HTML 存 UTF-8）。"""
    import atoms_refresh as ARF
    rows = load_rows(atoms_path)
    active_urls = sorted({
        str(r.get("source_url") or "").strip()
        for r in rows
        if str(r.get("status") or "").strip().lower() == "active"
        and str(r.get("source_url") or "").strip().startswith(("http://", "https://"))
    })
    os.makedirs(dest_dir, exist_ok=True)
    man_path = os.path.join(dest_dir, "manifest.json")
    manifest = {}
    if os.path.isfile(man_path):
        try:
            manifest = json.load(io.open(man_path, encoding="utf-8", errors="replace"))
        except Exception:
            manifest = {}
    entries_map = manifest.setdefault("urls", {})

    pending = []
    skipped = 0
    for u in active_urls:
        pdf = ARF.is_pdf_url(u)
        fn = _archive_filename_for_url(u, pdf)
        fp = os.path.join(dest_dir, fn)
        if not force and os.path.isfile(fp) and os.path.getsize(fp) > 200:
            skipped += 1
        else:
            pending.append((u, pdf, fn, fp))

    host_sems = collections.defaultdict(lambda: threading.Semaphore(max(1, int(per_host))))
    host_lock = threading.Lock()
    host_fails = collections.Counter()
    host_tripped = {}
    fetched = 0
    failed = []
    today = time.strftime("%Y-%m-%d")

    def _job(item):
        u, pdf, fn, fp = item
        host = urllib.parse.urlparse(u).netloc.lower()
        with host_sems[host]:
            with host_lock:
                if host in host_tripped:
                    return u, False, fn, f"host_circuit_open:{host}", ""
            # Hydrate 需要完整 PDF 字节来抽文本，不能只抓 1KB Range
            fres, trans = ARF.fetch_url_once(u, is_pdf=False, timeout=timeout, allow_http_fallback=True)
            if not fres.get("ok"):
                with host_lock:
                    if ARF._is_host_transport_error(fres):
                        host_fails[host] += 1
                        if host_fail_threshold > 0 and host_fails[host] >= int(host_fail_threshold):
                            host_tripped[host] = str(fres.get("err") or "transport_error")[:60]
                return u, False, fn, str(fres.get("err") or "fetch_failed"), trans
            raw = fres.get("body") or b""
            if pdf:
                # 兜底：若 urllib 截断或大 PDF > 1.5MB，改用完整下载
                if len(raw) >= 1_500_000:
                    try:
                        req = urllib.request.Request(u, headers={"User-Agent": ARF.UA})
                        with urllib.request.urlopen(req, timeout=max(30, int(timeout))) as resp:
                            raw = resp.read()
                    except Exception:
                        pass
                txt, perr = _pdf_bytes_to_text(raw)
                if perr or not txt:
                    return u, False, fn, f"pdf_extract_failed:{perr}", trans
                text_out = txt
            else:
                hdr = fres.get("headers") or {}
                text_out = ARF.decode_html_bytes(raw, hdr.get("content-type", ""))
                if len(text_out.encode("utf-8", "ignore")) < 200:
                    return u, False, fn, f"empty_html:{len(text_out)}chars", trans
            with host_lock:
                host_fails[host] = 0
            tmp_fp = fp + ".tmp"
            with io.open(tmp_fp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text_out)
            os.replace(tmp_fp, fp)
            sha = hashlib.sha256(text_out.encode("utf-8")).hexdigest()[:16]
            return u, True, fn, sha, trans

    if pending:
        max_w = max(1, min(12, int(workers or 6), len(pending)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as pool:
            for u, ok, fn, info, trans in pool.map(_job, pending):
                if ok:
                    fetched += 1
                    entries_map[u] = {"file": fn, "fetched_on": today, "transport": trans, "sha256_16": info}
                else:
                    failed.append({"url": u, "reason": info, "transport": trans})

    manifest["skill"] = skill
    manifest["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with io.open(man_path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    os.replace(man_path + ".tmp", man_path)
    return {
        "skill": skill,
        "dest": dest_dir,
        "total_active_urls": len(active_urls),
        "skipped_existing": skipped,
        "fetched": fetched,
        "failed": len(failed),
        "samples_failed": failed[:15],
    }


def run(args):
    conf = SKILLS[args.skill]
    atoms_path = args.atoms or os.path.join(SUITE, conf["atoms"])
    material_path = args.material or os.path.join(SUITE, conf["material"])
    if args.archives:
        archive_dirs = [os.path.abspath(d) for d in args.archives]
    else:
        archive_dirs = [os.path.join(SUITE, d) for d in conf["archives"]]
        udir = user_archive_dir(args.skill)
        if os.path.isdir(udir):
            archive_dirs.append(udir)
    report = args.report or default_report_path(args.skill, conf)
    os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)

    if not os.path.isfile(atoms_path):
        sys.stdout.write("NO-ATOMS %s\n" % atoms_path.encode("ascii", "replace").decode())
        return 2
    if args.hydrate:
        import urllib.request as _ur  # noqa: F401
        hres = hydrate_archives(
            args.skill, atoms_path, user_archive_dir(args.skill),
            workers=args.workers, per_host=args.per_host, timeout=args.timeout,
            force=args.force_hydrate,
        )
        sys.stdout.write(
            "HYDRATE skill=%s urls=%d fetched=%d skipped=%d failed=%d dest=%s\n"
            % (hres["skill"], hres["total_active_urls"], hres["fetched"],
               hres["skipped_existing"], hres["failed"],
               hres["dest"].encode("ascii", "replace").decode())
        )
        for sf in hres["samples_failed"][:10]:
            sys.stdout.write("  FAIL %s | %s\n" % (sf["reason"], sf["url"]))
        return 0 if hres["fetched"] + hres["skipped_existing"] > 0 else 2

    rows = load_rows(atoms_path)
    material_text = RC.read_any(material_path)
    corpus = []
    for d in archive_dirs:
        corpus.extend(item for item in RC.archive_corpus(d) if item[0].lower() != "manifest.json")

    retired_skipped = 0
    recheck_skipped = 0
    scoped_rows = []
    for r in rows:
        if args.active_only:
            st = str(r.get("status") or "").strip().lower()
            if st == "retired":
                retired_skipped += 1
                continue
            if st == "needs_recheck":
                recheck_skipped += 1
                continue
        scoped_rows.append(r)

    targets = [r for r in scoped_rows if (r.get("accessed_on") or "") >= args.since]
    lines = [u"原子层落地铁证（引句 → 抓取存档）",
             u"档位：%s" % args.skill,
             u"原子总数：%d；active_only=%s（跳过 retired=%d / needs_recheck=%d）；本次审计范围 accessed_on >= %s：%d 条"
             % (len(rows), str(args.active_only).lower(), retired_skipped, recheck_skipped, args.since, len(targets)),
             u"存档目录：%s" % u"、".join(archive_dirs),
             u"存档文件数：%d" % len(corpus),
             u""]
    partial = args.since != "0000-01-01"
    if partial:
        lines.append(u"⚠ 局部审计（只覆盖 accessed_on >= %s 的 %d/%d 条）—— 这不是全层绿"
                     % (args.since, len(targets), len(rows)))
        lines.append(u"  要拿全层结论请去掉 --since 重跑，或明确用 --allow-partial 承认这是局部。")

    if not targets:
        # 一条都没进范围就报「0 miss」是最省事的假绿灯：--since 打错一天（或打在明天）时
        # 整层都没被审，退出码却是 0。这一格必须出声。
        lines.append(u"✘ 本次范围内一条原子都没有（--since %s，全层 %d 条）—— "
                     u"审了 0 条不等于全过" % (args.since, len(rows)))
        io.open(report, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")
        sys.stdout.write("EMPTY-SCOPE skill=%s targets=0 rows=%d since=%s\n"
                         % (args.skill, len(rows), args.since))
        return 3

    if not corpus:
        lines.append(u"✘ 没有存档可对照 —— 这一层的引句只回指到素材层，没回指到页面原文。"
                     u"不许把它当成已通过。")
        lines.append(u"  抓取存档按设计只在工作区、不随包分发（三条线合计 44.59 MiB 第三方页面）。"
                     u"你自己抓回来的页面用 --archive <目录> 喂进来，可重复给；"
                     u"见 lj-skills/docs/adr/0002。")
        io.open(report, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")
        sys.stdout.write("NO-ARCHIVE skill=%s corpus=0 report=%s\n"
                         % (args.skill, safe_relpath(report, SUITE)
                            .encode("ascii", "replace").decode()))
        return 2

    hits, misses, notes = 0, [], []
    for row in targets:
        entry, _anchor = RC.material_entry(material_text, row.get("material_entry") or u"")
        eq0 = (row.get("effect_quote") or u"").strip()
        if entry is None:
            if not eq0 or RC.is_sentinel(eq0):
                misses.append((row.get("id") or u"?",
                               u"（素材层里定位不到这一条，且它没有可核的效果句：%s）"
                               % row.get("material_entry"), u"-"))
                continue
            entry = u"「" + eq0 + u"」"
            notes.append(u"· %s：素材条目按 '### ' 定位不到（C 节形状），改按该条自己的效果句核存档"
                         % row.get("id"))
        spans = quoted_spans(entry)
        if eq0 and not RC.is_sentinel(eq0) and eq0 not in spans:
            spans.append(eq0)
        if not spans:
            url = (row.get("source_url") or u"").strip()
            doc = url.split("/")[-1] if url else u""
            try:
                from urllib.parse import unquote
                doc = unquote(doc)
            except Exception:
                pass
            stem = re.sub(r"\.pdf$", u"", doc, flags=re.I)
            names = [n for n, _b in corpus]
            hitfile = [n for n in names if stem and (n == stem or n.startswith(stem) or stem in n)]
            if not hitfile:
                hitfile = [n for n in [file_token_hits(entry, corpus)] if n]
            if hitfile:
                hits += 1
                notes.append(u"· %s：无引句条目，按源文件在盘上核（%s）" % (row.get("id"), hitfile[0]))
            else:
                misses.append((row.get("id") or u"?", u"（本条无引句，且存档里找不到它的源文件/文号）",
                               u"-"))
            continue
        for span in spans:
            name, why = RC.ground(span, corpus)
            if name:
                hits += 1
            else:
                misses.append((row.get("id") or u"?", span[:80], why or u""))

    lines.append(u"逐句核下来：命中 %d 处，未落地 %d 处" % (hits, len(misses)))
    if notes:
        lines += [u""] + notes
    if misses:
        lines.append(u"")
        lines.append(u"未落地的引句（逐条点名）：")
        for aid, span, why in misses:
            lines.append(u"  ✘ %s｜%s" % (aid, span))
            if why:
                lines.append(u"      %s" % why)
    io.open(report, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")

    sys.stdout.write("GROUND skill=%s atoms=%d targets=%d unaudited=%d retired_skipped=%d recheck_skipped=%d "
                     "corpus=%d quotes_hit=%d misses=%d partial=%s\n"
                     % (args.skill, len(targets), len(targets), len(scoped_rows) - len(targets),
                        retired_skipped, recheck_skipped,
                        len(corpus), hits,
                        len(misses), str(partial).lower()))
    if misses:
        return 1
    if partial and not args.allow_partial:
        sys.stdout.write("PARTIAL-SCOPE audited=%d/%d unaudited=%d -> NOT a full-layer green "
                         "(rc=3); re-run without --since, or pass --allow-partial to accept\n"
                         % (len(targets), len(rows), len(rows) - len(targets)))
        return 3
    return 0


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--skill", required=True, choices=sorted(SKILLS))
    ap.add_argument("--since", default="0000-01-01",
                    help="只审计 accessed_on >= 这一天的原子。默认全层 —— "
                         "2026-10-07 那次默认值是当天，结果 305 条只审了 293 条、"
                         "246 条只审了 225 条，报告照样 0 miss，差点当成全层绿")
    ap.add_argument("--report", default=None)
    ap.add_argument("--atoms", default=None, help="换一份原子层 .jsonl（复核新素材/临时层时用）")
    ap.add_argument("--material", default=None, help="换一份素材层 .md")
    ap.add_argument("--archive", dest="archives", action="append", default=None,
                    help="自己喂给这把闸的抓取存档目录，可重复给（默认用本线登记的那几个）。"
                         "交付包里没有那些存档，使用者自己抓回来的页面就用这个入口喂进来")
    ap.add_argument("--allow-partial", dest="allow_partial", action="store_true",
                    help="承认局部审计（默认不承认）：局部审计不是全层绿，退出码给 3")
    ap.add_argument("--active-only", action="store_true",
                    help="仅核验 status=active 的现役条目（显式汇报跳过的 retired / needs_recheck 数量）")
    ap.add_argument("--hydrate", action="store_true",
                    help="按需拉取该线 active 原子的原文到用户级 ~/.lj-skills/grounding-archives/<skill>（不进 Git/交付包）")
    ap.add_argument("--force-hydrate", action="store_true", help="强制重抓已存在的本地存档")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--per-host", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=18)
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(run(args))


if __name__ == "__main__":
    main()
