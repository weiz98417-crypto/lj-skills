#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-career-skill 机械门禁（Python 版，Windows/macOS/Linux 同一条命令）

与 validate.sh 的分工：validate.sh 保留给已在用 bash 的环境；本文件是跨平台入口，
被 hooks.json 调用，也可手工运行。校验口径必须与 validate.sh 一致，改一边就要改另一边。

用法:
  gate.py prewrite            # hook(PreToolUse, Write|Edit): 校验即将落盘的 state 正文，非法则 deny
  gate.py count               # hook(PostToolUse, WebSearch|WebFetch): 检索计数自增
  gate.py state  [路径]       # 显式校验跨场次档案（默认 <state-dir>/state-career.json）
  gate.py claims [路径]       # 显式校验主张账本（默认 <state-dir>/state-claims.json）
  gate.py verbatim <对话记录> [路径]
                              # 显式核对：档案最后那条 profile（= 本场）记的题号与死亡链原句，
                              # 是否真能在本场对话记录里回指。档案路径缺省取 <state-dir>/state-career.json

  gate.py atoms              # 显式自检技能自带的引用层：cite 指针逐字回指素材原文，*_ref 指向共用块
                             # 口径：cite = [行号, 起始偏移, 结束偏移]，正文 = 该行[start:end]（end 不是长度）；素材按 CRLF 归一后取切片

state-dir 解析顺序：--state-dir > 环境变量 LJ_STATE_DIR > ~/.lj-skills
素材库解析顺序：--references > <本文件上一级的 references>
显式模式：文件不存在 exit 1（调用方指名要校验那个文件，静默通过等于伪造结论）。
hook 模式：任何异常一律静默 exit 0 —— 门禁自己坏了不能拦住用户的活。
verbatim 模式只有本文件有：validate.sh 没这一条，别拿它当等价入口（state/claims 两模式仍与 validate.sh 逐案对齐）。
"""

import io
import json
import os
import re
import sys
import unicodedata

SCHEMA_VERSION = "2.1"
SKILL_NAME = "lj-career-skill"

CLAIM_REQUIRED = ["id", "source_fact", "candidate_wording", "responsibility_level",
                  "verification_status", "boundary"]
VERIFICATION_ENUM = ["已确认", "待确认", "已过期", "不采用"]
RESPONSIBILITY_ENUM = ["参与", "负责模块", "主导方案或交付", "项目负责人"]
PROFILE_REQUIRED = ["date", "direction", "role_track", "questions_done", "scores",
                    "weak_points", "death_chains"]

# ── verbatim 模式（逐字回指）用的常量 ──
# 素材库正文里的引号一律是 ASCII 双引号；档案与对话记录里可能写成弯引号或直角引号。
# 校验只容许「首尾空白 + 引号字形」这一档差异，其余差一个字就算没命中。
QUOTE_TABLE = {}
for _ch in "“”„‟＂「」『』‘’‚‛″":
    QUOTE_TABLE[ord(_ch)] = '"'
del _ch

# 题号锚点在原文上找，所以正则带 IGNORECASE（档案里写的是 Qn，对话记录里也可能被写成小写）。
Q_TOKEN_RE = re.compile(r"(?<![a-z0-9])q(\d{1,3})(?!\d)", re.IGNORECASE)
Q_RANGE_RE = re.compile(r"q\d{1,3}\s*[–—~～\-到至]\s*q(?=\d)", re.IGNORECASE)
Q_ITEM_RE = re.compile(r"^Q(\d{1,3})$")
SENTENCE_END_RE = re.compile(u"[。！？!?]")
BANK_HEADING_RE = re.compile(r"^###\s+(Q\d{1,3})\b[ \t]*(.*)$")
# 题库标题尾部挂着取材章节 (来源:RAG) 这类标注，点名题干时不必带上
SOURCE_TAG_RE = re.compile(u"[（(]\\s*来源[:：][^）)]*[）)]\\s*$")
MARKER_PREFIX_MAX = 80   # 题号前超过这么长的正文，说明它出现在句子里而不是小标题里
REGION_MAX = 4000        # 单个题号名下参与主题比对的正文字数上限
# 承认「这条不是本场原句」的三种写法：布尔 false、布尔 true 的中文标记、以及一句说明。
VERBATIM_FALSE_KEYS = ("verbatim", "verbatim_in_session", "question_is_verbatim")
VERBATIM_TRUE_KEYS = ("非本场原句", "未逐字取自本场", "not_verbatim")
VERBATIM_NOTE_KEYS = ("verbatim_note", "provenance", "question_origin")
VERBATIM_MARK_WORDS = ("未逐字", "非本场", "不是原句", "改写", "概括", "大意")
TOPIC_MIN_OVERLAP = 14   # 与「另一题题干」的连续重合至少长到这句才算抄错了题
TOPIC_MARGIN = 8         # 并且要比与自己题干的重合明显更长

SEARCH_TOOLS = {"WebSearch", "WebFetch"}
utf8 = getattr(sys.stdout, "buffer", None)



# ── 门禁内核（lj-skills/scripts/gatekit.py）：旁路账本协议 + 调度与退出码策略都在那一份里 ──
# 引导解析器必须留在本文件：内核没法用来载入自己（与 atoms_check_path() 同一条解析链）。
GATEKIT_REL_PATHS = ("lj-skills/scripts/gatekit.py",)
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE_DIR = os.path.dirname(SKILL_DIR)


def refcheck_module():
    """载入参照完整性内核（与 gatekit 同目录的 refcheck.py）。载不到就大声失败：
    逐字回指这一把闸宁可红着，也不许静默放宽成「不比也行」。"""
    import importlib.util
    path = gatekit_path()
    if not path:
        return None, None
    cand = os.path.join(os.path.dirname(path), "refcheck.py")
    if not os.path.isfile(cand):
        return None, cand
    try:
        spec = importlib.util.spec_from_file_location("lj_refcheck", cand)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:
        return exc, cand
    if not all(hasattr(module, n) for n in ("cite_span", "contain", "norm", "material_entry")):
        return RuntimeError("refcheck 缺接口"), cand
    return module, cand


_RC_CACHE = []


def RC():
    """惰性载入：模块级直接调会用到后面才定义的 gatekit_path()，那是 NameError 而不是报错信息。"""
    if not _RC_CACHE:
        _RC_CACHE.append(refcheck_module())
    return _RC_CACHE[0]


def gatekit_path():
    env = os.environ.get("LJ_GATEKIT")
    if env and os.path.isfile(env):
        return env
    for root in (SUITE_DIR, os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(os.path.expanduser("~"), ".qoder", "skills"), os.path.join(os.path.expanduser("~"), ".claude", "skills"), os.path.join(".agents", "skills"), os.path.join(".qoder", "skills")):
        for rel in GATEKIT_REL_PATHS:
            cand = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(cand):
                return cand
    return None


def load_gatekit():
    import importlib.util
    path = gatekit_path()
    if not path:
        return None, None, None
    try:
        spec = importlib.util.spec_from_file_location("lj_gatekit", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:
        return None, path, exc
    missing = [n for n in GATEKIT_IFACE if not hasattr(module, n)]
    if missing:
        return None, path, "缺接口: %s" % ", ".join(missing)
    return module, path, None


GATEKIT_IFACE = ("Gate", "utf8_stdout", "text_of", "count_value", "now_iso", "read_text",
                 "write_text_atomic", "payload_text", "bare_tokens_in", "unknown_flags_in",
                 "flag_value_in", "flag_values_in", "HOOK", "EXPLICIT", "FAILOPEN")
GK, GATEKIT_FOUND, GATEKIT_ERR = load_gatekit()


_GATE = None


def G():
    """内核实例。第一次用时才建：常量在文件里排得靠后，模块级引用会取不到。"""
    global _GATE
    if _GATE is None:
        _GATE = GK.Gate(skill=SKILL_NAME)
    return _GATE


def _kind(name, default):
    return getattr(GK, name, default) if GK else default


def gatekit_missing_exit():
    """载不到内核时的出口。这段一律不许碰内核（内核正是缺的那个），也不许引用任何需要内核
    才能算出来的东西——hook 模式名单在这里逐字写出。
    分档：hook 档放行（rc=0，说明写 stderr，绝不往 hook 的 stdout 印非 JSON）；
          显式档按「没校成」给 rc=1（说明写 stdout，与其余显式输出同一路）。
    实测踩过的两个坑：这函数里调 out_utf8() / resolve_mode() 会 AttributeError；
    引用一个从没定义过的常量也一样——门禁坏了不响，只剩一屏回溯。"""
    hook_modes = ("prewrite", "count")
    tail = sys.argv[1:]
    hook_like = any(t in hook_modes for t in tail)
    if not tail and False:
        hook_like = True
    why = ("载入失败（%s: %s）" % (type(GATEKIT_ERR).__name__, GATEKIT_ERR)
           if GATEKIT_ERR else "在套件目录与三个安装根下都没找到")
    msg = (u"✘ 载不到门禁内核 lj-skills/scripts/gatekit.py —— %s\n"
           u"  起点：%s ｜ 门禁做不了，不等于通过\n"
           % (why, GATEKIT_FOUND or "(无候选)"))
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if hook_like:
        try:
            sys.stderr.write(msg)
        except Exception:
            pass
        sys.exit(0)
    sys.stdout.write(msg)
    sys.exit(1)

def state_dir():
    return G().state_dir()


def read_json(text):
    return json.loads(text)


def check_claims(doc):
    errs = []
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 应为 %s（当前 %s）" % (SCHEMA_VERSION, doc.get("schema_version", "缺失")))
    if doc.get("skill") != SKILL_NAME:
        errs.append("skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失")))
    claims = doc.get("claims")
    if not isinstance(claims, list):
        errs.append("claims 应为数组")
        return errs, 0
    for i, c in enumerate(claims):
        if not isinstance(c, dict):
            errs.append("claims[%d] 应为对象" % i)
            continue
        for f in CLAIM_REQUIRED:
            if f not in c:
                errs.append("claims[%d] 缺字段 %s" % (i, f))
        vs = c.get("verification_status")
        if vs is not None and vs not in VERIFICATION_ENUM:
            errs.append("claims[%d] verification_status 非法: %s（合法值：%s）"
                        % (i, vs, "|".join(VERIFICATION_ENUM)))
        rl = c.get("responsibility_level")
        if rl is not None and rl not in RESPONSIBILITY_ENUM:
            errs.append("claims[%d] responsibility_level 非法: %s（合法值：%s）"
                        % (i, rl, "|".join(RESPONSIBILITY_ENUM)))
    return errs, len(claims)


def check_state(doc, enforce_search):
    errs = []
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 应为 %s（当前 %s）" % (SCHEMA_VERSION, doc.get("schema_version", "缺失")))
    if doc.get("skill") != SKILL_NAME:
        errs.append("skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失")))
    if enforce_search and doc.get("search_required") is True:
        if (doc.get("tool_call_counts") or {}).get("search", 0) < 1:
            errs.append("search_required=true 但 search 计数为 0（命中公司特例/预测题集场次必须 ≥1 次实时检索）")
    profiles = doc.get("profiles")
    if not isinstance(profiles, list):
        errs.append("profiles 应为数组")
        return errs, 0
    for i, p in enumerate(profiles):
        if not isinstance(p, dict):
            errs.append("profiles[%d] 应为对象" % i)
            continue
        for f in PROFILE_REQUIRED:
            if f not in p:
                errs.append("profiles[%d] 缺字段 %s" % (i, f))
    return errs, len(profiles)


def validate_text(kind, text, enforce_search):
    try:
        doc = read_json(text)
    except Exception as exc:
        return ["JSON 不可解析: %s" % exc], None
    return (check_claims(doc) if kind == "claims"
            else check_state(doc, enforce_search and kind == "state"))


def target_kind(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    if base == "state-claims.json":
        return "claims"
    if base == "state-career.json":
        return "state"
    return None


def hook_exit():
    sys.exit(0)


def mode_prewrite():
    payload = stdin_json()
    tool_input = payload.get("tool_input") or {}
    kind = target_kind(tool_input.get("file_path") or tool_input.get("path"))
    if not kind:
        hook_exit()

    content = tool_input.get("content")
    if content is None and tool_input.get("old_string") is not None:
        disk = tool_input.get("file_path") or tool_input.get("path")
        if not os.path.isfile(disk) or tool_input.get("old_string") not in read_file(disk):
            hook_exit()
        content = read_file(disk).replace(tool_input["old_string"], tool_input.get("new_string") or "", 1)
    if content is None:
        hook_exit()

    errs, _ = validate_text(kind, content, enforce_search=False)
    if not errs:
        hook_exit()
    reason = ("lj-career-skill 门禁：%s 结构不合法，未写入。缺什么补什么，"
              "没有真实数据就把该条目的 verification_status 写成「待确认」并在 boundary 说明边界，"
              "不要为了让校验过而编数字。问题：%s" % (kind, "；".join(errs[:8])))
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": reason}}
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    hook_exit()


def read_file(path):
    return GK.read_text(path)


def stdin_json():
    """hook 载荷一律按字节读再显式 UTF-8 解：Windows 上 sys.stdin.read() 走 cp936，
    正文含中文会解码失败并被 fail-open 静默放行——门禁看起来在跑，其实什么都没判。"""
    raw = sys.stdin.buffer.read()
    return json.loads(raw.decode("utf-8", "replace") or "{}")


def mode_count():
    payload = stdin_json()
    if payload.get("tool_name") not in SEARCH_TOOLS:
        hook_exit()
    path = os.path.join(state_dir(), "state-career.json")
    if not os.path.isfile(path):
        hook_exit()
    try:
        doc = read_json(read_file(path))
    except Exception:
        hook_exit()
    counts = doc.get("tool_call_counts")
    if not isinstance(counts, dict):
        counts = {}
    counts["search"] = int(counts.get("search") or 0) + 1
    doc["tool_call_counts"] = counts
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    os.replace(tmp, path)
    hook_exit()


# ────────────────────── verbatim：档案里的题号与原句回指本场对话 ──────────────────────

def cli_flag(flag):
    """取 --flag 值；没给或给到末尾就算没给（不给默认参数带出去一个 IndexError）。"""
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def references_dir():
    """素材库位置：--references 优先，否则取本文件上一级的 references。"""
    return cli_flag("--references") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), os.pardir, "references")


def norm_with_map(s):
    """归一并留下位置表：引号字形并成 ASCII 双引号、空白折成单空格、ASCII 大小写并掉。
    返回 (归一文本, [每个归一字符对应的原文下标])——位置表让「这句原话是谁问的」能对回原文。
    除引号与空白之外一个字都不改：差一个标点就算没命中，这正是这套校验要的效果。"""
    if s is None:
        s = ""
    if not isinstance(s, str):
        s = json.dumps(s, ensure_ascii=False)
    s = unicodedata.normalize("NFC", s)   # 已 NFC 的文本再过一次不变，位置表因此仍然对得上原文
    out, pos, pending = [], [], False
    for i, ch in enumerate(s.translate(QUOTE_TABLE)):
        if ch.isspace():
            pending = True
            continue
        if pending and out:
            out.append(" ")
            pos.append(i)
        pending = False
        out.append(ch.lower())
        pos.append(i)
    return "".join(out), pos


def norm_text(s):
    return norm_with_map(s)[0]


def short(s, n=180):
    s = "" if s is None else str(s)
    return s if len(s) <= n else s[:n] + "…"


def _shared_frag(a, b, n):
    if n <= 0:
        return ""
    for i in range(len(a) - n + 1):
        frag = a[i:i + n]
        if frag in b:
            return frag
    return ""


def longest_overlap(a, b):
    """两段文字的最长「连续」重合（长度, 片段）。二分长度 + 子串命中。
    只认连成一片的那段：整句被拆成两截、各在对话里命中一次，最长连续重合仍然只有半截里的
    几个字——这正是「把原句删掉半句改写」的形状，不能算过。"""
    if not a or not b:
        return 0, ""
    src, dst = (a, b) if len(a) <= len(b) else (b, a)
    lo, hi, best = 1, len(src), ""
    while lo <= hi:
        mid = (lo + hi) // 2
        frag = _shared_frag(src, dst, mid)
        if frag:
            best, lo = frag, mid + 1
        else:
            hi = mid - 1
    return len(best), best


def load_banks(refs):
    """题号 → 题干。题号物理上写在 references/role-tracks/*.md 的三级标题里
    （形如 `### Q20 How do you evaluate a RAG system?…`），一份岗位线一份题库。
    返回 {相对路径: {题号: 题干}}；素材层本身不带题号，靠档案的 material_index 挂接。"""
    banks = {}
    tracks = os.path.join(refs, "role-tracks")
    if not os.path.isdir(tracks):
        return banks
    for name in sorted(os.listdir(tracks)):
        if not name.endswith(".md"):
            continue
        try:
            text = read_file(os.path.join(tracks, name))
        except Exception:
            continue
        entries = {}
        for line in text.split("\n"):
            m = BANK_HEADING_RE.match(line.strip())
            if m:
                entries[m.group(1)] = m.group(2).strip()
        if entries:
            banks["references/role-tracks/" + name] = entries
    return banks


def resolve_bank(profile, banks):
    """本场用的是哪一份题库：profile 的 question_bank 优先，其次按 role_track 推。"""
    v = profile.get("question_bank")
    if isinstance(v, str) and v.strip():
        key = "references/role-tracks/" + os.path.basename(v.strip().replace("\\", "/"))
        if key in banks:
            return key
    rt = profile.get("role_track")
    if isinstance(rt, str) and rt.strip():
        key = "references/role-tracks/%s.md" % rt.strip()
        if key in banks:
            return key
    return None


def topic_map(banks, active, material_index):
    """{题号: 该题在素材库里的题干与考点原文}。题库题干打底，档案的 material_index
    把 real-interviews 的考点挂到题号上，两者都只用来判「这段对话其实是哪一题」。"""
    src = dict(banks.get(active)) if active else {}
    if not active:
        for entries in banks.values():
            for q, stem in entries.items():
                src.setdefault(q, stem)
    topics = dict((q, [norm_text(stem)]) for q, stem in src.items())
    if isinstance(material_index, list):
        for ent in material_index:
            if not isinstance(ent, dict) or not isinstance(ent.get("q"), str):
                continue
            bucket = topics.setdefault(ent["q"].strip(), [])
            stem = ent.get("stem")
            if isinstance(stem, str) and stem.strip():
                bucket.append(norm_text(stem))
            for key in ("real_interviews", "new_points"):
                ptrs = ent.get(key)
                if not isinstance(ptrs, list):
                    continue
                for ptr in ptrs:
                    if isinstance(ptr, str) and "·" in ptr:
                        bucket.append(norm_text(ptr.split(u"·", 1)[1]))
    return topics


def anchors_by_qid(raw):
    """在原文里话题号锚点，分两档：
      markers   —— 只收「像小标题」的那些（同一行内锚点前不超过 80 字、且没有句子终止符），
                   用来判「这句原话记在谁名下」。面试官在题干里顺口提到上一场的某个题号不算。
      mentioned —— 记录里出现过的全部题号，只用来判「这个题号到底提没提过」，从严不得。
    区间写法（Q1–Q30 这类）两个都不算，否则一份从没问过 Q30 的记录也会「出现过的 Q30」。
    返回 ([(原文位置, 题号), …], {题号}, {题号: 该题号名下的正文})。"""
    banned = set()
    for m in re.finditer(Q_RANGE_RE, raw):
        banned.add(m.start())
        banned.add(m.end() - 1)
    markers, mentioned = [], set()
    for m in Q_TOKEN_RE.finditer(raw):
        if m.start() in banned:
            continue
        q = "Q%s" % m.group(1)
        mentioned.add(q)
        bol = raw.rfind("\n", 0, m.start()) + 1
        prefix = raw[bol:m.start()]
        if len(prefix) <= MARKER_PREFIX_MAX and not SENTENCE_END_RE.search(prefix):
            markers.append((m.start(), q))
    spans = {}
    for i, (pos, q) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(raw)
        spans.setdefault(q, []).append(norm_text(raw[pos:end]))
    regions = dict((q, " ".join(v)[:REGION_MAX]) for q, v in spans.items())
    return markers, mentioned, regions


def owner_of(pos, order):
    """这句话记在谁名下：取对话里它前面最近的一个题号锚点。"""
    lo, hi, own = 0, len(order) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if order[mid][0] <= pos:
            own = order[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return own


def honest_not_verbatim(entry):
    """档案主动承认「这句不是本场原句」的写法。查不到真东西时的合法出口就是不装成原句，
    而不是编一句像原句的话；标了就跳过逐字比对，但仍会在结论里数出来。"""
    if not isinstance(entry, dict):
        return None
    for k in VERBATIM_FALSE_KEYS:
        if k in entry and entry[k] is False:
            return "%s=false" % k
    for k in VERBATIM_TRUE_KEYS:
        if k in entry and entry[k] is True:
            return k
    for k in VERBATIM_NOTE_KEYS:
        v = entry.get(k)
        if isinstance(v, str) and any(w in v for w in VERBATIM_MARK_WORDS):
            return "%s=「%s」" % (k, short(v, 60))
    return None


def check_questions(profile, mentioned, regions, topics, display, bank_name, in_bank, anywhere):
    """questions_done 的每个题号：素材库里得有这个号、本场对话里得出现过这个号、
    且该号名下那段对话的题干不能其实是另一题。"""
    errs, ok = [], 0
    qd = profile.get("questions_done")
    if not isinstance(qd, list):
        return ["questions_done 应为数组（当前 %s）" % type(qd).__name__], 0
    for i, item in enumerate(qd):
        raw = item if isinstance(item, str) else (
            item.get("q") if isinstance(item, dict) else None)
        q = raw.strip() if isinstance(raw, str) else None
        if not q or not Q_ITEM_RE.match(q):
            errs.append("questions_done[%d] 不是 Qn 形状的题号: %s"
                        % (i, json.dumps(item, ensure_ascii=False)[:80]))
            continue
        if q not in in_bank:
            where = "其他岗位线的题库里有这个号，本场这份没有" if q in anywhere else "所有题库里都没这个号"
            errs.append("%s: 素材库里不存在这个题号（本场题库 %s 里没有 %s；%s）" % (q, bank_name, q, where))
            continue
        if q not in mentioned:
            errs.append("%s: 本场对话记录里找不到这个题号的提问（档案把它记成已做过，记录里从头到尾没出现过 %s）" % (q, q))
            continue
        region = regions.get(q)
        if not region:
            ok += 1     # 题号在记录里出现过、但不是以小标题的形式，主题比对没有可比的那一段
            continue
        own, best_q, best_len, best_frag = 0, None, 0, ""
        for other, texts in topics.items():
            for t in texts:
                if len(t) <= (own if other == q else best_len):
                    continue          # 连续重合不可能长过被比的那段原文，先剪掉
                n, frag = longest_overlap(region, t)
                if other == q:
                    own = max(own, n)
                elif n > best_len:
                    best_q, best_len, best_frag = other, n, frag
        if best_q and best_len >= TOPIC_MIN_OVERLAP and best_len >= own + TOPIC_MARGIN:
            errs.append("%s: 题号写的是 %s，但对话记录里 %s 名下真正问的是另一题的内容——那段话与 %s 的题干连续重合 %d 字"
                        "（%s 的题干：%s），与 %s 自己的题干只重合 %d 字" % (
                            q, q, q, best_q, best_len, best_q,
                            short(display.get(best_q) or best_frag, 90), q, own))
        else:
            ok += 1
    return errs, ok


def check_death_chains(profile, hay, imap, markers):
    """death_chains 的每条 question：得是本场对话里逐字问过的一句话。命中不了就点名是哪条、
    档案里实际写了什么、最长连续重合只有几个字。"""
    errs, hits, marks = [], 0, 0
    dcs = profile.get("death_chains")
    if not isinstance(dcs, list):
        return ["death_chains 应为数组（当前 %s）" % type(dcs).__name__], 0, 0
    for i, entry in enumerate(dcs):
        if isinstance(entry, str):
            q, asked_as = entry, None
        elif isinstance(entry, dict):
            q = entry.get("question")
            asked_as = entry.get("asked_as")
        else:
            errs.append("death_chains[%d] 既不是对象也不是字符串: %s"
                        % (i, json.dumps(entry, ensure_ascii=False)[:80]))
            continue
        label = honest_not_verbatim(entry)
        if label:
            marks += 1
            continue
        if not isinstance(q, str) or not q.strip():
            errs.append("death_chains[%d] 没有 question 正文：要么补上本场真问过的那句，"
                        "要么标 %s: false 承认它不是原句" % (i, VERBATIM_FALSE_KEYS[0]))
            continue
        nq = norm_text(q)
        pos = hay.find(nq)
        if pos < 0:
            n, frag = longest_overlap(nq, hay)
            errs.append("death_chains[%d]%s 不是本场对话里的原句：最长连续重合只有 %d 字（%s）。档案里写的是【%s】；"
                        "要么换成本场真问过的那句，要么标 %s: false 承认它是改写" % (
                            i, attribution(asked_as), n,
                            ("只连上这一段：%s" % short(frag, 60)) if frag else "整句在对话里一个字都没出现",
                            short(q), VERBATIM_FALSE_KEYS[0]))
            continue
        hits += 1
        asked = asked_as.strip() if isinstance(asked_as, str) else None
        if asked and Q_ITEM_RE.match(asked):
            owners = []
            at = hay.find(nq)
            while at >= 0:
                own = owner_of(imap[at], markers)
                if own and own not in owners:
                    owners.append(own)
                at = hay.find(nq, at + 1)
            # 只要有一句命中记在它自己那个题号下面就算对上；长句里顺口引用的题号不当锚点，
            # 所以「档案回指上一场原句」这类段落不会反过来把本场记录判错。
            if owners and asked not in owners:
                errs.append("death_chains[%d] 记在 %s 名下，但对话记录里这句原话只出现在 %s 的提问下面（%s）" % (
                    i, asked, "/".join(owners), short(q, 60)))
    return errs, hits, marks


def attribution(asked_as):
    return "（asked_as=%s）" % asked_as if isinstance(asked_as, str) and asked_as.strip() else ""


def run_verbatim(transcript_text, doc, refs):
    """返回 (点名失败列表, 说明列表, 概览字符串)。"""
    errs, notes = [], []
    serrs, _ = check_state(doc, enforce_search=False)
    if serrs:
        return (["档案结构先不过，逐字回指无从核对：%s" % e for e in serrs], [], None)
    profiles = doc.get("profiles")
    if not profiles:
        return (["档案里 profiles 是空的，没有本场可核对"], [], None)
    profile = profiles[-1]
    banks = load_banks(refs)
    active = resolve_bank(profile, banks)
    if not banks:
        return (["素材库读不到：%s 下没有带题号的题库文件，题号回指判不了；用 --references 指定 references 目录"
                 % os.path.join(refs, "role-tracks")], [], None)
    anywhere = set()
    for entries in banks.values():
        anywhere.update(entries)
    topics = topic_map(banks, active, doc.get("material_index"))
    display = {}
    for name in sorted(banks):
        for q, stem in banks[name].items():
            # 题号在各岗位线里会撞车，点名题干时以本场那份题库为准
            if name == active or q not in display:
                display[q] = SOURCE_TAG_RE.sub("", stem).strip()
    bank_name = active or "全部 role-tracks 合并"
    # 判「题号存不存在」的范围：定位到本场题库就按那份，否则按全部岗位线合并；
    # 档案自己的 material_index 也算素材库留痕，写了进去的题号不当陌生题号。
    in_bank = set(anywhere if not active else banks.get(active, {}))
    in_bank.update(k for k in topics if Q_ITEM_RE.match(k or ""))
    transcript_text = unicodedata.normalize("NFC", transcript_text or "")
    hay, imap = norm_with_map(transcript_text)
    if not hay:
        errs.append("本场对话记录是空的：档案记的题号与原句一条都回指不到")
    markers, mentioned, regions = anchors_by_qid(transcript_text)
    qerrs, qok = check_questions(profile, mentioned, regions, topics, display,
                                 bank_name, in_bank, anywhere)
    derrs, dok, dmark = check_death_chains(profile, hay, imap, markers)
    errs.extend(qerrs)
    errs.extend(derrs)
    if dmark:
        notes.append("· %d 条 death_chains 如实标注了不是本场原句，这几条不参与逐字比对" % dmark)
    summary = "本场档案 profiles[-1]（date=%s）· questions_done %d 条（回指到 %d）· death_chains %d 条（逐字命中 %d、标注豁免 %d）· 题库 %s" % (
        profile.get("date"), len(profile.get("questions_done") or []), qok,
        len(profile.get("death_chains") or []), dok, dmark, bank_name)
    return errs, notes, summary


def positional_args(known_flags):
    """按位置取参数：跳过 --flag 本身与紧跟它取值的那一个。"""
    out, skip = [], False
    for a in sys.argv[2:]:
        if skip:
            skip = False
            continue
        if a in known_flags:
            skip = True
            continue
        if a.startswith("--"):
            continue
        out.append(a)
    return out


def mode_verbatim():
    sys.stdout.reconfigure(encoding="utf-8")
    args = positional_args(("--state-dir", "--references"))
    if len(args) < 1:
        print("✘ verbatim 缺参数：要点名本场对话记录文件。形状 "
              "gate.py verbatim <对话记录.md> <档案.json> [--state-dir 目录] [--references 目录]")
        sys.exit(2)
    if len(args) > 2:
        print("✘ verbatim 参数多了：只收 <对话记录> 与可选的 <档案路径>，当前收到 %d 个位置参数（%s）"
              % (len(args), " ".join(args[2:])))
        sys.exit(2)
    tpath = args[0]
    given_profile = len(args) > 1
    ppath = args[1] if given_profile else os.path.join(state_dir(), "state-career.json")
    for label, path, given in (("对话记录", tpath, True), ("档案", ppath, given_profile)):
        if not os.path.isfile(path):
            if not given:
                # 没点名档案时，文件不存在只说明会话还没开始 —— 与 state/claims 同口径
                print("· 会话未开始：没有 %s，跳过校验" % os.path.basename(path))
                sys.exit(0)
            print("✘ 指定的%s文件不存在: %s" % (label, path))
            sys.exit(1)
    try:
        doc = read_json(read_file(ppath))
    except Exception as exc:
        print("✘ 档案 JSON 不可解析: %s（%s）" % (ppath, exc))
        sys.exit(1)
    if not isinstance(doc, dict):
        print("✘ 档案顶层应为对象，当前是 %s: %s" % (type(doc).__name__, ppath))
        sys.exit(1)
    try:
        errs, notes, summary = run_verbatim(read_file(tpath), doc, references_dir())
    except Exception as exc:
        print("✘ 逐字回指校验无法完成: %s: %s" % (type(exc).__name__, exc))
        sys.exit(2)
    if summary:
        print("✔ %s" % summary)
    for n in notes:
        print(n)
    for e in errs:
        print("✘ %s" % e)
    if errs:
        print("✘ 存在校验失败（%d 处回指不到本场对话）" % len(errs))
        sys.exit(1)
    print("✔ 逐字回指校验通过：本场题号与死亡链原句都能在对话记录里回指")
    sys.exit(0)


def mode_explicit(kind):
    given = len(sys.argv) > 2 and not sys.argv[2].startswith("--")
    path = sys.argv[2] if given else os.path.join(
        state_dir(), "state-claims.json" if kind == "claims" else "state-career.json")
    if not os.path.isfile(path):
        sys.stdout.reconfigure(encoding="utf-8")
        if not given:
            # 没点名文件时，档案不存在只说明会话还没开始，不是校验失败——
            # 与 efficiency/industry/proposal 三处同口径，免得刚装完就报一个假警
            print("· 会话未开始：没有 %s，跳过校验" % os.path.basename(path))
            return
        print("✘ 指定的文件不存在: %s" % path)
        sys.exit(1)
    errs, n = validate_text(kind, read_file(path), enforce_search=True)
    sys.stdout.reconfigure(encoding="utf-8")
    if n is not None:
        print("✔ %s: %d" % ("claim 条数" if kind == "claims" else "profile 场次数", n))
    for e in errs:
        print("✘ %s" % e)
    if errs:
        print("✘ 存在校验失败")
        sys.exit(1)
    print("✔ %s 校验通过" % os.path.basename(path))
    sys.exit(0)


ATOMS_REQUIRED = ["id", "kind", "cite_file", "levels", "max_level", "source",
                  "stem_cite", "provenance_ref", "rules_ref", "license_ref"]
# heading_cite 不是每类都有（new_point 那 14 条就没有标题行），所以不进必填列；
# 有就必须逐字回指——下面的 pairs 会连它一起核。
ATOMS_ID_RE = re.compile(r"^ci-[A-Za-z0-9_-]+$")
# cite 的第三个数是**结束偏移**，不是长度：素材 meta 的 how_to_resolve 第 3 条写死了
# 「正文 = 该行[start:end]」。我一开始把它当长度算，341 个指针"对不上"其实是我的算法错，
# 层本身是全对的——所以这里既按文档判，也把文档那句话印进报告，避免下一个读代码的人再猜一遍。
ATOMS_CITE_DOC = u"正文 = 该行[start:end]（end 是结束偏移，不是长度）；行号 1-based；CRLF 先归一再取切片"


def resolve_same_as(row):
    """meta 规则 5：同一行里抄了两遍的正文只存一份，按 `_same_as {被省的路径: 兄弟路径}` 复制回来。"""
    for target, source in (row.get("_same_as") or {}).items():
        cur = row
        for part in str(source).replace("]", "").replace("[", ".[").split("."):
            if part.startswith("["):
                cur = cur[int(part[1:])]
            else:
                cur = cur.get(part) if isinstance(cur, dict) else None
            if cur is None:
                break
        if cur is None:
            return u"_same_as 指向的兄弟路径取不到值：%s ← %s" % (target, source)
        holder, key = row, target
        if "." in target:
            parts = target.split(".")
            holder = row
            for p in parts[:-1]:
                holder = holder.setdefault(p, {})
            key = parts[-1]
        if not isinstance(holder, dict):
            return u"_same_as 目标路径落不到对象上：%s" % target
        holder[key] = cur
    return None


def dig_cite_pairs(obj, where=u""):
    """列出 (持有 cite 的字典, 该字典里应当逐字回指的文本键)。"""
    out = []
    if isinstance(obj, dict):
        cite = obj.get("cite")
        if isinstance(cite, list) and len(cite) == 3:
            for key in ("text", "tag_verbatim"):
                if isinstance(obj.get(key), str):
                    out.append((where + u"." + key, cite, obj[key]))
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                out += dig_cite_pairs(v, where + u"." + k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                out += dig_cite_pairs(v, where + u"[%d]" % i)
    return out


def resolve_ref(meta, ref_key, value):
    blocks = (meta.get("ref_key_to_block") or {}).get(ref_key)
    if not blocks:
        return u"%s 不在 meta 的 ref_key_to_block 里（新增指针列要先登记归属块）" % ref_key
    if value not in (meta.get(blocks) or {}):
        return u"%s=%s 在 %s 里找不到" % (ref_key, value, blocks)
    return None


def mode_atoms():
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[2:]      # 不走 positional_args：那函数把 --flag 与它的取值一并剔掉，传进来的
    refs = references_dir()  # --atoms 根本到不了这里——植入缺陷的负测试就是这么被骗过去的
    atoms_path = None
    meta_path = None
    pos, i = [], 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--references", "--atoms", "--meta"):
            if i + 1 >= len(argv):
                print("✘ %s 后面要跟一个路径" % tok)
                sys.exit(2)
            val = argv[i + 1]
            if tok == "--references":
                refs = val
            elif tok == "--atoms":
                atoms_path = val
            else:
                meta_path = val
            i += 2
            continue
        if tok.startswith("--"):
            print("✘ atoms 不认这个旗标：%s" % tok)
            sys.exit(2)
        pos.append(tok)
        i += 1
    if pos:
        print("✘ atoms 不接位置参数；当前收到 %s" % " ".join(pos))
        sys.exit(2)
    atoms_path = atoms_path or os.path.join(refs, "atoms-interview.jsonl")
    meta_path = meta_path or os.path.join(refs, "atoms-interview-meta.json")
    try:
        rows = [json.loads(l) for l in read_file(atoms_path).split("\n") if l.strip()]
        meta = read_json(read_file(meta_path))
    except Exception as exc:
        print("✘ 引用层或共用块解析不了: %s（%s）" % (os.path.basename(atoms_path), exc))
        sys.exit(2)

    line_cache = {}

    def lines_of(rel):
        if rel not in line_cache:
            path = os.path.join(refs, rel.replace("/", os.sep))
            if not os.path.isfile(path):
                line_cache[rel] = None
            else:
                line_cache[rel] = read_file(path).replace("\r\n", "\n").split("\n")
        return line_cache[rel]

    errs = []
    seen, cites, refs_checked = set(), 0, 0
    for row in rows:
        rid = row.get("id") or "?"
        if rid in seen:
            errs.append(u"%s：id 重复" % rid)
        seen.add(rid)
        if not ATOMS_ID_RE.match(str(rid)):
            errs.append(u"%s：id 形状不是 ci-<小写/数字/下划线/连字符>" % rid)
        missing = [k for k in ATOMS_REQUIRED if k not in row]
        if missing:
            errs.append(u"%s：缺必填列 %s" % (rid, "、".join(missing)))
            continue
        note = resolve_same_as(row)
        if note:
            errs.append(u"%s：%s" % (rid, note))
        for key in ("provenance_ref", "rules_ref", "license_ref", "part_ref",
                    "anchor_scope_ref", "null_reason_ref"):
            if row.get(key):
                refs_checked += 1
                bad = resolve_ref(meta, key, row[key])
                if bad:
                    errs.append(u"%s：%s" % (rid, bad))
        for lv in row.get("levels") or []:
            if isinstance(lv, dict) and lv.get("marker_ref"):
                refs_checked += 1
                bad = resolve_ref(meta, "marker_ref", lv["marker_ref"])
                if bad:
                    errs.append(u"%s：%s" % (rid, bad))
        ls = lines_of(row["cite_file"])
        if ls is None:
            errs.append(u"%s：cite_file 指向的素材文件不在包里：%s" % (rid, row["cite_file"]))
            continue
        pairs = dig_cite_pairs(row)
        for base, tkey in ((u"stem", u"stem"), (u"heading", u"heading_verbatim")):
            cite, text = row.get(base + "_cite"), row.get(tkey)
            if isinstance(cite, list) and len(cite) == 3 and isinstance(text, str):
                pairs.append((u"." + base, cite, text))
        for where, cite, text in pairs:
            cites += 1
            # 逐字回指的判法在 lj-skills/scripts/refcheck.py（与 atoms_check、落地铁证同一份）。
            # 这里过去只比一句 seg != text：把「结束偏移」写成「长度」时拿到的是「正文不一致」，
            # 看不出自己写错了哪一格，于是同一处错误要被返工三轮。
            rc_mod, rc_path = RC()
            if rc_mod is None or isinstance(rc_mod, Exception):
                errs.append(u"%s %s：载不到逐字回指内核 refcheck.py（%s）—— 指不回原文不等于通过"
                            % (rid, where, rc_path or "(无候选)"))
                continue
            ok, why = rc_mod.cite_span(ls, cite, claimed=text)
            if not ok:
                errs.append(u"%s %s：%s（%s）" % (rid, where, why, row["cite_file"]))
    if not rows:
        errs.append(u"引用层是空的：一条原子都没有")

    print(u"· 引用层自检（atoms）：%s ｜ %d 条原子" % (os.path.basename(atoms_path), len(rows)))
    print(u"· 口径：%s" % ATOMS_CITE_DOC)
    print(u"· 核了 %d 个 cite 指针、%d 个共用块指针；素材文件 %d 个"
          % (cites, refs_checked, len([v for v in line_cache.values() if v is not None])))
    for e in errs[:20]:
        print(u"✘ %s" % e)
    if len(errs) > 20:
        print(u"… 还有 %d 处未列出" % (len(errs) - 20))
    if errs:
        print(u"✘ 引用层自检未通过（%d 处）" % len(errs))
        sys.exit(1)
    print(u"✔ 引用层自检通过：每条原子的 cite 都能在素材原文里逐字取回正文，"
          u"每个 *_ref 都能在共用块里命中，id 唯一且形状合规定")
    sys.exit(0)


def _run_query_cli(line_name, argv):
    import importlib.util
    gk_path = gatekit_path()
    q_path = os.path.join(os.path.dirname(gk_path), "atoms_query.py") if gk_path else None
    if not q_path or not os.path.isfile(q_path):
        sys.stderr.write("[gate.py query] 找不到 atoms_query.py\n")
        sys.exit(2)
    spec = importlib.util.spec_from_file_location("lj_atoms_query", q_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rest = list(argv)
    if not rest or rest[0].startswith("-"):
        rest = ["search"] + rest
    if "--line" not in rest and "--selfcheck" not in rest:
        rest += ["--line", line_name]
    sys.exit(mod.main(rest))


def _run_lessons_cli(skill_name, argv):
    import importlib.util
    gk_path = gatekit_path()
    l_path = os.path.join(os.path.dirname(gk_path), "lessons_store.py") if gk_path else None
    if not l_path or not os.path.isfile(l_path):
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


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "query":
        _run_query_cli("career", sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "lessons":
        _run_lessons_cli(SKILL_NAME, sys.argv[2:])
    if GK is None:
        gatekit_missing_exit()
    mode = sys.argv[1] if len(sys.argv) > 1 else "state"
    if mode in ("prewrite", "count"):
        try:
            (mode_prewrite if mode == "prewrite" else mode_count)()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
    elif mode == "state":
        mode_explicit("state")
    elif mode == "claims":
        mode_explicit("claims")
    elif mode == "verbatim":
        mode_verbatim()
    elif mode == "atoms":
        mode_atoms()
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print("用法: gate.py prewrite|count|state [路径]|claims [路径]|verbatim <对话记录> [档案路径]|atoms [--references 目录] [--atoms 路径] [--state-dir 目录]|query <subcmd>|lessons <record|query|list|activate|prune|promote>")
        sys.exit(2)


if __name__ == "__main__":
    main()
