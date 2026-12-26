#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — lj-efficiency-skill 机械门禁（Python 版，Windows/macOS/Linux 同一条命令）

与 scripts/validate.sh 的分工：validate.sh 保留给已在用 bash + jq 的环境；本文件是跨平台入口，
被 hooks.json 调用，也可手工运行。判定口径必须与 validate.sh 一致，改一边就要改另一边
（口径逐条来自 validate.sh 实跑回归，不是照抄其他技能的 schema）。

模式名映射（旧名字继续可用，别以为改了名就没人调用）：
  validate.sh pretool   →  gate.py count    【同一职责】bash 的 pretool 只做「检索计数自增」，
                            所以它对应 career 口径里的 count，而不是 prewrite。
  validate.sh posttool  →  gate.py state    【同一职责】bash 的 posttool 只做「Phase 强制工具阈值报警」，
                            即显式校验模式。
  gate.py prewrite      →  bash 版【无对应】，净新增层：Write|Edit 把 state 落盘前先校验正文结构，
                            不合法就 deny 并点名缺哪个字段。validate.sh 从不校验结构。
  为兼容既有 hook 命令，`pretool` / `posttool` 在本文件里是 `count` / `state` 的别名；
  无参数时默认 `pretool`，与 bash 的 ${1:-pretool} 默认值一致。

现版 validate.sh 顶部还有两条与本文件相关的口径，已一并对齐（改一边就要改另一边）：
  (1) STATE_FILE 走 ${LJ_STATE_DIR:-$HOME/.lj-skills} —— 与本文件的 state-dir 解析同源；
  (2) state 文件 JSON 解析不了就报错退出（exit 1），坏档不许静默放行 —— 本文件在 state 模式同样 exit 1，
      在 count 模式把同一句话发到 stderr 但保持 exit 0（hook 模式不因闸自己读不动档而拦人的活）。


用法:
  gate.py prewrite            # hook(PreToolUse, Write|Edit): 校验即将落盘的 state 正文，非法则 deny  gate.py count|pretool       # hook(PreToolUse, Bash|Skill|WebSearch|WebFetch): 检索/雷达计数自增
  gate.py state|posttool [路径]  # 显式校验：结构 + Phase 强制工具阈值（默认 <state-dir>/state-efficiency.json）

state-dir 解析顺序：--state-dir > 环境变量 LJ_STATE_DIR > ~/.lj-skills（沿用 validate.sh 顶部 STATE_FILE 的约定；现版 bash 也读 LJ_STATE_DIR，两边同源）。
显式传路径而文件不存在 → exit 1（指名要校验的文件静默通过等于伪造结论）；
hook 模式或默认路径下文件不存在 → exit 0（会话还没开始，无账可查）。
脚本自身任何异常一律 exit 0 放行 —— 门禁自己坏了不能拦住使用者的活。

计数口径（本轮改动，bash 侧 validate.sh 的 pretool 分支同步跟着改）：
  计数的权威存放处是 <state-dir>/efficiency-calls.jsonl（旁路账本，一行一条事件），只有 count 模式往里追加；
  state 里的 tool_call_counts 降级成人类可读镜像，count 模式每次把它写成账本推导出的值。
  · prewrite 见到「镜像比账本大」就 deny（改数字不等于做功），也 deny 直接写账本文件本身；
  · state 模式判阈值以账本为准，账本与镜像不一致时点名「镜像与账本不符」，两边都不悄悄取一个；
  · 账本不存在 / 一行有效记录都没有 / 有读不懂的行 → 这一层不判（fail-open），
    绝不反过来逼模型去编一次检索或编一个数字来过闸。

编码纪律（Windows 上 Python 的 sys.stdin 默认按 cp936/GBK 解码，载荷含中文会解码失败，
再被 fail-open 静默放行 → 门禁看着在跑其实什么都没判）：
  一律 sys.stdin.buffer.read() + .decode("utf-8", "replace")；写 stdout/stderr 前 reconfigure("utf-8")。
"""

import io
import json
import os
import re
import sys
import time

SCHEMA_VERSION = "2.1"
SKILL_NAME = "lj-efficiency-skill"
STATE_FILENAME = "state-efficiency.json"

# 必填字段 = SKILL.md「硬约束与状态管理」里「会话开始时初始化状态文件」那一块的 12 个键。
# 只查「在不在」，不查「有没有内容」：customer_tier / project_dir 初始化时就是空串，
# Phase 0.2 才填；prewrite 要求非空等于逼模型提前编数据。
REQUIRED_FIELDS = ["schema_version", "session_id", "skill", "customer_tier", "project",
                   "project_dir", "current_phase", "started_at", "phases",
                   "checkpoints_passed", "checkpoints_failed", "tool_call_counts"]

# 合法枚举：SKILL.md 实际写入过的值。init 写 phase-0.1，各 Phase 完成时写 phase-1/2/3；
# Phase 0 的子步骤（0.1/0.2/0.3）在文档里有编号，一并放过，否则门禁会拦掉协议本身允许的值。
PHASE_ENUM = ["", "phase-0", "phase-0.1", "phase-0.2", "phase-0.3",
              "phase-1", "phase-2", "phase-3"]
TIER_ENUM = ["", "S", "M", "L"]
COUNT_KEYS = ["search", "Skill(lj-tech-radar)"]
# data_sources 是 Phase 0.3 按需追加的可选键（SKILL.md「状态持久化」那段），不在 init 块里 → 不做必填。
DS_STATUS_ENUM = ["connected", "pending", "skipped"]

# ── 旁路账本：计数的权威存放处（state 里的 tool_call_counts 降级成人类可读镜像）──
# 为什么加这一层（2026-10-04 promotion-2 的 industry 格实测到的真实缺陷）：计数躺在模型能任意读写的
# state JSON 里，任何「计数必须 ≥N」的判据都等于邀请模型去改数字而不是去做事 —— 一条合成 hook 载荷
# 就能把 search 从 13 推到 14。现在 count 模式每认到一次真实工具事件，就往
# <state-dir>/efficiency-calls.jsonl 追加一行（一行一条事件），判据以该账本为准；
# prewrite 拒绝把镜像写得比账本推导出的值大，也拒绝模型直接写这个账本文件。
# 没变的两条纪律：账本不存在/为空 → 这一层不判（fail-open，绝不反过来逼模型编检索）；
# 账本里有读不懂的行 → 整层不判，只在显式模式点名。镜像与账本不一致时点名「镜像与账本不符」，
# 两边都不悄悄取其中一个。
LEDGER_FILENAME = "efficiency-calls.jsonl"
LEDGER_KEYS = ("search", "Skill(lj-tech-radar)")
LEDGER_BASELINE_NOTE = ("账本建立时 state 里已有的镜像计数（旧版本或只拷技能目录的装法留下的），"
                        "不是本次记录到的真实工具事件，只作基线，以免把升级前的合法计数当成手写")

# validate.sh pretool 分支的命中规则（bash 实跑校准过）：
#   WebSearch / WebFetch → search；Bash 且 command 含子串 anysearch_cli → search；
#   Skill 且 tool_input.skill 恰好等于 lj-tech-radar → radar（前缀/后缀都算不命中）。
SEARCH_TOOLS = ("WebSearch", "WebFetch")
SEARCH_CLI_MARK = "anysearch_cli"
RADAR_SKILL_NAME = "lj-tech-radar"

# validate.sh 的 Phase case 阈值表。注意 phase-1 只强制搜索、phase-2 只强制雷达，
# 没有任何 Phase 同时要求两个；phase-3 及文档未列出的 phase 值 → 无阈值（bash 走 `*)` exit 0）。
PHASE_THRESHOLDS = {"phase-1": [("search", 1)], "phase-2": [("Skill(lj-tech-radar)", 1)]}

WARN_SEARCH_HEAD = "强制对标搜索"
WARN_RADAR_HEAD = "要求雷达验证"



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
        _GATE = GK.Gate(skill=SKILL_NAME, state_filename=STATE_FILENAME,
                        ledger_filename=LEDGER_FILENAME,
                        ledger_keys=LEDGER_KEYS,
                        ledger_baseline_note=LEDGER_BASELINE_NOTE,
                        count_of=count_for_increment,
                        tool_of=as_text,
                        mirror_of=count_for_increment,
                        fallback_of=count_for_threshold)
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
    if not tail and True:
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


def state_path():
    return G().state_path()


def read_file(path):
    return GK.read_text(path)


def read_json(text):
    return json.loads(text)


def stdin_json():
    """hook 载荷一律按字节读再显式 UTF-8 解，见文件头「编码纪律」。"""
    raw = sys.stdin.buffer.read()
    return json.loads(raw.decode("utf-8", "replace") or "{}")


def out_utf8():
    """Windows 上两个坑一起堵掉：编码（默认 cp936 会把中文 WARN 打成乱码或抛异常）
    与换行（默认把 \n 翻成 \r\n，而 bash heredoc 发的是 \n —— 逐字比对会假报警）。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except Exception:
            pass


def hook_exit():
    sys.exit(0)


def as_text(value):
    """validate.sh 对每个抽取值都做了 tr -d '\\r'（Windows 行尾兜底），这里同口径。"""
    if not isinstance(value, str):
        return ""
    return value.replace("\r", "")


# ── 计数层的取值口径（pretool 分支的 `// 0` + 实跑校准）──
# jq 的 `// 0`：null / false → 0；数字字符串 "3" → 原样带进 $((...)) 后算成 4；
# true / "abc" / 2.7 / 对象 / 数组 → bash 算术报错，整行短路，文件不写。
# 所以这里返回 None 表示「bash 在这一格写不动，Python 也必须写不动」。
def count_for_increment(value):
    if value is None or value is False:
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


# ── 阈值层的取值口径（posttool 分支的计数读取）──
# [ "$X" -lt 1 ] 拿到非数字时 builtin 报错 → 条件为假 → 不发警告（实跑：search="abc" 无警告）。
def count_for_threshold(doc, key):
    counts = doc.get("tool_call_counts")
    if not isinstance(counts, dict):
        counts = {}
    value = counts.get(key)
    if value is None or value is False:
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


# ─────────────────────────── 旁路账本（计数的权威存放处） ───────────────────────────

def ledger_path():
    return G().ledger_path()


def now_iso():
    return GK.now_iso()


def mirror_of(doc, key):
    """state 里那个人类可读镜像的取值（读不出整数返回 None，与 count_for_threshold 同口径）。"""
    return count_for_threshold(doc, key)


def ledger_summary():
    return G().ledger_summary()


def ledger_append(key, payload, doc):
    return G().ledger_append(key, payload, doc)


def judgement_counts(doc):
    return G().judgement_counts(doc)


def mirror_mismatches(doc, status, totals):
    return G().mirror_mismatches(doc, status, totals)


def counter_source(status):
    """显式模式里说明这次计数是从哪儿读的（别让人以为看的是手写数字）。"""
    if status == "ok":
        return "旁路账本 %s" % ledger_path()
    if status == "unreadable":
        return "state 镜像（%s 有读不懂的行，账本层不判）" % LEDGER_FILENAME
    return "state 镜像（没有 %s 账本可对照，不判手写）" % LEDGER_FILENAME


def counter_note(key, mirror, led, direction):
    return ("镜像与账本不符: tool_call_counts.%s 写 %s，账本记到 %s"
            % (key, mirror, led))


CHECK_KEYS_MSG = ("计数由 hook 记进旁路账本，手写无效：要做功不要改数字。确实缺检索就去补一次真检索"
                  "（WebSearch / WebFetch / anysearch CLI 都算；装了 hooks 时自动记账，"
                  "只拷技能目录安装时没有这层自动闸，得自己跑 `python scripts/gate.py count`）；"
                  "拿不到检索就把这条结论标成待确认，并明写「未检索到，以下为经验估算」，"
                  "不许把 tool_call_counts 改大来过闸。")


def check_counter_inflation(doc):
    return ["%s —— %s 账本：%s" % (counter_note(k, m, l), CHECK_KEYS_MSG, ledger_path())
            for k, m, l, _d in G().inflated(doc)]


def check_structure(doc):
    """只校验结构：字段齐不齐、枚举合法不合法。绝不掺「检索计数 ≥1」这类需要模型补动作的要求。"""
    errs = []
    if not isinstance(doc, dict):
        return ["顶层应为 JSON 对象（当前 %s）" % type(doc).__name__]

    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 应为 %s（当前 %s）"
                    % (SCHEMA_VERSION, doc.get("schema_version", "缺失")))
    if doc.get("skill") != SKILL_NAME:
        errs.append("skill 应为 %s（当前 %s）" % (SKILL_NAME, doc.get("skill", "缺失")))
    for f in REQUIRED_FIELDS:
        if f not in doc:
            errs.append("缺字段 %s（init 块 12 个键之一，SKILL.md 硬约束与状态管理）" % f)

    phase = doc.get("current_phase")
    if "current_phase" in doc and phase not in PHASE_ENUM:
        errs.append("current_phase 非法: %r（合法值：%s；SKILL.md:40 的 phase-X 是模板占位符，不是值）"
                    % (phase, "|".join([p for p in PHASE_ENUM if p] + ["\"\""])))
    tier = doc.get("customer_tier")
    if "customer_tier" in doc and tier not in TIER_ENUM:
        errs.append("customer_tier 非法: %r（合法值：\"\"|S|M|L，见 SKILL.md 0.2 档位锁定）" % (tier,))

    counts = doc.get("tool_call_counts")
    if not isinstance(counts, dict):
        errs.append("tool_call_counts 应为对象（当前 %s）" % type(counts).__name__)
    else:
        for k in COUNT_KEYS:
            if k not in counts:
                errs.append("tool_call_counts 缺键 %s" % k)
            else:
                v = counts[k]
                if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    errs.append("tool_call_counts.%s 应为非负整数（当前 %r）" % (k, v))

    for f in ("checkpoints_passed", "checkpoints_failed"):
        v = doc.get(f)
        if f in doc:
            if not isinstance(v, list):
                errs.append("%s 应为数组（当前 %s）" % (f, type(v).__name__))
            else:
                bad = [x for x in v if not isinstance(x, str)]
                if bad:
                    errs.append("%s 的元素应为字符串（发现 %r）" % (f, bad[:3]))
    if "phases" in doc and not isinstance(doc.get("phases"), dict):
        errs.append("phases 应为对象（当前 %s）" % type(doc.get("phases")).__name__)
    if "session_id" in doc and not isinstance(doc.get("session_id"), str):
        errs.append("session_id 应为字符串")
    if "started_at" in doc and not isinstance(doc.get("started_at"), str):
        errs.append("started_at 应为字符串（ISO 时间，SKILL.md 用 date -Iseconds）")

    ds = doc.get("data_sources")
    if ds is not None:
        if not isinstance(ds, list):
            errs.append("data_sources 应为数组（当前 %s）" % type(ds).__name__)
        else:
            for i, e in enumerate(ds):
                if not isinstance(e, dict):
                    errs.append("data_sources[%d] 应为对象" % i)
                    continue
                if "name" not in e:
                    errs.append("data_sources[%d] 缺字段 name" % i)
                st = e.get("status")
                if "status" in e and st not in DS_STATUS_ENUM:
                    errs.append("data_sources[%d] status 非法: %r（合法值：%s）"
                                % (i, st, "|".join(DS_STATUS_ENUM)))
                # method 只查类型不查枚举：SKILL.md:102 给的是「导出/API/MCP/文件/口述/搜索」，
                # 同文档 98 行的示例却写 "MCP"、正文里又叫「导出 CSV」，闭集口径本身不一致，
                # 拦下来只会逼模型改字而不是补数据。已作为协议问题上报。
                if "method" in e and not isinstance(e.get("method"), str):
                    errs.append("data_sources[%d] method 应为字符串" % i)
    return errs


def threshold_failures(doc):
    """Phase 强制工具阈值：只在显式校验模式里跑（prewrite 不跑，免得逼模型空跑一次没必要的检索凑数）。
    先看 skill 再看阈值——口径同 validate.sh 的 skill 门槛：不是本技能的账，bash 整体静默，Python 也不许
    替别人家发警告（结构层会另行报出 skill 不对，这一层只在「确实是本技能的账」时判计数）。
    计数以旁路账本为准，账本不可用时回退 state 镜像（同 bash 老口径，两边在无账本时逐字一致）。"""
    out = []
    if doc.get("skill") != SKILL_NAME:
        return out
    phase = doc.get("current_phase")
    if not isinstance(phase, str) or not phase:
        return out
    _status, _totals, values = judgement_counts(doc)
    for key, minimum in PHASE_THRESHOLDS.get(phase, []):
        actual = values.get(key)
        if actual is None:
            continue  # 与 bash 同口径：非数字计数比不了，不发警告
        if actual < minimum:
            out.append((key, minimum, actual))
    return out


def warn_block(kind, minimum, actual):
    """逐字复刻 validate.sh posttool 分支的两块 WARN（heredoc 原文，首行空行也留着）。"""
    if kind == "radar":
        return ("\n============================================\n"
                "⚠️  efficiency Phase 2 要求雷达验证\n"
                "============================================\n"
                "  强制工具: Skill(\"lj-tech-radar\")\n"
                "  已调用: %d 次 / 最少: %d 次\n"
                "  雷达调用次数不足。请对每个推荐工具调用雷达。\n"
                "============================================\n" % (actual, minimum))
    return ("\n============================================\n"
            "⚠️  efficiency Phase 1 强制对标搜索\n"
            "============================================\n"
            "  强制工具: 搜索 (至少 %d 次)\n"
            "  已调用: %d 次\n"
            "  对标搜索必须执行。不可用训练数据代替。\n"
            "  搜索关键词参考: references/search_templates.md\n"
            "============================================\n" % (minimum, actual))


def emit_warns(fails):
    out_utf8()
    for key, minimum, actual in fails:
        sys.stderr.write(warn_block("radar" if key.startswith("Skill(") else "search",
                                    minimum, actual))
        sys.stderr.flush()


# ── hook 模式：count（= bash pretool）──
BAD_JSON_MSG = "✘ %s 不是合法 JSON，无法判定状态，请重写该文件后再继续"


def mode_count():
    path = state_path()
    if not os.path.isfile(path):          # 无状态文件 → 静默放行（validate.sh pretool 分支前那一条）
        hook_exit()
    try:
        doc = read_json(read_file(path))
    except Exception:
        # 坏档不静默放行（对齐 validate.sh 的 JSON 合法性闸），但也不非零退出：
        # hook 模式报给模型看的是 stderr，退出码留给「闸自己没坏」这件事。
        out_utf8()
        sys.stderr.write(BAD_JSON_MSG % path + "\n")
        hook_exit()
    if doc.get("skill") != SKILL_NAME:    # 不是本技能的账 → 不判、不写（与 bash 的 skill 门槛同口径）
        hook_exit()

    payload = stdin_json()
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    tool = as_text(payload.get("tool_name"))
    hit = None
    if tool in SEARCH_TOOLS:
        hit = "search"
    elif tool == "Bash":
        if SEARCH_CLI_MARK in as_text(tool_input.get("command")):
            hit = "search"
    elif tool == "Skill":
        if as_text(tool_input.get("skill")) == RADAR_SKILL_NAME:
            hit = "radar"
    if not hit:
        hook_exit()
    key = COUNT_KEYS[1] if hit == "radar" else COUNT_KEYS[0]

    raw_counts = doc.get("tool_call_counts")
    if raw_counts is None:                            # jq 会把 null 当对象父节点补出来
        counts = {}
    elif isinstance(raw_counts, dict):
        counts = raw_counts
    else:
        hook_exit()                                   # 字符串/数组/数字：jq 写不动，bash 也没写
    base = count_for_increment(counts.get(key))
    if base is None:
        hook_exit()                                   # true / "abc" / 2.7：bash 卡算术，同样不写
    # 先追加旁路账本（权威存放处），再把 state 里那个镜像写成账本推导出的值。
    # 账本写不动（只读目录之类）就退回老的 +1 口径：闸自己出问题不许拦住使用者的活，也不许丢事件。
    new_value = base + 1
    if ledger_append(key, payload, doc):
        status, totals = ledger_summary()
        if status == "ok":
            new_value = totals[key]["total"]
    counts[key] = new_value
    doc["tool_call_counts"] = counts

    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    os.replace(tmp, path)
    hook_exit()


# ── hook 模式：prewrite（净新增结构闸，bash 版没有这一层）──
def target_is_state(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == STATE_FILENAME.lower()


def content_from_edit(tool_input):
    """Edit 没有整篇正文：在内存里套用 old→new 后校验，套不上就放行（改的不是这个文件的内容）。"""
    disk = tool_input.get("file_path") or tool_input.get("path")
    if not disk or not os.path.isfile(disk):
        return None
    current = read_file(disk)
    old = tool_input.get("old_string")
    if not isinstance(old, str) or old not in current:
        return None
    new = tool_input.get("new_string")
    return current.replace(old, new if isinstance(new, str) else "", 1)


def target_is_ledger(path):
    base = os.path.basename(str(path or "").replace("\\", "/")).lower()
    return base == LEDGER_FILENAME.lower()


def mode_prewrite():
    payload = stdin_json()
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        hook_exit()
    target = tool_input.get("file_path") or tool_input.get("path")
    if target_is_ledger(target):
        # 账本只由 count 模式（hooks 注册的那条命令）追加。模型能直接写它，计数层就白搭了。
        deny("计数账本 %s 由 hook 记账，不接受直接写入（新增、改写、删行都不行）。%s"
             % (LEDGER_FILENAME, CHECK_KEYS_MSG), headline="lj-efficiency-skill 门禁：%s 不是手写档案，未写入。"
             % LEDGER_FILENAME)
    if not target_is_state(target):
        hook_exit()                                   # 不是 state-efficiency.json，不归本闸管

    content = tool_input.get("content")
    if not isinstance(content, str):
        content = content_from_edit(tool_input)
    if content is None:
        hook_exit()

    try:
        doc = read_json(content)
    except Exception as exc:
        deny("JSON 不可解析: %s" % exc)
    errs = check_structure(doc)                       # 结构层照旧，不校验计数阈值
    counter_errs = check_counter_inflation(doc)       # 计数层：只拦「镜像比账本大」，账本不可用不判
    if not errs and not counter_errs:
        hook_exit()
    if counter_errs and not errs:
        deny("；".join(counter_errs[:4]),
             headline="lj-efficiency-skill 门禁：镜像与账本不符（把 state 里的计数改大了），未写入。")
    deny("；".join((counter_errs + errs)[:8]))


def deny(reason, headline=None):
    head = headline or ("lj-efficiency-skill 门禁：state-efficiency.json 结构不合法，未写入。"
                        "缺什么补什么（照 SKILL.md「硬约束与状态管理」的 init 块 12 个键来），"
                        "没有真实数据就留空串/空数组，不要为了让校验过而编档位、编计数。")
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": "%s问题：%s" % (head, reason)}}
    out_utf8()
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    hook_exit()                                       # deny 靠 JSON 表达，不靠非零退出码


# ── 显式模式：state（= bash posttool 的阈值层 + 本文件的结构层）──
def positional_args():
    """位置参数 = 除 --flag 之外的实参；--state-dir 的值是目录不是路径，不能当位置参数吃掉。"""
    out, skip = [], False
    for a in sys.argv[2:]:
        if skip:
            skip = False
            continue
        if a == "--state-dir":
            skip = True
            continue
        if a.startswith("--"):
            continue
        out.append(a)
    return out


def mode_state(hook_mode=False):
    """hook_mode=True 表示是用旧名字 posttool 调进来的：报警照发、结论照打，但退出码归 0，
    与 validate.sh 坏档闸那里的分工一致（pretool|posttool 不裸退非零，显式模式才必须 exit 1）。"""
    args = positional_args()
    explicit = bool(args)
    path = args[0] if explicit else state_path()
    if not os.path.isfile(path):
        out_utf8()
        if explicit:
            # 指名要校验的文件不存在，静默通过等于伪造结论
            sys.stdout.write("✘ 指定的文件不存在: %s\n" % path)
            sys.exit(1)
        sys.stdout.write("✔ 状态文件不存在（会话未开始），跳过校验: %s\n" % path)
        hook_exit()                                   # validate.sh:10 口径：默认路径没有就放行

    fails = []
    try:
        doc = read_json(read_file(path))
    except Exception as exc:
        out_utf8()
        sys.stderr.write(BAD_JSON_MSG % path + "\n")   # 与 bash 同一个流、同一句话
        sys.stdout.write("✘ JSON 不可解析: %s\n" % exc)
        sys.stdout.write("✘ 存在校验失败\n")
        sys.stdout.flush()
        sys.exit(0 if hook_mode else 1)

    errs = check_structure(doc)
    status, totals, values = judgement_counts(doc)
    fails = threshold_failures(doc)
    mismatches = mirror_mismatches(doc, status, totals)
    inflated = [m for m in mismatches if m[3] == "inflated"]
    behind = [m for m in mismatches if m[3] == "behind"]
    out_utf8()
    phase = doc.get("current_phase")

    def show(v):
        return "（非数字，比不了）" if v is None else v

    sys.stdout.write("✔ phase: %s | search: %s | radar: %s\n"
                     % (phase if phase else "（空）",
                        show(values.get(COUNT_KEYS[0])),
                        show(values.get(COUNT_KEYS[1]))))
    sys.stdout.write("· 计数来源: %s\n" % counter_source(status))
    if status == "unreadable":
        sys.stdout.write("· %s 里有读不懂的行 → 计数层本次不判（fail-open），"
                         "阈值与手写检查都按 state 镜像走\n" % LEDGER_FILENAME)
    for key, mirror, led, _direction in inflated:
        errs.append("%s —— 以账本为准。%s" % (counter_note(key, mirror, led, "inflated"),
                                            CHECK_KEYS_MSG))
    for key, mirror, led, _direction in behind:
        # 允许的方向（重新初始化 / 换机器只拷了 state），只点名不判失败，别反过来逼模型补检索
        sys.stdout.write("· %s —— 镜像比账本小，按账本读；要改写镜像就对齐账本，不要把数字改大\n"
                         % counter_note(key, mirror, led, "behind"))
    for e in errs:
        sys.stdout.write("✘ %s\n" % e)
    if fails:
        sys.stdout.write("✘ Phase 强制工具阈值未达 %d 项\n" % len(fails))
    sys.stdout.flush()
    emit_warns(fails)                                 # 与 bash 同一段 WARN 文本、同一个流
    if errs or fails:
        out_utf8()
        sys.stdout.write("✘ 存在校验失败\n")
        sys.stdout.flush()
        sys.exit(0 if hook_mode else 1)   # hook 调法(posttool)只报不拦，显式 state 给非零码
    sys.stdout.write("✔ %s 校验通过\n" % os.path.basename(path))
    sys.exit(0)


MODE_ALIASES = {"pretool": "count", "posttool": "state"}
USAGE = ("用法: gate.py prewrite|count[=pretool]|state[=posttool] [路径] [--state-dir 目录]\n"
         "      gate.py atoms [输入] [旗标]  显式复核知识原子层 references/atoms-*.jsonl，或复核一份对外产物的引用回指\n"
         "        位置参数按扩展名分档：.jsonl = 原子层本身；别的文件 = 产物。要明说就用 --as-atoms / --as-doc。\n"
         "        旗标：--atoms <文件.jsonl>（可重复）--kb-dir <目录> --kb-prefix <前缀> --expect-reject <坏样本目录>\n"
         "              --strict --as-of YYYY-MM-DD --allow-empty。判据只在 lj-skills/scripts/atoms_check.py 一处，\n"
         "              本模式只载入与出声，不复制规则。")

# ───────────────────────── 原子层复核：gate.py atoms ─────────────────────────
# 判据（缺字段 / 逐字回指 / 把单方自报讲成行业普遍 / 空层 / 编号形状）只写在
# lj-skills/scripts/atoms_check.py 一处。这一模式不复制任何一条判定：两条线各写一份迟早会分叉，
# 而分叉之后同一层料在两个技能里给出不同结论，使用者分不清该信谁。
ATOM_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATOM_LINE = "efficiency"
AS_OF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ATOM_VALUE_FLAGS = ("--kb-dir", "--atoms", "--expect-reject", "--kb-prefix", "--as-of", "--state-dir",
                    "--line")


def atoms_check_path():
    """定位套件里唯一那份共用判据：环境变量 LJ_ATOMS_CHECK > 兄弟目录 lj-skills > 常见安装根。"""
    env = os.environ.get("LJ_ATOMS_CHECK")
    if env and os.path.isfile(env):
        return env
    suite = os.path.dirname(ATOM_SKILL_DIR)
    cand = os.path.normpath(os.path.join(suite, "lj-skills", "scripts", "atoms_check.py"))
    if os.path.isfile(cand):
        return cand
    for root in (os.path.join(os.path.expanduser("~"), ".agents", "skills"), os.path.join(os.path.expanduser("~"), ".qoder", "skills"), os.path.join(os.path.expanduser("~"), ".claude", "skills"), os.path.join(".agents", "skills"), os.path.join(".qoder", "skills")):
        cand = os.path.normpath(os.path.join(root, "lj-skills", "scripts", "atoms_check.py"))
        if os.path.isfile(cand):
            return cand
    return None


def load_atoms_check():
    path = atoms_check_path()
    if not path:
        return None, None
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("lj_atoms_check_eff_gate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception:
        return None, path
    for needed in ("validate", "count_by_class", "load_atom_index", "check_cited_lines",
                   "get_profile", "atom_files", "run_fixtures"):
        if not hasattr(module, needed):
            return None, path
    return module, path


def _atoms_tail_args():
    return sys.argv[2:]


def atom_flag_present(name):
    return name in _atoms_tail_args()


def atom_flag_value(name):
    a = _atoms_tail_args()
    for i, x in enumerate(a):
        if x == name and i + 1 < len(a):
            return a[i + 1]
        if x.startswith(name + "="):
            return x.split("=", 1)[1]
    return None


def atom_flag_values(name):
    a, out = _atoms_tail_args(), []
    for i, x in enumerate(a):
        if x == name and i + 1 < len(a):
            out.append(a[i + 1])
        elif x.startswith(name + "="):
            out.append(x.split("=", 1)[1])
    return out


def atom_positional():
    out, skip = [], False
    for x in _atoms_tail_args():
        if skip:
            skip = False
            continue
        if x in ATOM_VALUE_FLAGS:
            skip = True
            continue
        if x.startswith("--"):
            continue
        out.append(x)
    return out


def atoms_input_kind(pos):
    """位置参数是 .jsonl 就按「原子层」校，是别的文件就按「对外产物」校引用回指。
    --as-atoms / --as-doc 显式覆盖，两个同时给算用法错 —— 靠猜就会把真原子层当产物逐行核词表。"""
    both = atom_flag_present("--as-atoms") and atom_flag_present("--as-doc")
    if both:
        return "conflict"
    if atom_flag_present("--as-atoms"):
        return "atoms"
    if atom_flag_present("--as-doc"):
        return "doc"
    base = os.path.basename(pos).lower() if pos else ""
    return "atoms" if base.endswith(".jsonl") else "doc"


def mode_atoms():
    va, va_path = load_atoms_check()
    out_utf8()
    if va is None:
        print(u"✘ 载不到共用判据 lj-skills/scripts/atoms_check.py（LJ_ATOMS_CHECK、兄弟目录、"
              u"~/.agents/skills、~/.qoder/skills、~/.claude/skills 都试过）—— 本模式不复制一份判据顶上去："
              u"两处各判一次迟早分叉。补齐套件后重跑。")
        sys.exit(1)
    line = atom_flag_value("--line") or ATOM_LINE
    try:
        prof = va.get_profile(line)
    except Exception as exc:
        print(u"✘ --line %r 不是已知档位（可选：%s）：%s"
              % (line, u"/".join(sorted(va.LINE_PROFILES)), exc))
        sys.exit(2)
    as_of = atom_flag_value("--as-of")
    if as_of and not AS_OF_RE.match(as_of):
        print(u"✘ --as-of 要写成 YYYY-MM-DD（显式给日期才算过期，不给就不读今天）：%s" % as_of)
        sys.exit(2)
    kb_directory = os.path.abspath(atom_flag_value("--kb-dir")
                                   or os.path.join(ATOM_SKILL_DIR, prof["kb_dir_rel"]))
    kb_prefix = atom_flag_value("--kb-prefix")
    kb_prefix = prof["kb_prefix"] if kb_prefix is None else kb_prefix
    named = list(atom_flag_values("--atoms"))
    pos = atom_positional()
    kind = atoms_input_kind(pos[0] if pos else "")
    if kind == "doc" and not pos:
        kind = "atoms"          # 没点名输入就是只校原子层本身，别把空字符串当产物路径
    if kind == "conflict":
        print(u"✘ --as-atoms 与 --as-doc 不能同时给：一次只验一种输入。")
        sys.exit(2)
    if kind == "atoms" and pos and pos[0] not in named:
        named.append(pos[0])
    if atom_flag_present("--as-doc") and not pos:
        print(u"✘ --as-doc 要求点名一份产物（它没有默认值，缺参数不猜）。")
        sys.exit(2)
    if kind == "doc" and pos and not os.path.isfile(pos[0]):
        print(u"✘ 指定的产物文件不存在：%s" % pos[0])
        sys.exit(1)

    print(u"✔ 判据来源：%s" % va_path)
    print(u"✔ 档位：%s ｜ 原子层目录：%s ｜ 文件前缀：%s ｜ 编号形状：%s"
          % (prof["label"], kb_directory, kb_prefix or u"（不限）",
             prof["id_shape"] or u"不判"))

    layer_files = named if named else va.atom_files(kb_directory, kb_prefix)
    if not layer_files:
        print(u"✘ 找不到原子层：%s/%s*.jsonl —— 没有料不等于校验通过。" % (kb_directory, kb_prefix or u""))
        sys.exit(1)
    material_cache = {}
    allow_empty = atom_flag_present("--allow-empty")
    errors, notes, legacy, _loaded = va.validate(layer_files, ATOM_SKILL_DIR, profile=line,
                                                 material_cache=material_cache,
                                                 strict_legacy=atom_flag_present("--strict"),
                                                 as_of=as_of, allow_empty=allow_empty)
    counts = va.count_by_class(errors)
    print(u"✔ 原子层：%d 个文件（另有 %d 条旧格式只登记）" % (len(layer_files), len(legacy)))
    if allow_empty:
        print(u"⚠ --allow-empty：这一层一条可读条目都没有也放行 —— 那是 hook 路径的纪律，"
              u"显式复核请去掉这个旗标")
    for e in errors:
        print(u"✘ 原子层自身不合格 [%s] %s：%s" % (e.get(u"id"), e[u"class"], e[u"msg"]))
    for n in notes:
        print(u"· %s" % n)

    fixture_failures = []
    fix_dir = atom_flag_value("--expect-reject")
    if fix_dir:
        _fl, fixture_failures = va.run_fixtures(fix_dir, ATOM_SKILL_DIR, False, material_cache, profile=line)
        for ff in fixture_failures:
            print(u"✘ 坏样本没按预期被拒：%s" % ff)

    if errors or fixture_failures:
        print(u"✘ 原子层校验未通过（缺字段 %d、取值非法 %d、逐字回指失败 %d、基准判定 %d、"
              u"账目或编号 %d、空层 %d）"
              % (counts.get(u"MISSING_FIELD", 0), counts.get(u"BAD_ENUM", 0),
                 counts.get(u"VERBATIM", 0), counts.get(u"BENCHMARK", 0),
                 counts.get(u"BOOKKEEPING", 0), counts.get(u"EMPTY_LAYER", 0)))
        sys.exit(3 if fixture_failures and not errors else 1)
    print(u"✔ 原子层校验通过（必填字段齐、每条效果句能在素材层逐字找到、没有把单方记载讲成行业普遍、"
          u"编号合形状、这一层不是空的）")

    if kind != "doc":
        if not pos:
            print(u"· 没点名产物，只校了原子层本身。要复核一份对外产物的回指："
                  u"gate.py atoms <产物.md>")
        sys.exit(0)

    index, unreadable = va.load_atom_index(kb_directory, kb_prefix, paths=named or None)
    for u in unreadable:
        print(u"✘ 原子层里有读不懂的行：%s" % u)
    cite_errors, cite_notes, cited = va.check_cited_lines(
        read_file(pos[0]), index, ATOM_SKILL_DIR, profile=line)
    print(u"✔ 产物 %s：引用到 %d 条原子%s"
          % (os.path.basename(pos[0]), len(cited),
             u"（%s）" % u"、".join(sorted(cited)) if cited else u"（没引用同行案例）"))
    for n in cite_notes:
        print(u"%s" % n)
    for e in cite_errors:
        print(u"✘ %s" % e)
    if cite_errors or unreadable:
        print(u"✘ 回指校验有失败项（%d 处）" % (len(cite_errors) + len(unreadable)))
        sys.exit(1)
    print(u"✔ 回指校验通过：给的每条同行案例都能回指到原子层里的某一条")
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


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "query":
        _run_query_cli("efficiency", sys.argv[2:])
    if GK is None:
        gatekit_missing_exit()
    raw_mode = sys.argv[1] if len(sys.argv) > 1 else "pretool"   # validate.sh:8 同款默认
    mode = MODE_ALIASES.get(raw_mode, raw_mode)
    if mode in ("prewrite", "count"):
        # hook 模式：本脚本自己的任何异常一律静默 exit 0，闸坏了不能拦住使用者的活
        try:
            (mode_prewrite if mode == "prewrite" else mode_count)()
        except SystemExit:
            raise
        except Exception:
            hook_exit()
    elif mode == "state":
        try:
            mode_state(hook_mode=(raw_mode == "posttool"))
        except SystemExit:
            raise
        except Exception as exc:
            # 显式模式同样不能因为自己崩了就报「通过」：报异常并以非零退出
            out_utf8()
            sys.stdout.write("✘ 校验器异常: %s\n" % exc)
            sys.exit(1)
    elif mode == "atoms":
        try:
            mode_atoms()
        except SystemExit:
            raise
        except Exception as exc:
            out_utf8()
            sys.stdout.write(u"✘ 原子层校验器异常：%s —— 这不是通过。\n" % exc)
            sys.exit(1)
    else:
        out_utf8()
        sys.stdout.write(USAGE + "\n")
        sys.exit(2)


if __name__ == "__main__":
    main()
