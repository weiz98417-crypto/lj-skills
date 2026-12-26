#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""link_liveness.py — 回访原子层里的出处链接，把打不开的连同挂着它的原子 id 一起点名。

出处字段的唯一用途是让人和复核脚本能回访原文：链接死了没被发现，整层就带着假可核性。
这一把是扩量三把闸里的最后一把（前两条：`gate.py atoms` 核字段与逐字回指、落地铁证核引句与抓取存档）。

用法：
  python lj-skills/scripts/link_liveness.py --skill lj-industry-skill --report <out.txt>
  python lj-skills/scripts/link_liveness.py --atoms a.jsonl b.jsonl --report <out.txt> [--workers 4] [--timeout 22]
  python lj-skills/scripts/link_liveness.py --selfcheck

退出码：0 全部 2xx；1 有非 2xx、字段里混写了非链接内容、或豁免写法不合格；2 参数不对或没有链接可核。
stdout 只打 ASCII（这台机器控制台是 cp936，中文与 ✔ 会 UnicodeEncodeError），详情写 --report。

行内豁免走原子行自己的 `link_waived` 字段（`{"on": 复核日, "code": 状态码, "client": 用过哪几个客户端}`），
命中的链接不再回访、末行计入 waived。三道边界写死在这里：只有 status 为 needs_recheck / retired 的条目才配豁免、
三个子字段必须齐且 on 得是 ISO 日期、一条链接的每个持有原子都豁免才算豁免。理由写不进字段——它记在该条原子的
expire_if/note 里，报告会把 id 点出来让人去那一行读。豁免只让链接不重打，不让条目升回可核。

只读：本脚本不改 jsonl。死链的处置是**降级可核性而不是销毁证据**——按报告点名的 id 把 status
改 needs_recheck 并在 expire_if 里记回访失败日期；仍不通再转 retired。直接把整条原子删掉，
等于把"曾经有出处"这件事也删了。
"""
import argparse
import collections
import concurrent.futures as cf
import io
import json
import os
import re
import subprocess
import sys
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124 Safari/537.36")
CJK = re.compile(u"[\u4e00-\u9fff\uff00-\uffef\u3000-\u303f]")
# 哪条线的哪些 jsonl 里可能有 URL：读 lj-skills/scripts/lines.json 那一份总表（atoms_check 的
# kb_dir_rel/kb_prefix、grounding 的原子层路径、这里的路径原先是三处各抄一遍）。
# career 也在表里，但它那一层压根没有 URL 字段，所以它跑起来是 NO-URLS —— 那种情形由
# link_probe_note 说明「这一条线不适用」，而不是让人以为链接全死了。
def _load_line_defaults():
    _HERE = os.path.dirname(os.path.abspath(__file__))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import lines_registry                       # 契约校验只有那一份实现，不在这里重述一遍
    registry = lines_registry.load_lines(_HERE)
    defaults, notes = {}, {}
    for name, entry in registry["lines"].items():
        defaults[entry["skill_dir"]] = list(entry.get("atoms_rel") or [])
        if not entry.get("link_probe", True):
            notes[entry["skill_dir"]] = entry.get("link_probe_note") or u""
    return defaults, notes


LINE_DEFAULTS, LINE_NO_URL_NOTE = _load_line_defaults()
RETRY_MARKS = ("SSL", "urlopen error", "429", "503", "Bad Gateway", "TimedOut")
# 行内豁免：条目自己声明「这条出处已核实回访不通」，不是把 URL 从全局范围抹掉。
# 只有已经降级成 needs_recheck / retired 的条目才配豁免——还在有效期内的条目豁免等于自我洗白。
WAIVABLE_STATUS = (u"needs_recheck", u"retired")
WAIVE_KEYS = ("on", "code", "client")


def read_waive(doc):
    """返回 (合格豁免记录, 违规说明)。三个子字段必须齐、on 得是 ISO 日期、status 得在可豁免档里，
    多出来的子字段一律拒——豁免的边界写在代码里，不在数据里随手加。"""
    w = doc.get("link_waived")
    if w is None:
        return None, None
    if not isinstance(w, dict):
        return None, u"link_waived 不是对象（应为 {on, code, client}）"
    extra = sorted(k for k in w if k not in WAIVE_KEYS)
    if extra:
        return None, u"link_waived 有未知子字段 %s" % ascii(extra)
    missing = [k for k in WAIVE_KEYS if not str(w.get(k) or u"").strip()]
    if missing:
        return None, u"link_waived 缺字段 %s" % ascii(missing)
    st = (doc.get("status") or u"").strip()
    if st not in WAIVABLE_STATUS:
        return None, (u"条目 status=%s 不在 %s，说明它还在有效期内，不许豁免回访"
                      % (ascii(st), u"/".join(WAIVABLE_STATUS)))
    try:
        import datetime
        datetime.date.fromisoformat(str(w["on"]).strip())
    except Exception:
        return None, u"link_waived.on 不是 ISO 日期（收到 %s）" % ascii(str(w["on"])[:40])
    return w, None


def split_waived(urls, owners, waives):
    """只有当一条链接的每个持有原子都写了合格豁免，这条链接才不进回访；
    少一个持有者没豁免就得打——豁免属于条目，不属于链接。"""
    waived, probe = [], []
    for u in urls:
        holders = set(owners.get(u) or [])
        got = set(a for a, _w, _f in waives.get(u, []))
        (waived if holders and holders == got else probe).append(u)
    return waived, probe


def setup_streams():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def curl_code(url, timeout):
    try:
        out = subprocess.check_output(
            [u"curl", u"-sL", u"-o", os.devnull, u"-w", u"%{http_code}",
             u"--max-time", str(max(10, timeout)), u"-A", UA, url],
            stderr=subprocess.STDOUT)
        code = out.decode("ascii", "replace").strip()
        return code if code.isdigit() else u""
    except Exception:
        return u""


def load_cache(path, ttl_days, as_of=None):
    """读回访缓存 → {url: (status, msg)}。只收 TTL 内的行；坏行跳过（缓存是加速器不是账本，
    读不懂就当没缓存，不许因为缓存坏了而少打一次链接）。"""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    import datetime
    today = as_of or datetime.date.today()
    for raw in io.open(path, encoding="utf-8"):
        raw = raw.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
            when = datetime.date.fromisoformat(row["day"])
        except Exception:
            continue
        if (today - when).days > max(0, ttl_days):
            continue
        if isinstance(row.get("url"), str) and isinstance(row.get("status"), str):
            out[row["url"]] = (row["status"], row.get("msg") or u"")
    return out


def append_cache(path, results):
    """把本次实测结果追加进缓存（一行一条）。只追加不改写：缓存文件被别处同时在读时不会看到半截。"""
    if not path or not results:
        return 0
    import datetime
    day = datetime.date.today().isoformat()
    try:
        d = os.path.dirname(os.path.abspath(path))
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with io.open(path, "a", encoding="utf-8", newline="\n") as fh:
            for url, code, msg in results:
                fh.write(json.dumps({"day": day, "url": url, "status": code, "msg": msg},
                                    ensure_ascii=False) + "\n")
        return len(results)
    except Exception:
        return 0


def load_excludes(path):
    """排除清单：一行一条。以 ! 开头的是注释；含正则元字符且以 ^ 开头的按正则处理，
    其余按整串前缀匹配（政务站常见同一个前缀下有一批已知的 404 模板页）。"""
    plain, patterns = [], []
    if not path or not os.path.isfile(path):
        return plain, patterns
    for raw in io.open(path, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("^"):
            try:
                patterns.append(re.compile(line))
                continue
            except re.error:
                pass
        plain.append(line)
    return plain, patterns


def excluded(url, plain, patterns):
    return any(p in url for p in plain) or any(rx.search(url) for rx in patterns)


def check(item):
    url, timeout = item
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (url, str(getattr(resp, "status", 200)), u"")
    except Exception as exc:
        err = (type(exc).__name__ + ": " + str(exc))[:90]
    # 中国政务站常见国密 TLS 或客户端指纹拦截（实测 sz.gov.cn 被这样误判成死链）；
    # GitHub 这类站点对并发回 429/503（实测 8 worker 同跑时限流，单发 curl 200）。
    # 两类都是客户端问题：再判一次 curl，两个客户端都失败才算真打不开。
    if any(mark in err for mark in RETRY_MARKS):
        code = curl_code(url, timeout)
        if code and code != u"000":
            return (url, code, u"curl 兜底通过（urllib SSL 失败或被限流）")
        return (url, u"ERR", err + u" | curl 也连不上")
    return (url, u"ERR", err)


def collect(paths, column):
    """返回 (去重后的 url -> [原子 id], 字段里混写的非链接内容, url -> [(id, 豁免记录, 文件名)],
    豁免写法不合格的记录)。豁免写法不合格的那条原子不算已豁免，链接照打。"""
    owners, dirty, waives, waive_bad = {}, [], {}, []
    for path in paths:
        if not os.path.isfile(path):
            raise SystemExit("DATA-ERROR 读不到原子文件：%s" % path)
        for line in io.open(path, encoding="utf-8"):
            if not line.strip():
                continue
            doc = json.loads(line)
            aid = doc.get("id") or "?"
            url = (doc.get(column) or u"").strip()
            if not url:
                continue
            if not url.startswith("http") or CJK.search(url) or u" " in url:
                dirty.append((os.path.basename(path), aid, url[:90]))
                continue
            owners.setdefault(url, [])
            if aid not in owners[url]:
                owners[url].append(aid)
            w, err = read_waive(doc)
            if err:
                waive_bad.append((os.path.basename(path), aid, url[:90], err))
            elif w:
                waives.setdefault(url, []).append((aid, w, os.path.basename(path)))
    return owners, dirty, waives, waive_bad


def _selfcheck():
    """离线自检：一律不联网，回访结果由夹具缓存喂。专测豁免这一档——
    豁免写歪了就把链接放回待打列表，而不是顺手给它发一张通行证。"""
    import datetime
    import shutil
    import tempfile
    counts = [0, 0]
    misses = []

    def case(name, fn):
        counts[0] += 1
        try:
            ok = bool(fn())
        except Exception as exc:
            ok = False
            name = name + u" | raised " + type(exc).__name__
        if not ok:
            misses.append(name)

    def row(aid, status, url, waive=None):
        doc = {u"id": aid, u"status": status, u"source_url": url}
        if waive is not None:
            doc[u"link_waived"] = waive
        return doc

    GOOD = {u"on": u"2026-10-13", u"code": u"404", u"client": u"urllib+curl"}
    B = "http://example.invalid/"
    case(u"没写豁免时不报错也不豁免", lambda: read_waive(row(u"x", u"verified", B)) == (None, None))
    case(u"合格豁免读得出来", lambda: read_waive(row(u"x", u"needs_recheck", B, GOOD))[1] is None)
    case(u"retired 也能豁免", lambda: read_waive(row(u"x", u"retired", B, GOOD))[1] is None)
    case(u"还在有效期内就想豁免 → 拒",
         lambda: u"有效期内" in (read_waive(row(u"x", u"verified", B, GOOD))[1] or u""))
    case(u"on 写成 2026-13-45 → 拒",
         lambda: u"ISO" in (read_waive(row(u"x", u"needs_recheck", B,
                                           dict(GOOD, on=u"2026-13-45")))[1] or u""))
    case(u"缺 client 字段 → 拒",
         lambda: u"缺字段" in (read_waive(row(u"x", u"needs_recheck", B,
                                              {u"on": u"2026-10-13", u"code": u"404"}))[1] or u""))
    case(u"多一个 why 子字段 → 拒",
         lambda: u"未知子字段" in (read_waive(row(u"x", u"needs_recheck", B,
                                                  dict(GOOD, why=u"看着像死了")))[1] or u""))
    case(u"豁免写成字符串 → 拒",
         lambda: u"不是对象" in (read_waive(row(u"x", u"needs_recheck", B, u"404"))[1] or u""))
    # 仪表不能空转：先放一条明知为假的进去，末尾确认它被记过 miss（记完再撤，它不是缺陷）
    case(u"canary-must-miss", lambda: 1 == 2)
    case(u"明知为假的夹具确实被记过 miss", lambda: u"canary-must-miss" in misses)

    tmp = tempfile.mkdtemp(prefix="liveliness-selfcheck-")
    try:
        rows = [
            row(u"t-a01", u"needs_recheck", B + u"dead", GOOD),
            row(u"t-a02", u"verified", B + u"early", GOOD),
            row(u"t-a03", u"retired", B + u"plain"),
            row(u"t-a04", u"verified", B + u"shared"),
            row(u"t-a05", u"needs_recheck", B + u"shared", GOOD),
            row(u"t-a06", u"needs_recheck", B + u"pair", GOOD),
            row(u"t-a07", u"retired", B + u"pair", dict(GOOD, on=u"2026-10-12")),
            row(u"t-a08", u"verified", B + u"dirty 内容"),
        ]
        atoms = os.path.join(tmp, "atoms-selfcheck.jsonl")
        with io.open(atoms, "w", encoding="utf-8", newline="\n") as fh:
            for doc in rows:
                fh.write(json.dumps(doc, ensure_ascii=False) + u"\n")
        owners, dirty, waives, waive_bad = collect([atoms], "source_url")
        live = sorted(owners)
        waived, probe = split_waived(live, owners, waives)
        case(u"整条链接只有一个持有者且已豁免 → 进 waived",
             lambda: B + u"dead" in waived and B + u"dead" not in probe)
        case(u"没写豁免的条目一定还在待打列表",
             lambda: B + u"plain" in probe)
        case(u"两个持有者只豁免了一个 → 不豁免（豁免属于条目不属于链接）",
             lambda: B + u"shared" in probe and B + u"shared" not in waived)
        case(u"两个持有者都合格豁免 →  waived",
             lambda: B + u"pair" in waived)
        case(u"有效期内那条算 BAD-WAIVE 并点名",
             lambda: len(waive_bad) == 1 and waive_bad[0][1] == u"t-a02")
        case(u"BAD-WAIVE 那条不算已豁免，链接放回待打",
             lambda: B + u"early" in probe)
        case(u"脏字段照样单独点名，不混进豁免",
             lambda: len(dirty) == 1 and dirty[0][1] == u"t-a08")
        case(u"waived 的记录带得出日期与客户端",
             lambda: waives[B + u"dead"][0][1][u"client"] == u"urllib+curl")
        # 缓存回放：404 进 bad，200 不进；这一格保证「豁免少打了链接」不会把真死链一起抹掉
        cache = os.path.join(tmp, "cache.jsonl")
        day = datetime.date.today().isoformat()
        with io.open(cache, "w", encoding="utf-8", newline="\n") as fh:
            for url, code in [(B + u"plain", u"404"), (B + u"shared", u"200"),
                              (B + u"early", u"000")]:
                fh.write(json.dumps({u"day": day, u"url": url, u"status": code,
                                     u"msg": u"fixture"}) + u"\n")
        got = load_cache(cache, 7)
        results = [(u, got[u][0], got[u][1]) for u in probe if u in got]
        bad = [r[0] for r in results if not r[1].startswith(u"2")]
        case(u"缓存里的 404 与 000 都算 bad（客户端全挂也算）",
             lambda: set(bad) == {B + u"early", B + u"plain"})
        case(u"缓存里的 200 不算 bad", lambda: B + u"shared" not in bad)
        case(u"已豁免的链接不进回放，也不会被当成活链接发通行证",
             lambda: B + u"dead" not in [r[0] for r in results])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    real = [m for m in misses if m != u"canary-must-miss"]
    for m in real:
        sys.stdout.write("MISS %s\n" % ascii(m))
    counts[1] = len(real)
    sys.stdout.write("[liveness-selfcheck] checks=%d misses=%d\n" % (counts[0], counts[1]))
    return 1 if counts[1] else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", action="append", default=None,
                    help="按技能名取默认原子层目录下的文件（可重复）")
    ap.add_argument("--suite-root", default=None, help="套件根目录（默认取本脚本的上一级）")
    ap.add_argument("--atoms", action="append", default=None, help="显式指定 jsonl（与 --skill 可同时给）")
    ap.add_argument("--column", default="source_url")
    ap.add_argument("--report", default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=22)
    ap.add_argument("--limit", type=int, default=0, help="只测前 N 条（抽查用；0=全量）")
    ap.add_argument("--cache", default=None,
                    help="把回访结果按 url 存进这个 jsonl，TTL 天内直接复用（政务站慢且会限流）")
    ap.add_argument("--cache-ttl-days", type=int, default=7,
                    help="缓存有效期；过期才重新打一次（默认 7 天）")
    ap.add_argument("--exclude-file", default=None,
                    help="一行一条 URL 或正则（^[a-z] 开头当正则），命中的不进本次回访")
    ap.add_argument("--selfcheck", action="store_true",
                    help="离线自检行内豁免这一档（夹具写在临时目录，不联网）")
    args = ap.parse_args()
    if args.selfcheck:
        return _selfcheck()
    if not args.report:
        sys.stdout.write("BAD-ARG 没给 --report <out.txt>\n")
        return 2

    # scripts/ 的上两级才是套件根（scripts → lj-skills → 根），少算一级会把根认成 lj-skills 自己
    here = os.path.abspath(__file__)
    suite = os.path.abspath(args.suite_root or os.path.dirname(os.path.dirname(
        os.path.dirname(here))))
    paths = list(args.atoms or [])
    not_applicable = []
    for skill in args.skill or []:
        # 短名（proposal）与目录名（lj-proposal-skill）都认：同一套件里 grounding.py 用短名、
        # 这一层用目录名，照 references 的写法手打就会撞 BAD-ARG。
        key = skill if skill in LINE_DEFAULTS else ("lj-%s-skill" % skill
                                                    if ("lj-%s-skill" % skill) in LINE_DEFAULTS else skill)
        rels = LINE_DEFAULTS.get(key)
        if not rels:
            sys.stdout.write("BAD-ARG 不认的技能名：%s（可选项 %s，也可写短名 proposal/industry/…）\n"
                             % (ascii(skill), sorted(LINE_DEFAULTS)))
            return 2
        if key in LINE_NO_URL_NOTE:
            not_applicable.append(LINE_NO_URL_NOTE[key])
        for rel in rels:
            p = os.path.join(suite, key, rel.replace("/", os.sep))
            if os.path.isfile(p):
                paths.append(p)
            else:
                sys.stdout.write("MISSING-ATOMS %s %s\n" % (ascii(key), ascii(os.path.basename(rel))))
    if not paths:
        sys.stdout.write("BAD-ARG 没有可核的原子文件（给 --skill 或 --atoms）\n")
        return 2

    owners, dirty, waives, waive_bad = collect(paths, args.column)
    all_urls = sorted(owners)
    ex_plain, ex_patterns = load_excludes(args.exclude_file)
    excluded_urls = [u for u in all_urls if excluded(u, ex_plain, ex_patterns)]
    live_urls = [u for u in all_urls if u not in set(excluded_urls)]
    waived_urls, urls = split_waived(live_urls, owners, waives)
    cache = load_cache(args.cache, args.cache_ttl_days)
    cached = [(u, cache[u][0], cache[u][1]) for u in urls if u in cache]
    todo = [u for u in urls if u not in cache]
    if args.limit:
        todo = todo[:args.limit]
    if not urls and not excluded_urls and not waived_urls:
        sys.stdout.write("NO-URLS files=%d dirty=%d\n" % (len(paths), len(dirty)))
        for note in not_applicable:
            # 有些线本来就没有 URL（出处是本地素材 + 偏移切片）。这把闸对它不适用，
            # 不是它坏了 —— 不说清就会被当成「链接全打不开」去查一晚上。
            sys.stdout.write("NOT-APPLICABLE %s\n" % ascii(note))
        return 2

    results = list(cached)
    fresh = []
    workers = max(1, min(args.workers, 8))
    if todo:
        with cf.ThreadPoolExecutor(max_workers=workers) as pool:
            for res in pool.map(check, [(u, args.timeout) for u in todo]):
                results.append(res)
                fresh.append(res)
    wrote = append_cache(args.cache, fresh)
    codes = collections.Counter(c for _u, c, _m in results)
    bad = [(u, c, m) for u, c, m in results if not c.startswith("2")]

    lines = [u"出处链接回访（lj-skills/scripts/link_liveness.py）",
             u"输入文件：%s" % u"、".join(os.path.basename(p) for p in paths),
             u"链接列：%s；本次真打 %d 条（层内去重后共 %d 条%s）"
             % (args.column, len(todo), len(owners),
                u"" if not args.limit else u"，--limit %d 抽查" % args.limit),
             u"缓存：%s（TTL %d 天；命中 %d 条直接复用，本次新写 %d 条）"
             % (args.cache or u"未启用", args.cache_ttl_days, len(cached), wrote),
             u"排除清单：%s（命中 %d 条不参与回访；被排除的链接本次不作判断）"
             % (args.exclude_file or u"未启用", len(excluded_urls)),
             u"行内豁免：%d 条链接按条目自己的 link_waived 声明不参与回访；豁免写法不合格 %d 处"
             % (len(waived_urls), len(waive_bad)),
             u"状态码分布：%s" % dict(sorted(codes.items())),
             u"非 2xx 或失败：%d 条；字段里混写非链接内容：%d 处" % (len(bad), len(dirty)),
             u"并发 worker：%d（政务站建议 ≤4：并发过高会被限流，误判成死链）" % workers,
             u"",
             u"[1] 打不开或状态异常（按这个清单把对应原子 status 改 needs_recheck，别删条目）"]
    for url, code, msg in bad:
        lines.append(u"  ✘ [%s] %s" % (code, url[:120]))
        lines.append(u"       挂着这条的原子：%s%s"
                     % (u"、".join(owners.get(url, []) or [u"(不在本次范围内)"])[:160],
                        u"｜" + msg if msg else u""))
    if dirty:
        lines.append(u"")
        lines.append(u"[2] 出处字段不是干净链接（含中文/空格/无协议 → 回访必 404，先把字段拆开）")
        for fname, aid, val in dirty[:40]:
            lines.append(u"  ! %s %s ｜ %s" % (fname, aid, val))
    if waived_urls:
        lines.append(u"")
        lines.append(u"[3] 行内豁免（条目自己声明不可回访；豁免不是删证据，也不是把降级撤回来）")
        for url in waived_urls:
            holders = waives.get(url) or []
            lines.append(u"  · %s" % url[:120])
            for aid, w, fname in holders:
                lines.append(u"      %s ｜ %s ｜ 复核日 %s ｜ 状态 %s ｜ 客户端 %s"
                             % (fname, aid, w.get("on"), w.get("code"), w.get("client")))
                lines.append(u"      理由写在这条原子自己的 expire_if/note 里，去那行读")
    if waive_bad:
        lines.append(u"")
        lines.append(u"[4] 豁免写法不合格（BAD-WAIVE：这种豁免不生效，链接照打，并把问题点名出来）")
        for fname, aid, url, why in waive_bad[:40]:
            lines.append(u"  ✘ %s %s ｜ %s ｜ %s" % (fname, aid, url[:80], why))
    io.open(args.report, "w", encoding="utf-8", newline="\n").write(u"\n".join(lines) + u"\n")

    sys.stdout.write("LIVENESS urls=%d probed=%d cached=%d excluded=%d waived=%d bad=%d dirty=%d "
                     "bad_waive=%d codes=%s report=%s\n"
                     % (len(urls), len(todo), len(cached), len(excluded_urls), len(waived_urls),
                        len(bad),
                        len(dirty), len(waive_bad),
                        ascii(str(dict(sorted(codes.items())))), ascii(os.path.basename(args.report))))
    return 1 if (bad or dirty or waive_bad) else 0


if __name__ == "__main__":
    setup_streams()
    sys.exit(main())
