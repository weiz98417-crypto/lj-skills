#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-tech-radar 机械门禁（Python 版，Windows/macOS/Linux 同一条命令）

与兄弟技能的分工一致：本文件是跨平台入口，被插件包内 hooks（lj-skills/assets/lj-gate.py 分发器
以 prewrite 调用）在写盘前拦一道，也可手工运行。本技能没有 validate.sh，所以没有「bash 同判据」
要逐字节对齐——判据全部来自 SKILL.md（「radar.json 缓存结构」151-173 行 + 四环定义 + 24h 缓存
与搜索失败处理规则）。

用法:
  gate.py prewrite            # hook(PreToolUse, Write|Edit): 只校验即将落盘的 radar.json 正文结构，非法则 deny
  gate.py radar  [路径]       # 显式校验盘上的雷达缓存：结构 + 逐条新鲜度（>24h 列「需重搜」，只提示不判失败）

只有这两个模式。雷达不做检索计数（计数归调用方 efficiency/industry 的 gate.py），所以
`count` / `posttool` 这类兄弟技能有的模式在这里一律落到「未知模式」：把用法写 stderr、exit 0。

默认路径：SKILL.md 与 README 的目录树都把 radar.json 放在本技能目录里（<skill-dir>/radar.json），
所以默认就是它。覆盖顺序：--state-dir > 环境变量 LJ_STATE_DIR > 技能目录。

三条硬纪律（判据边界，想加严之前先读这几行）：
  1. 门禁不许逼模型编造事实。SKILL.md 123 行规定「搜索无有效结果 + 无缓存 → 标 [Assess]，
     证据写『无法验证——搜索结果不足』」，这种条目在本校验器里**合法通过**：evidence 只要求是
     非空字符串，不要求含 URL、不要求含案例数。同理 ring_* 允许 null（170 行「无该 profile
     数据时填 null」），cost 整个可选，也没有「Adopt 必须给足 N 条证据」这类内容判据。
  2. 日期不作硬判据。机械层只能查 verified_at 的 ISO 8601 **格式**；「本次到底真没真检索」
     「缓存命中有没有把日期刷成今天」（33 行那条）无法机械证实——写死一条「必须是今天」
     只会逼人把日期编得更像真的。新鲜度只在显式模式**提示**，永不判失败。
  3. hook 模式（prewrite）自身任何异常一律 exit 0 —— 闸坏了不能反过来拦住使用者的活；
     显式模式区分「文件不存在」：点名给了路径 → exit 1（指名要校验的文件静默通过等于伪造结论），
     用默认路径 → 提示「还没有雷达缓存」并 exit 0（还没跑过雷达不是失败）。

编码纪律（这台机器控制台是 cp936，career/efficiency 都踩过这个坑）：
  读 stdin 一律 sys.stdin.buffer.read() + .decode("utf-8", "replace")，
  写 stdout/stderr 一律走 write_utf8()（内部先 reconfigure("utf-8")）。
"""

import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

SKILL_NAME = "lj-tech-radar"
RADAR_FILENAME = "radar.json"

# SKILL.md 170 行的字段说明：两个 profile 的环位都要存在，无数据写 null。
ENTRY_REQUIRED = ["ring_efficiency", "ring_industry", "verified_at", "evidence"]
RING_ENUM = ["adopt", "trial", "assess", "hold"]
COST_TYPE_ENUM = ["subscription", "api", "gpu", "labor"]

# SKILL.md 123 行「无有效结果 + 无缓存」的固定文案。认它是合法条目，不逼模型补 URL。
UNVERIFIED_EVIDENCE = "无法验证——搜索结果不足"

# 24h 缓存口径（SKILL.md 57-63 行）
CACHE_TTL = timedelta(hours=24)

# ISO 8601：日期必填，时间与时区可选（radar.json 实测两种写法都在用：
# "2026-06-11T10:00:00Z" 与 "2026-06-30"）。只判形状，不判日期新旧。
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}"
                    r"([T ]\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?"
                    r"([Zz]|[+-]\d{2}:?\d{2})?)?$")



# ── 门禁内核（lj-skills/scripts/gatekit.py）：旁路账本协议 + 调度与退出码策略都在那一份里 ──
# 引导解析器必须留在本文件：内核没法用来载入自己（与 atoms_check_path() 同一条解析链）。
GATEKIT_REL_PATHS = ("lj-skills/scripts/gatekit.py",)
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE_DIR = os.path.dirname(SKILL_DIR)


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
        _GATE = GK.Gate(skill=SKILL_NAME, state_dir_default=lambda: SKILL_DIR)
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
    hook_modes = ("prewrite")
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


def default_radar_path():
    return os.path.join(state_dir(), RADAR_FILENAME)


def write_utf8(stream, text):
    """控制台是 GBK 时 print 中文直接 UnicodeEncodeError——先 reconfigure，再按字节写。"""
    try:
        stream.reconfigure(encoding="utf-8")
    except Exception:
        pass
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        try:
            buf.write(text.encode("utf-8"))
            buf.flush()
            return
        except Exception:
            pass
    stream.write(text)
    stream.flush()


def read_file(path):
    return GK.read_text(path)


def stdin_json():
    """hook 载荷一律按字节读再显式 UTF-8 解：Windows 上 sys.stdin.read() 走 cp936，
    正文含中文会解码失败并被 fail-open 静默放行——门禁看起来在跑，其实什么都没判。"""
    raw = sys.stdin.buffer.read()
    return json.loads(raw.decode("utf-8", "replace") or "{}")


def hook_exit():
    sys.exit(0)


def parse_iso(text):
    """形状合法才返回 aware datetime；naive 一律按 UTC 解释（只用于算新鲜度，不用于判对错）。"""
    if not isinstance(text, str):
        return None
    body = text.strip()
    if not ISO_RE.match(body):
        return None
    if body[-1] in "Zz":
        body = body[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(body)
    except ValueError:          # 2026-13-45 这类形状过、日历不过的值
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def ring_ok(value):
    return value is None or (isinstance(value, str) and value.lower() in RING_ENUM)


def entry_errors(name, entry):
    """逐条技术条目点名缺哪个字段。只判结构与枚举，绝不判「证据够不够支持这个环位」。"""
    errs = []
    where = u"[%s]" % name
    if not isinstance(entry, dict):
        return [u"%s 条目应为对象（ring_efficiency/ring_industry/verified_at/evidence）" % where]

    for field in ENTRY_REQUIRED:
        if field not in entry:
            extra = (u"（该 profile 没有数据就写 null，不要省掉这个键）" if field.startswith("ring_")
                     else u"（本次搜索查不到东西时，evidence 写「%s」，不要编来源）" % UNVERIFIED_EVIDENCE
                     if field == "evidence" else u"")
            errs.append(u"%s 缺字段 %s%s" % (where, field, extra))

    for field in ("ring_efficiency", "ring_industry"):
        value = entry.get(field)
        if field in entry and not ring_ok(value):
            errs.append(u"%s %s 非法: %r（合法值：%s|null，小写环位名）"
                        % (where, field, value, u"|".join(RING_ENUM)))

    if "verified_at" in entry:
        value = entry.get("verified_at")
        if not isinstance(value, str) or parse_iso(value) is None:
            errs.append(u"%s verified_at 非法: %r（应是 ISO 8601，如 2026-06-11T10:00:00Z 或 2026-06-11；"
                        u"缓存命中就照抄原值，别写 今天/昨天 这类词）" % (where, value))

    if "evidence" in entry:
        value = entry.get("evidence")
        if not isinstance(value, str) or not value.strip():
            errs.append(u"%s evidence 应为非空字符串（无来源时写「%s」并按 [Assess] 落，"
                        u"不要为了过闸编 URL）" % (where, UNVERIFIED_EVIDENCE))

    if "cost" in entry and entry.get("cost") is not None:
        cost = entry.get("cost")
        if not isinstance(cost, dict):
            errs.append(u"%s cost 应为对象或 null（当前 %s）" % (where, type(cost).__name__))
        elif "type" not in cost:
            errs.append(u"%s cost 缺 type（合法值：%s|null；没查到定价就把整个 cost 写 null）"
                        % (where, u"|".join(COST_TYPE_ENUM)))
        else:
            ctype = cost.get("type")
            if not (ctype is None or (isinstance(ctype, str) and ctype.lower() in COST_TYPE_ENUM)):
                errs.append(u"%s cost.type 非法: %r（合法值：%s|null）"
                            % (where, ctype, u"|".join(COST_TYPE_ENUM)))
    return errs


def entries_of(doc):
    """返回 (条目字典, 说明)。SKILL.md 151 行的结构是「技术名 → 条目」顶层字典；
    盘上的历史缓存把它包在 {"cache_version","last_updated","entries":{…}} 里
    （lj-tech-radar/radar.json 就是这种），两种都是既有写法，认外层信封不算另起一套。
    信封之外的顶层键不当条目读，避免把 cache_version 当技术名校验出假阳性。"""
    if not isinstance(doc, dict):
        return None, u"radar.json 顶层应为「技术名 → 条目」的 JSON 对象（当前 %s）" % type(doc).__name__
    if "entries" in doc:
        inner = doc.get("entries")
        if not isinstance(inner, dict):
            return None, u"entries 应为「技术名 → 条目」的对象（当前 %s）" % type(inner).__name__
        return inner, u"entries"
    return doc, None


def check_radar(doc):
    """返回 (errs, rows)。rows = [(技术名, verified_at datetime 或 None, evidence, 是否未验证)]。"""
    errs = []
    entries, note = entries_of(doc)
    if entries is None:
        return [note], []
    if note:
        errs.append(u"· 按顶层信封 %s 读取条目（SKILL.md「radar.json 缓存结构」写的是直接的技术名→条目）"
                    % note)
    rows = []
    for name, entry in entries.items():
        errs.extend(entry_errors(name, entry))
        dt = parse_iso(entry.get("verified_at")) if isinstance(entry, dict) else None
        evidence = entry.get("evidence") if isinstance(entry, dict) else None
        unverified = isinstance(evidence, str) and evidence.strip().startswith(UNVERIFIED_EVIDENCE)
        rows.append((name, dt, evidence, unverified))
    return errs, rows


def check_radar_text(text):
    try:
        doc = json.loads(text)
    except Exception as exc:
        return [u"JSON 不可解析: %s" % exc], []
    return check_radar(doc)


# ─────────────────────────────────── 模式实现 ───────────────────────────────────

def target_radar(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == RADAR_FILENAME


def mode_prewrite():
    """只校验 radar.json 正文的结构与枚举。不判「日期真不真」「证据够不够」——
    那两条一判就是在逼模型编事实（硬纪律 1、2）。"""
    payload = stdin_json()
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    if not isinstance(tool_input, dict):
        hook_exit()
    disk = tool_input.get("file_path") or tool_input.get("path")
    if not target_radar(disk):
        hook_exit()

    content = tool_input.get("content")
    if content is None and tool_input.get("old_string") is not None:
        if not os.path.isfile(str(disk)) or tool_input.get("old_string") not in read_file(disk):
            hook_exit()
        content = read_file(disk).replace(tool_input["old_string"],
                                          tool_input.get("new_string") or "", 1)
    if content is None:
        hook_exit()

    errs, _ = check_radar_text(content)
    errs = [e for e in errs if not e.startswith(u"· ")]
    if not errs:
        hook_exit()
    reason = (u"lj-tech-radar 门禁：radar.json 结构不合法，未写入。每条技术条目要写齐 "
              u"ring_efficiency / ring_industry / verified_at / evidence（环位取 "
              u"adopt|trial|assess|hold，该 profile 没有数据就写 null；verified_at 用 ISO 8601；"
              u"evidence 写本次真实检索到的关键事实）。本次什么都没查到就按 SKILL.md 落 "
              u"[Assess] 并把 evidence 写成「%s」——那是合法写法，"
              u"不要为了过闸编 URL、编案例数或把日期刷成今天。问题：%s"
              % (UNVERIFIED_EVIDENCE, u"；".join(errs[:8])))
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": reason}}
    write_utf8(sys.stdout, json.dumps(out, ensure_ascii=False))
    hook_exit()


def mode_radar(explicit_path):
    path = explicit_path or default_radar_path()
    if not os.path.isfile(path):
        if explicit_path:
            write_utf8(sys.stdout, u"✘ 指定的文件不存在: %s\n" % path)
            sys.exit(1)
        # 默认路径没有缓存＝还没跑过雷达，不是校验失败（career/efficiency 同口径）
        write_utf8(sys.stdout, u"· 还没有雷达缓存：%s 不存在。首次真实检索后由雷达写入即可。\n" % path)
        hook_exit()

    try:
        errs, rows = check_radar_text(read_file(path))
    except Exception as exc:
        write_utf8(sys.stdout, u"✘ 校验器无法读取 %s: %s\n" % (path, exc))
        sys.exit(1 if explicit_path else 0)

    now = datetime.now(timezone.utc)
    lines = [u"✔ %s: %d 条目（%s）" % (RADAR_FILENAME, len(rows), path)]
    unverified = [r[0] for r in rows if r[3]]
    if unverified:
        lines.append(u"· 未验证条目（evidence 是「%s」，按 SKILL.md 属合法留痕）: %d"
                     % (UNVERIFIED_EVIDENCE, len(unverified)))
        lines.append(u"    - %s" % u"、".join(unverified[:12]))

    # 新鲜度只提示（硬纪律 2：过期不是结构缺陷，绝不因此 exit 1）
    stale, nodate = [], []
    for name, dt, _ev, _uv in rows:
        if dt is None:
            nodate.append(name)
            continue
        if now - dt > CACHE_TTL:
            stale.append((name, dt))
    if nodate:
        lines.append(u"· verified_at 读不出时间的条目: %s" % u"、".join(nodate[:12]))
    if stale:
        lines.append(u"! 需重搜（verified_at 距今超过 24h，只提示不判失败）: %d" % len(stale))
        for name, dt in stale[:20]:
            days = (now - dt).total_seconds() / 86400.0
            lines.append(u"    - %s（%s → 距今 %.1f 天）" % (name, dt.isoformat(), days))
        if len(stale) > 20:
            lines.append(u"    - …另 %d 条" % (len(stale) - 20))
        lines.append(u"  按 SKILL.md「缓存命中 + 超过 24h → 忽略缓存，执行搜索验证」；"
                     u"重搜拿不到结果时保留原 verified_at，别刷成今天。")

    write_utf8(sys.stdout, u"\n".join(lines) + u"\n")
    for e in errs:
        write_utf8(sys.stdout, u"%s\n" % (e if e.startswith(u"· ") else u"✘ " + e))
    real_errs = [e for e in errs if not e.startswith(u"· ")]
    if real_errs:
        write_utf8(sys.stdout, u"✘ 存在校验失败\n")
        sys.exit(1)
    write_utf8(sys.stdout, u"✔ %s 校验通过\n" % os.path.basename(path))
    sys.exit(0)


def positional():
    """剥掉 --state-dir 这类带值选项，避免它的值被当成显式路径。"""
    out, args = [], sys.argv[1:]
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--state-dir":
            i += 2
            continue
        if a.startswith("--"):
            i += 1
            continue
        out.append(a)
        i += 1
    return out


USAGE = u"用法: gate.py prewrite|radar [路径] [--state-dir 目录]|lessons <record|query|list|activate|prune|promote>"


def _run_lessons_cli(skill_name, argv):
    import importlib.util
    gk_path = gatekit_path()
    l_path = os.path.join(os.path.dirname(gk_path), "lessons_store.py") if gk_path else None
    if not l_path or not os.path.isfile(l_path):
        write_utf8(sys.stderr, u"[gate.py lessons] 找不到 lessons_store.py\n")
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
    if len(sys.argv) > 1 and sys.argv[1] == "lessons":
        _run_lessons_cli(u"lj-tech-radar", sys.argv[2:])
    if GK is None:
        gatekit_missing_exit()
    args = positional()
    mode = args[0] if args else "radar"
    explicit = args[1] if len(args) > 1 else None

    if mode == "prewrite":
        # hook 模式：脚本自身任何异常一律 exit 0 放行——闸坏了不能反过来拦住使用者的活
        try:
            mode_prewrite()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
        hook_exit()
    elif mode == "radar":
        mode_radar(explicit)
    else:
        # 未知模式（含分发器转来的 count）：不阻断，只把用法写 stderr 供人工排查接线笔误
        write_utf8(sys.stderr, USAGE + u"\n")
        hook_exit()


if __name__ == "__main__":
    main()
