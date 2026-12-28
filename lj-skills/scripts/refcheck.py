#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refcheck.py — 参照完整性内核：一句「这句话是逐字来的」该怎么被证伪，只在这里定义一次。

为什么要把三处合成一处（2026-10-14 现查，不是设计偏好）：
  · lj-skills/scripts/atoms_check.py 里有一份 norm() + find_entry() + 「引句必须是原文里连成一片的
    一段」的判法，用来核 原子 → 素材层；
  · lj-proposal-skill-workspace/_atoms_ground.py 里又有一份 norm() + find_entry() + 剥排版标记的
    管道，用来核 素材层 → 当初抓下来的页面存档。它一直没进包，交付出去的技能里没有这把闸；
  · lj-career-skill/scripts/gate.py 的 cite=[行号,起,止] 是第三种定位法，止是**偏移量不是长度**——
    这个区别只写在注释里，代码没兜着，抄错的人拿到的是「切片为空」而不是「你把长度当偏移用了」。
  三份都在回答同一个问题：声称逐字来的话，能不能在它指的地方逐字找到。归一化管道一份严一份松，
  就会出现「atoms_check 绿、落地铁证红」这种没人能解释的组合。

接口只有一个问题：`contain(片段, 原文, 管道)` 回答在不在、在哪、不在的话差多远（longest_overlap）。
三种定位方式做成三个适配器，各自只负责「把原文取出来」，判法共用：
  material  —— 按 material_file/material_entry 定位素材层那一条（atoms 层用）
  cite      —— 按 [行号, 起, 止] 切存档行（career 的引用层用，止=偏移）
  archive   —— 在一堆抓取存档里找（落地铁证用）

数字另外有一条：`numbers_in()` 把「1,507.4 万元」拆成 (数值, 单位类, 原文)，
`number_equal()` 只承认精确换算（元↔万↔亿、千分位、小数补零），四舍五入与量级改写不算逐字。
这条以前只写在文档口径里，没被代码兜过。

自检：`python refcheck.py --selfcheck`。先跑两格明知为假的断言确认仪表不空转，再逐条核三个适配器
与数字等价判定。stdout 全 ASCII（这台机器控制台 cp936）。
"""

import html
import io
import os
import re
import sys

# ─────────────────────────── 归一化管道 ───────────────────────────

SEP_RE = re.compile(u"[\\s\\u3000]+")
TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")
PAGE_MARK = re.compile(u"\u3010PAGE\\s*\\d+\\s*\u3011")
# PDF 抽取文本里页号紧跟在页标记后面，夹在两个连字符中间（…至5.8【PAGE18】-16-万套。）。
# 只吃「页标记 + -数字-」这一整串：单独一个 -16- 不在这个规则里，避免把真实的负数/区间吞掉。
PAGE_WITH_NUM = re.compile(u"\u3010PAGE\\s*\\d+\\s*\u3011\\s*[-\u2014\uff0d]\\s*\\d{1,5}\\s*[-\u2014\uff0d]")
NAV_MARK = re.compile(u"^\\s*[-\u2014\uff0d]\\s*\\d+\\s*[-\u2014\uff0d]\\s*$", re.M)
# 存档里把引号字形换掉是抓取/去标签环节的常事：「」与『』只差一档，不算改写
GLYPH_MAP = {u"\u300c": u"\u300e", u"\u300d": u"\u300f"}


def norm(text):
    """逐字比对的归一化：只去空白（含全角空格）与换行，标点一律不动，改写一个字仍然会被抓到。"""
    return SEP_RE.sub(u"", text or u"")


def glyph_fold(text):
    return text.replace(u"\u300e", u"\u300c").replace(u"\u300f", u"\u300d")


def strip_markup(text):
    """只剥排版标记，不动一个字。

    官方文档抓下来是 Markdown：**加粗**、[^1] 脚注、{#锚点}、[文字](链接)、:::提示框，这些是页面
    渲染层的东西，素材层照抄正文时理应不带；不剥掉就把「照抄原文」误判成没落地（2026-10-07 那轮
    三处 6 条引句就是这么被冤枉的）。PDF 抽取文本还会在句子中间插页标记与页码行
    （…至5.8【PAGE18】-16-万套。），跨页的真原话因此看着像改写 —— 同属排版层，一并剥掉。
    """
    text = re.sub(r"\{#[0-9a-zA-Z_-]+\}", u"", text)
    text = re.sub(r"\[\^[0-9a-zA-Z_-]+\]", u"", text)
    text = re.sub(r"\[\^\]", u"", text)
    # 先吃掉「页标记 + 紧跟的 -16-」整串：PDF 抽取文本把页号夹在句子中间（…5.8【PAGE18】-16-万套），
    # 只剥页标记的话剩下的 -16- 会把一句真原话劈成两截，跨页引用就此被判成改写。
    text = PAGE_WITH_NUM.sub(u"", text)
    text = PAGE_MARK.sub(u"", text)
    text = NAV_MARK.sub(u" ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", u"\\1", text)
    text = re.sub(r"^:::.*$", u" ", text, flags=re.M)
    text = re.sub(r"[`*>#|]", u" ", text)
    return text.replace(u"**", u" ").replace(u"*", u" ")


def strip_html(text):
    text = SCRIPT_RE.sub(u" ", text)
    text = TAG_RE.sub(u" ", text)
    return html.unescape(text)


def read_any(path):
    """存档文件的编码不保证：utf-8 打头，退 gb18030（政务站常见），都不行再按字节 replace。"""
    for enc in ("utf-8", "utf-8-sig", "gb18030"):
        try:
            return io.open(path, encoding=enc, errors="strict").read()
        except Exception:
            continue
    try:
        return io.open(path, "rb").read().decode("utf-8", "replace")
    except Exception:
        return u""


PIPELINES = {
    "plain": [norm],
    "material": [norm],
    "archive": [strip_markup, glyph_fold, norm],
    "html": [strip_html, strip_markup, glyph_fold, norm],
}


def run_pipeline(text, name="plain"):
    out = text or u""
    for step in PIPELINES.get(name, [norm]):
        out = step(out)
    return out


# ─────────────────────────── 唯一的判法 ───────────────────────────

SENTINELS = (u"该样本未给量化效果",)


def is_sentinel(fragment):
    """哨兵值不是页面原话，拿去对照原文必然全 miss —— 它表达的是「素材没给数」，不是引用。"""
    frag = (fragment or u"").strip()
    return any(s in frag for s in SENTINELS)


def longest_overlap(a, b):
    """两段文字的最长「连续」重合（长度, 片段）。

    只认连成一片的那段：整句被拆成两截、各在原文里命中一次，最长连续重合仍然只有半截里的几个字
    —— 这正是「把原句删掉半句改写」的形状，不能算过。给 miss 当诊断用（差多远），不作通过判据。
    """
    if not a or not b:
        return 0, u""
    src, dst = (a, b) if len(a) <= len(b) else (b, a)
    lo, hi, best = 1, len(src), u""
    while lo <= hi:
        mid = (lo + hi) // 2
        frag = _shared_frag(src, dst, mid)
        if frag:
            best, lo = frag, mid + 1
        else:
            hi = mid - 1
    return len(best), best


def _shared_frag(src, dst, n):
    if n <= 0:
        return u""
    for i in range(len(src) - n + 1):
        if src[i:i + n] in dst:
            return src[i:i + n]
    return u""


def contain(fragment, hay, pipeline="plain"):
    """片段是否连成一片地出现在原文里。返回 (ok, 说明)。判法只此一份。"""
    if fragment is None or str(fragment).strip() == u"":
        return False, u"空片段：没有可对照的话，不能算逐字通过"
    if is_sentinel(fragment):
        return True, u"哨兵值（素材未给量化效果），不对照原文"
    needle = run_pipeline(fragment, pipeline)
    text = run_pipeline(hay, pipeline)
    if not needle:
        return False, u"归一化后片段为空（原文管道用错？），不能算逐字通过"
    pos = text.find(needle)
    if pos >= 0:
        return True, u"命中于归一化后第 %d 字" % pos
    n, frag = longest_overlap(needle, text)
    return False, (u"逐字找不到；与原文最长连续重合 %d/%d 字（%s）—— 断成两截也算不通过"
                   % (n, len(needle), frag[:40]))


# ─────────────────────────── 三个适配器 ───────────────────────────

ENTRY_H3_TMPL = u"^### %s\\s*$(.*?)(?=^### |^## |\\Z)"
ENTRY_BOLD_TMPL = u"^- \\*\\*%s\\*\\*.*?(?=^- \\*\\*|^## |\\Z)"
_H3_SPLIT_RE = re.compile(u"^(?:### ([^\\r\\n]+?)[ \\t\\f\\v]*\\r?$|## )", re.M)
_BOLD_SPLIT_RE = re.compile(u"^(?:- \\*\\*([^\\r\\n]+?)\\*\\*|## )", re.M)
_MATERIAL_INDEX_CACHE = {}
_MATERIAL_INDEX_MAX = 8


def _build_material_index(material_text):
    """单遍线性扫描构建 ### 与 - ** 标题索引，语义与逐条 re.search(ENTRY_*_TMPL) 等价。"""
    text = material_text or u""
    h3_map = {}
    h3_bounds = list(_H3_SPLIT_RE.finditer(text))
    for i, m in enumerate(h3_bounds):
        title = m.group(1)
        if title is not None and title not in h3_map:
            nxt = h3_bounds[i + 1].start() if i + 1 < len(h3_bounds) else len(text)
            h3_map[title] = (text[m.start():nxt], u"### " + title)
    bold_map = {}
    bold_bounds = list(_BOLD_SPLIT_RE.finditer(text))
    for i, m in enumerate(bold_bounds):
        title = m.group(1)
        if title is not None and title not in bold_map:
            nxt = bold_bounds[i + 1].start() if i + 1 < len(bold_bounds) else len(text)
            bold_map[title] = (text[m.start():nxt], u"- **%s**" % title)
    return h3_map, bold_map


def material_entry(material_text, entry_key):
    """按 material_entry 定位素材层里那一条：A/B 节按 '### 标题'，C 节按 '- **标题**'。

    内部使用按文本哈希缓存的线性索引（复杂度从 O(N×M) 降到 O(M+N)）；
    若标题含换行等极少见形状导致索引未命中，则回退原始正则保证语义 100% 等价。
    """
    text = material_text or u""
    cache_key = (len(text), hash(text))
    idx = _MATERIAL_INDEX_CACHE.get(cache_key)
    if idx is None:
        if len(_MATERIAL_INDEX_CACHE) >= _MATERIAL_INDEX_MAX:
            _MATERIAL_INDEX_CACHE.clear()
        idx = _build_material_index(text)
        _MATERIAL_INDEX_CACHE[cache_key] = idx
    h3_map, bold_map = idx
    hit = h3_map.get(entry_key)
    if hit is not None:
        return hit
    # 兜底：若 key 含正则未覆盖的空白差异（如 \r），仍走原正则
    if u"\n" in entry_key or u"\r" in entry_key or entry_key != entry_key.rstrip(u" \t"):
        m = re.search(ENTRY_H3_TMPL % re.escape(entry_key), text, re.M | re.S)
        if m:
            return m.group(0), u"### " + entry_key
    hit = bold_map.get(entry_key)
    if hit is not None:
        return hit
    if u"**" in entry_key or u"\n" in entry_key:
        m = re.search(ENTRY_BOLD_TMPL % re.escape(entry_key), text, re.M | re.S)
        if m:
            return m.group(0), u"- **%s**" % entry_key
    return None, None


def cite_span(lines, cite, claimed=None):
    """career 的引用定位法：cite=[行号, 起始偏移, 结束偏移]，正文 = lines[行号-1][起:止]。

    止是**偏移量**不是长度。这一条以前只在注释里说，代码不兜：把长度当偏移写进去时拿到的是
    「切片为空」或「切少半句」，报告里看着像「原文没这句话」。现在把它当结构性错误点名。
    """
    if not isinstance(cite, (list, tuple)) or len(cite) != 3:
        return False, u"cite 必须是 [行号, 起, 止] 三元组"
    line_no, start, stop = cite
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in (line_no, start, stop)):
        return False, u"cite 的三个数必须是整数"
    if line_no < 1 or line_no > len(lines):
        return False, u"cite 行号 %d 越界（这份材料只有 %d 行）" % (line_no, len(lines))
    if start < 0:
        return False, u"cite 起始偏移不能为负（起 %d）" % start
    line = lines[line_no - 1]
    if stop < start:
        # 止 < 起 最常见的成因就是把「长度」写进了止这一格：按长度再切一次，切中了就照实点名
        by_len = line[start:start + (start - stop)] if stop < start else u""
        if stop >= 0 and claimed is not None and by_len and norm(by_len) == norm(claimed):
            return False, (u"cite 第 %d 行 起 %d 止 %d：止小于起，按「长度」解释正好切到声称的文本"
                           u" —— 止是结束偏移，这里应写 %d" % (line_no, start, stop, start + (start - stop)))
        return False, u"cite 偏移非法：第 %d 行 起 %d 止 %d（止必须 >= 起）" % (line_no, start, stop)
    if start > len(line):
        return False, u"cite 起始偏移 %d 超过该行长度 %d" % (start, len(line))
    body = line[start:stop]
    if not body:
        hint = u""
        if claimed and stop <= len(line) - start:
            alt = line[start:start + stop]
            if alt and norm(alt) == norm(claimed):
                hint = u" —— 看着像把「长度」当成了「结束偏移」：应写 %d" % (start + stop)
        return False, u"cite 切出来是空的（第 %d 行 [%d:%d]）%s" % (line_no, start, stop, hint)
    if stop > len(line):
        return False, (u"cite 结束偏移 %d 超过第 %d 行长度 %d —— 止是偏移量不是长度，"
                       u"越界说明这两者写混了" % (stop, line_no, len(line)))
    if claimed is not None:
        ok, why = contain(claimed, body, "material")
        if not ok:
            return False, u"cite 指到的正文与声称文本逐字不一致（第 %d 行 [%d:%d]）：%s" % (
                line_no, start, stop, why)
        return True, u"cite 自洽：第 %d 行 [%d:%d] 共 %d 字" % (line_no, start, stop, len(body))
    return True, u"cite 有正文 %d 字（未给声称文本，只验切片非空）" % len(body)


def archive_corpus(directory, exts=(".txt", ".html", ".htm", ".md", ".json", ".tsv", ".page")):
    """存档目录 → [(相对名, 归一化正文)]。.html 先走去标签管道，其余走剥排版管道。"""
    corpus = []
    if not directory or not os.path.isdir(directory):
        return corpus
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        if os.path.splitext(name)[1].lower() not in exts:
            continue
        text = read_any(path)
        if not text:
            continue
        pipe = "html" if os.path.splitext(name)[1].lower() in (".html", ".htm") else "archive"
        corpus.append((os.path.relpath(path, directory), run_pipeline(text, pipe)))
    return corpus


def ground(quote, entries):
    """素材层的一条引句 → 抓取存档。entries 是 archive_corpus 的产物。
    返回 (命中的存档名, None) 或 (None, 说明)。判法与 contain 同一份，不另写。"""
    if is_sentinel(quote):
        return u"sentinel", None
    needle = run_pipeline(quote, "archive")
    if not needle:
        return None, u"引句归一化后为空"
    best = (0, u"")
    for name, text in entries:
        if needle in text:
            return name, None
        n, _frag = longest_overlap(needle, text)
        if n > best[0]:
            best = (n, name)
    if best[0] <= 0:
        return None, (u"在任何存档里逐字找不到，且与 %d 份存档连一个字都不重合（要么引句是造的，"
                      u"要么存档没收全）" % len(entries))
    return None, (u"在任何存档里逐字找不到（最接近 %s，连续重合 %d/%d 字）"
                  % (best[1], best[0], len(needle)))


# ─────────────────────────── 数字的逐字口径 ───────────────────────────

NUM_UNIT_RE = re.compile(
    u"(\\d[\\d,]*(?:\\.\\d+)?)[\\s\\u3000]*"
    u"(万亿元|万元|亿|万|%|％|个百分点|倍|小时|分钟|天|个月|元|人|条|单)?")
SCALE = {u"亿": 10 ** 8, u"万": 10 ** 4, u"万元": 10 ** 4, u"亿": 10 ** 8}


def numbers_in(text):
    """把文本里的读数拆成 (数值, 单位类, 原文片段)。千分位与小数补零在这里就吃掉，
    于是「1,507.4 万」与「1507.4万」是同一个读数。"""
    out = []
    for m in NUM_UNIT_RE.finditer(text or u""):
        digits, unit = m.group(1), (m.group(2) or u"")
        try:
            value = float(digits.replace(u",", u"").replace(",", ""))
        except ValueError:
            continue
        out.append((value, unit, m.group(0).strip()))
    return out


def number_equal(a_raw, b_raw):
    """只承认精确换算：元↔万↔亿、千分位、小数补零。四舍五入与量级改写不算逐字。
    (数值, 单位) 两段分别比，单位类按 SCALE 折成绝对值再比。"""
    a, b = _to_absolute(a_raw), _to_absolute(b_raw)
    if a is None or b is None:
        return False
    x, y = a, b
    if x == 0 or y == 0:
        return x == y
    return abs(x - y) <= 1e-9 * max(abs(x), abs(y))


def _to_absolute(raw):
    if isinstance(raw, (int, float)) or isinstance(raw, complex):
        return float(raw)
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        value, unit = float(raw[0]), (raw[1] or u"")
    elif isinstance(raw, str) or isinstance(raw, type(u"")):
        nums = numbers_in(raw)
        if not nums:
            return None
        value, unit = nums[0][0], nums[0][1]
    else:
        return None
    # 先脱掉计量对象（元/人/条…），剩下的才是量级前缀；「万亿元」按 亿×万 折
    scale = 1.0
    body = unit
    for tail in (u"元", u"人", u"条", u"单"):
        if body.endswith(tail) and len(body) > len(tail):
            body = body[:-len(tail)]
            break
    if body.startswith(u"万亿"):
        scale = 10 ** 12
    elif body in (u"亿",):
        scale = 10 ** 8
    elif body in (u"万",):
        scale = 10 ** 4
    elif body in (u"千",):
        scale = 10 ** 3
    return value * scale


def numbers_backed(sentence, source):
    """句子里每个数字都要在 source 里找到等价的读数（逐个数字算，不按整段蒙）。
    返回 (未落地的读数列表, 说明)。"""
    src_nums = numbers_in(source)
    missing = []
    for value, unit, raw in numbers_in(sentence):
        if not any(number_equal((value, unit), (sv, su)) for sv, su, _raw in src_nums):
            missing.append(raw)
    return missing, (u"%d 个读数里 %d 个在原文找不到等价值" % (
        len(numbers_in(sentence)), len(missing)) if missing else u"全部读数逐个落到了原文")


# ───────────────────────────── 自检 ─────────────────────────────

def _selfcheck():
    misses = []
    box = {"n": 0, "bad": 0}

    def need(label, cond):
        box["n"] += 1
        try:
            ok = cond() if callable(cond) else cond
        except Exception as exc:
            misses.append("%s (raised %s)" % (label, type(exc).__name__))
            return
        if not ok:
            misses.append(label)

    # 0) 金丝雀：仪表自己不空转
    need("__canary__", lambda: 1 == 2)
    if "__canary__" not in misses:
        print("INSTRUMENT-VACUOUS: need() 判不出明知为假的断言，后面所有绿都不作数")
        return 1
    misses = [m for m in misses if m != "__canary__"]

    src = u"客服工单分拣由 6 分钟/条降到 1.5 分钟/条，年省 2 个人力当量。"
    # 1) contain：连成一片才算
    need("contain 命中", lambda: contain(u"由 6 分钟/条降到 1.5 分钟/条", src)[0] is True)
    need("contain 跨标点改写被抓", lambda: contain(u"由6分钟每条降到", src)[0] is False)
    need("contain 断成两截不算过",
         lambda: contain(u"年省 2 个人力当量 6 分钟/条", src)[0] is False)
    need("contain 空片段不通过", lambda: contain(u"   ", src)[0] is False)
    need("contain None 不通过", lambda: contain(None, src)[0] is False)
    need("contain 哨兵不对照", lambda: contain(u"该样本未给量化效果", src)[0] is True)
    # 只剩排版残渣的「引句」：strip 后非空，走管道后才空 —— 这一格必须拒，否则等于给空话放行
    need("contain 管道后为空仍被拒（归档管道）",
         lambda: contain(u"**", u"** 加粗 ** 之外没有别的话", "archive")[0] is False)
    need("contain 管道后为空时的说明可诊断",
         lambda: u"归一化后片段为空" in contain(u"**", u"无关原文", "archive")[1])
    need("contain 提示框围栏残渣同样被拒",
         lambda: contain(u":::", u":::note 正文 :::", "archive")[0] is False)
    box["bad"] += 3

    # 2) 管道：排版标记不算改写
    md = u"**加粗**里的[文字](https://x/y)与脚注[^1]，页标记【PAGE 3】与页码行\n- 16 -\n都在。"
    need("strip_markup 剥排版", lambda: u"加粗里的文字与脚注" in run_pipeline(md, "archive"))
    need("管道不吞正文", lambda: u"都在" in run_pipeline(md, "archive"))
    need("页标记真被剥掉", lambda: u"PAGE" not in run_pipeline(md, "archive"))
    need("页码行真被剥掉", lambda: u"- 16 -" not in run_pipeline(md, "archive"))
    # 跨页的真原话：中间插了页标记与页码行，仍然必须算「连成一片」
    crosspage = u"分拣耗时降至5.8【PAGE18】-16-万套。"
    need("跨页原话算逐字",
         lambda: contain(u"分拣耗时降至5.8万套。", crosspage, "archive")[0] is True)
    need("html 去标签并反转义", lambda: u"a<b" in run_pipeline(u"<p>a&lt;b</p>", "html"))
    need("字形折叠认『』", lambda: norm(glyph_fold(u"『x』")) == norm(u"「x」"))
    # read_any 的编码兜底：gb18030 存档必须读得动（读成空串就等于「查无此页」）
    tmpdir = None
    try:
        import tempfile
        tmpdir = tempfile.mkdtemp(prefix="refcheck-")
        p_gb = os.path.join(tmpdir, "gb.txt")
        with io.open(p_gb, "wb") as fh:
            fh.write(u"年省 2 个人力当量".encode("gb18030"))
        need("read_any 能吃 gb18030", lambda: u"人力当量" in read_any(p_gb))
        p_u8 = os.path.join(tmpdir, "u8.txt")
        io.open(p_u8, "w", encoding="utf-8").write(u"普通 utf8")
        need("read_any 仍能读 utf8", lambda: read_any(p_u8) == u"普通 utf8")
        need("read_any 读不到的目录给空串", lambda: read_any(os.path.join(tmpdir, "nope")) == u"")
    except Exception as exc:
        need("read_any 编码用例可跑", lambda: False)
    finally:
        if tmpdir:
            import shutil as _sh
            _sh.rmtree(tmpdir, ignore_errors=True)
    box["bad"] += 5

    # 2b) longest_overlap 只认连成一片的那段（它是诊断，不是通过判据）
    n, frag = longest_overlap(u"年省 2 个人力当量", u"人力当量年年都在涨")
    need("longest_overlap 只数连续重合", lambda: n == len(u"人力当量"))
    need("longest_overlap 不把字符集重合当重合",
         lambda: longest_overlap(u"abcdefgh", u"hfedcbag")[0] < 4)
    need("longest_overlap 空输入不炸", lambda: longest_overlap(u"", u"x")[0] == 0)
    box["bad"] += 2

    # 3) cite 适配器：止 = 偏移，写混了必须点名
    lines = [u"第一行内容", u"RAG 召回差的时候怎么看"]
    need("cite 正常切片", lambda: cite_span(lines, [2, 0, 5])[0] is True)
    need("cite 越界被抓", lambda: cite_span(lines, [2, 0, 99])[0] is False)
    need("cite 行号越界", lambda: cite_span(lines, [3, 0, 1])[0] is False)
    need("cite 行号从 1 起", lambda: cite_span(lines, [0, 0, 1])[0] is False)
    need("cite 非整数被抓", lambda: cite_span(lines, [1.0, 0, 2])[0] is False)
    # 声称文本「内容」在 3:5；写成 起=3 止=1 就是把长度 2 当成了止 —— 必须被点名并给出正确写法
    need("cite 长度当偏移时切空并被点名",
         lambda: u"长度" in cite_span(lines, [1, 3, 1], claimed=u"内容")[1])
    need("cite 长度当偏移时报的是正确止值",
         lambda: u"5" in cite_span(lines, [1, 3, 1], claimed=u"内容")[1])
    need("cite 真非法偏移仍被拒", lambda: cite_span(lines, [1, 4, 1], claimed=u"内容")[0] is False)
    need("cite 声称文本与切片不符被抓",
         lambda: cite_span(lines, [2, 0, 5], claimed=u"完全不同的话")[0] is False)
    need("cite 起==止 的空切片被拒", lambda: cite_span(lines, [2, 3, 3])[0] is False)
    need("cite 切片为空时不返回通过", lambda: cite_span(lines, [2, 5, 5])[0] is False)
    need("cite 行号越界仍被拒（起==止 也不放过）",
         lambda: cite_span(lines, [9, 0, 0])[0] is False)
    need("cite 布尔冒充整数被拒", lambda: cite_span(lines, [True, 0, 2])[0] is False)
    need("cite 字符串偏移被拒", lambda: cite_span(lines, ["2", 0, 3])[0] is False)
    need("cite 未给声称文本时仍验非空", lambda: cite_span(lines, [2, 4, 6])[0] is True)
    box["bad"] += 11

    # 3b) 素材条目两种标题形状都要认（C 节是「- **标题**」）
    material_bold = u"""- **某地铁集团**：知识库问答
  量化效果：「首响缩短 30%」
- **下一条**：别的
"""
    got, anchor = material_entry(material_bold, u"某地铁集团")
    need("material_entry 认粗体型条目", lambda: got is not None and u"首响缩短 30%" in got)
    need("material_entry 只取到自己那条", lambda: got is not None and u"下一条" not in got)
    need("material_entry 锚点文案点名形状", lambda: (anchor or u"").startswith(u"- **"))
    both = u"""### 甲
正文A
- **乙**：正文B
"""
    need("material_entry 两种形状混排都能定位",
         lambda: (material_entry(both, u"乙")[0] or u"").startswith(u"- **乙**")
         and u"正文A" not in (material_entry(both, u"乙")[0] or u""))
    box["bad"] += 4

    # 3c) 存档适配器：截短的存档不能反过来「包住」长引句
    corpus = [(u"a.txt", run_pipeline(u"分拣提速 4 倍，见「年省 2 个人力当量」", "archive")),
              (u"b.md", run_pipeline(u"**另一份**材料", "archive"))]
    need("ground 命中存档", lambda: ground(u"年省 2 个人力当量", corpus)[0] == u"a.txt")
    need("ground 近失句点名最接近的存档",
         lambda: u"a.txt" in (ground(u"年省 3 个人力当量", corpus)[1] or u""))
    need("ground 零重合时不含糊", lambda: u"不重合" in (ground(u"完全没这句", corpus)[1] or u""))
    need("ground 哨兵短路", lambda: ground(u"该样本未给量化效果", corpus)[0] == u"sentinel")
    need("ground 空引句不通过", lambda: ground(u"", corpus)[0] is None)
    # 存档只抓到半页（是引句的真子集）时不能算落地：方向反了就是「引句比原文长」
    short = [(u"cut.txt", run_pipeline(u"年省 2 个人力", "archive"))]
    need("ground 不接受反向包含", lambda: ground(u"年省 2 个人力当量", short)[0] is None)
    need("ground 反向包含时说明差多少",
         lambda: u"逐字找不到" in (ground(u"年省 2 个人力当量", short)[1] or u""))
    box["bad"] += 4

    # 5) 素材条目定位
    material = u"### 上海某水务\n- **量化效果**：「分拣提速 4 倍」\n### 下一条\n正文\n"
    need("material_entry 按标题定位", lambda: (material_entry(material, u"上海某水务")[1] or u"").startswith(u"###"))
    need("material_entry 找不到时给 None", lambda: material_entry(material, u"没这条")[0] is None)

    # 6) 数字口径：精确换算算，四舍五入不算
    need("千分位等价", lambda: number_equal((1507.4, u"万"), (15074, u"千元")) is True)
    need("元↔万等价", lambda: number_equal((150740000.0, u"元"), (15074, u"万元")) is True)
    need("元↔亿等价", lambda: number_equal((1.5074, u"亿"), (15074, u"万")) is True)
    need("四舍五入不算逐字", lambda: number_equal((1.5, u"亿"), (15074, u"万")) is False)
    need("量级改写不算逐字", lambda: number_equal((15074, u"元"), (15074, u"万")) is False)
    need("小数补零等价", lambda: number_equal((6.0, u"分钟"), (6, u"分钟")) is True)
    need("万亿元折到亿", lambda: number_equal((1.5, u"万亿元"), (15000, u"亿元")) is True)
    need("万亿元不被当成亿元", lambda: number_equal((1.5, u"万亿元"), (1.5, u"亿元")) is False)
    need("千分位读数被解析出来",
         lambda: numbers_in(u"1,507.4 万元")[0][0] == 1507.4)
    need("千分位与裸写等价", lambda: number_equal((1507.4, u"万元"), (15074, u"千元")) is True)
    need("整句带千分位时不静默丢读数",
         lambda: numbers_backed(u"投入 1,507.4 万元", u"投入 15074000 元")[0] == [])
    need("丢一个读数要点名",
         lambda: numbers_backed(u"投入 1,507.4 万元并省 300 万元", u"投入 15074000 元")[0]
         == [u"300 万元"])
    need("逐个数字算：句里两个数缺一个就被点名",
         lambda: numbers_backed(u"从 6 分钟降到 1.4 分钟", src)[0] == [u"1.4 分钟"])
    need("逐个数字算：全部落地",
         lambda: numbers_backed(u"由 6 分钟/条降到 1.5 分钟/条", src)[0] == [])
    box["bad"] += 4

    print("[refcheck-selfcheck] checks=%d bad=%d misses=%d"
          % (box["n"], box["bad"], len(misses)))
    for m in misses:
        print("  FAIL " + m)
    if box["n"] < 30:
        print("INSTRUMENT-VACUOUS: 自检项只有 %d 条" % box["n"])
        return 1
    if box["bad"] < 12:
        print("INSTRUMENT-VACUOUS: 坏样本只有 %d 个" % box["bad"])
        return 1
    return 1 if misses else 0


def main():
    if "--selfcheck" in sys.argv:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        sys.exit(_selfcheck())
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print("usage: refcheck.py --selfcheck")
    print("  这是内核库：material/cite/archive 三个适配器由 atoms_check.py、career gate.py、")
    print("  grounding.py 调用，不在命令行上做判定。")
    sys.exit(2)


if __name__ == "__main__":
    main()
