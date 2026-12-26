#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gatekit.py — 六个 gate.py 共用的门禁内核：旁路账本协议 + 载荷读取 + 调度与退出码策略。

为什么有这个文件（2026-10-13 实测，不是猜）：六个 gate.py 合计 6421 行，逐字相同的长行只有
12 行——重复不在复制粘贴层面，在「行为」层面。旁路账本（ledger_summary / ledger_append /
judgement_counts / mirror_mismatches / check_counter_inflation）在 efficiency、industry、
product、proposal 四条线各写了一遍：同名字段、同状态机（absent|empty|unreadable|ok）、
同 baseline 行形状，只有取值助手名和报错文案不同。协议出一次 bug 要改四处，而且确实已经漂了：
计数取值口径三份用 `^-?\\d+$`、一份用裸 `int()`（于是 "+3" 与 "3_000" 在两条线算计数、
在另两条线算坏数据）；tool_name 是非字符串时三份 str()、一份给空串。本文件把协议收进一处，
各条线只留自己的判定文案与检查项。

什么没进内核（刻意的，别往回加）：
  · 给人看的文案：usage、deny 理由、counter_note / CHECK_KEYS_MSG 的措辞。各条线口径不同，
    抽进来只会把内核变成一堆 if flag。内核返回 (key, mirror, ledger, direction) 这种事实，
    怎么说由 gate 决定。
  · 一页纸 / 完整报告 / state 的业务检查，原子层复核，全部留在各 gate。
  · 模式名、旗标清单、默认模式、别名表：放在调用方传的 spec 里，内核不认识任何具体模式。

退出码纪律（内核唯一一条策略，六条线都靠它）：
  hook 档：脚本自身任何异常一律 exit 0 放行——闸自己坏了不许拦住使用者的活。
  显式档：必须给结论。异常 → 打印一行「做完了吗」的坏消息 + 非零；静默通过等于伪造结论。
  failopen 档：显式调用但沿用 bash 老口径（validate.sh 里那几条「默认文件不在就放行」），
              异常静默 exit 0。哪条线哪一档由 spec 指名，内核不猜。

载入方式：各 gate 用自带的 gatekit_path() 解析器 import 本文件（和 atoms_check.py 同一条
解析链：环境变量 > 兄弟目录 lj-skills/scripts > 三个常见安装根目录）。引导解析器必须在
内核外面，没法再下沉——那是本文件唯一允许的重复。

编码纪律（这台机器上踩过）：stdin 载荷按字节读再 utf-8 解码（Windows 默认 cp936 会把含中文
的载荷解失败，然后被 fail-open 静默放行，门禁看着在跑其实什么都没判）；写 stdout 前
reconfigure(encoding="utf-8")；写文件先 tmp 再 os.replace 原子换。
"""

import io
import json
import os
import re
import sys
import time

HOOK = "hook"            # 异常 → 静默 exit 0
EXPLICIT = "explicit"    # 异常 → 打印 + 非零
FAILOPEN = "failopen"    # 异常 → 静默 exit 0（显式调用，但沿用 bash「拿不到就不判」）
PASSTHROUGH = "raw"      # 异常原样冒出去——只给「这条线原本就是这么写的」保留，别新增


def count_value(value):
    """账本/镜像取值的缺省口径：None/false→0、整数→原值、纯数字串→整数，其余返回 None（不判）。

    "+3" / "3_000" 一律按坏数据「不判」——这是 proposal/product/industry 三条线原本一致的写法。
    efficiency 那条线刻意跟 bash 的 $((...)) 对齐（那边 "+3"→4 能算），它自带 count_of 传进来；
    口径不该由内核统一：内核统一的是状态机，不是「这条线的 bash 兄弟会怎么算」。
    """
    if value is None or value is False:
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.match(r"^-?\d+$", value.strip()):
        return int(value.strip())
    return None


EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2


def utf8_stdout(stream=None):
    try:
        (stream or sys.stdout).reconfigure(encoding="utf-8")
    except Exception:
        pass


def write_utf8(stream, text):
    """往流里写中文。控制台是 GBK 时 print 会直接 UnicodeEncodeError（industry/radar 都踩过），
    所以先 reconfigure，拿不到 .buffer 时退回编码成 UTF-8 字节再写。"""
    utf8_stdout(stream)
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        try:
            buf.write(text.encode("utf-8"))
            buf.flush()
            return
        except Exception:
            pass
    try:
        stream.write(text)
    except Exception:
        try:
            stream.write(text.encode("utf-8", "replace").decode("ascii", "replace"))
        except Exception:
            pass


def text_of(value):
    """载荷里取字符串字段：等价 jq -r '... // ""' | tr -d '\\r'。只去 \\r，不裁其余空白。"""
    if value is None or value is False:
        return ""
    if isinstance(value, str):
        return value.replace("\r", "")
    if isinstance(value, bool):
        return "true"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int,)):
        return str(value)
    return ""


def now_iso():
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%S%z")
    except Exception:
        return ""


def read_text(path):
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def token_stream(argv, value_flags):
    """按顺序过一遍 argv，标出哪些 token 是「旗标的取值」。纯函数版：
    有的技能线（career / efficiency 的 atoms 分支）自带一份旗标清单，不共用 Gate 的那份，
    让它们把清单当参数传进来，而不是各自再抄一遍这个循环。"""
    out, is_value = [], False
    vf = set(value_flags)
    for a in argv:
        if is_value:
            out.append((a, True))
            is_value = False
            continue
        if a in vf:
            out.append((a, False))
            is_value = True
            continue
        out.append((a, False))
    return out


def bare_tokens_in(argv, value_flags):
    return [t for t, is_value in token_stream(argv, value_flags)
            if not is_value and not t.startswith("-")]


def unknown_flags_in(argv, value_flags, known_flags):
    kv, known = set(value_flags), set(known_flags)
    out, expecting_value = [], False
    for a in argv:
        if expecting_value:
            expecting_value = False
            continue
        if a in kv:
            expecting_value = True
            continue
        if a.startswith("-") and a not in known:
            out.append(a)
    return out


def flag_value_in(argv, name):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def flag_values_in(argv, name):
    out, expecting = [], False
    for a in argv:
        if expecting:
            out.append(a)
            expecting = False
            continue
        if a == name:
            expecting = True
    return out


def payload_text(payload, keys):
    """沿一条键路径取载荷字段（等价 jq -r '.a.b // ""' | tr -d '\\r'）。"""
    cur = payload
    for key in keys:
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(key)
    return text_of(cur)


def write_text_atomic(path, text):
    directory = os.path.dirname(path)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


class Gate(object):
    """一条技能线的门禁内核实例。spec 是纯数据，字段都在下面注释里；缺省值按四数线（proposal/
    product/industry/efficiency）的公共形状给。"""

    def __init__(self, skill, state_filename="", ledger_filename="",
                 ledger_keys=(), ledger_baseline_note="",
                 value_flags=(), bool_flags=(), state_dir_env="LJ_STATE_DIR",
                 ledger_ts=None, count_of=None, tool_of=None, mirror_of=None,
                 fallback_of=None, state_dir_default=None):
        self.skill = skill
        self.state_filename = state_filename
        self.ledger_filename = ledger_filename
        self.ledger_keys = tuple(ledger_keys)
        self.ledger_baseline_note = ledger_baseline_note
        # --state-dir 带值：它后面那个 token 是目录，不是位置参数、也不是模式名（proposal 原形状）
        self.value_flags = tuple(value_flags) + ("--state-dir",)
        self.bool_flags = tuple(bool_flags)
        self.known_flags = self.value_flags + self.bool_flags
        self.state_dir_env = state_dir_env
        # 档案根目录的兜底值：五条线是 ~/.lj-skills，tech-radar 是技能自己那个目录
        # （radar.json 就住在那儿）。这个差异是既成的装配事实，内核照着传，不强行统一。
        self.state_dir_default = state_dir_default
        self._ledger_ts = ledger_ts          # 测试可注入，让同一夹具跑两次逐字节一致
        # 取值口径可注入：内核统一的是账本状态机，不是「这条线的 bash 兄弟怎么算」。
        # efficiency 那条线的镜像计数要跟 $((...)) 对齐（"+3" 在那边算 3），它把自己的
        # count_for_increment / count_for_threshold 传进来；其余四条线用缺省的严格口径。
        self.count_of = count_of or count_value
        self.tool_of = tool_of or text_of
        self.mirror_of = mirror_of or self.count_of
        # 账本读不到时回退 state 镜像的口径：efficiency 那边是「阈值口径」（按 doc+key 取，
        # 对齐 bash 的 [ -lt ]），与它比对镜像用的「自增口径」不是同一个函数，所以分开注入。
        self.fallback_of = fallback_of
        self.mode = None                     # run() 期间填：别名解析后的模式名
        self.raw_mode = None                 # run() 期间填：调用方写出来的那个词

    # ── 路径与载荷 ──

    def state_dir(self):
        argv = sys.argv[1:]
        if "--state-dir" in argv:
            i = argv.index("--state-dir")
            if i + 1 < len(argv):
                return argv[i + 1]
        for a in argv:
            # product 那条线一直收 --state-dir=DIR 这种写法，收进内核统一处理
            if a.startswith("--state-dir="):
                return a.split("=", 1)[1]
        env = os.environ.get(self.state_dir_env)
        if env:
            return env
        if self.state_dir_default is not None:
            return self.state_dir_default() if callable(self.state_dir_default) \
                else self.state_dir_default
        return os.path.join(os.path.expanduser("~"), ".lj-skills")

    def is_state_path(self, path):
        """统一大小写不敏感匹配 state 文件名（防 Windows NTFS 大小写绕过）。"""
        if not self.state_filename:
            return False
        base = os.path.basename(str(path or "").replace("\\", "/")).lower()
        return base == self.state_filename.lower()

    def is_ledger_path(self, path):
        """统一大小写不敏感匹配旁路账本文件名（防 Windows NTFS 大小写绕过）。"""
        if not self.ledger_filename:
            return False
        base = os.path.basename(str(path or "").replace("\\", "/")).lower()
        return base == self.ledger_filename.lower()

    def state_path(self):
        return os.path.join(self.state_dir(), self.state_filename)

    def ledger_path(self):
        return os.path.join(self.state_dir(), self.ledger_filename)

    def stdin_payload(self):
        raw = sys.stdin.buffer.read()
        return json.loads(raw.decode("utf-8", "replace") or "{}")

    # ── 旁路账本：计数的权威存放处 ──
    # state 里的 tool_call_counts 是模型能任意读写的 JSON，任何「计数 ≥N」的判据都等于邀请它
    # 改数字而不是去做事；账本只由 count（hook）追加，判据以账本为准。四条纪律都在下面三段里：
    #   · 第一次建账本先给 state 里已有的正整数镜像补一条 kind=baseline 行——旧档案/无 hook
    #     装法留下的合法计数不该被当成手写；baseline 行明确写着它不是真实事件。
    #   · 账本不存在 / 没有一行有效记录 / 有读不懂的行 → 整层不判（fail-open）。
    #   · 镜像比账本大＝改数字，prewrite 拦；比账本小是允许的方向，只点名不拦。
    #   · 写不动只返回 False：账本层自己出问题不许拦住使用者的活，也不许把事件丢掉。

    def ledger_summary(self):
        path = self.ledger_path()
        if not path or not os.path.isfile(path):
            return "absent", {}
        try:
            lines = read_text(path).splitlines()
        except Exception:
            return "unreadable", {}
        events, baselines, bad, seen = {}, {}, 0, 0
        for line in lines:
            text = line.strip()
            if not text:
                continue
            seen += 1
            try:
                item = json.loads(text)
            except Exception:
                bad += 1
                continue
            if not isinstance(item, dict) or item.get("kind") not in ("event", "baseline"):
                bad += 1
                continue
            key = item.get("key")
            if not isinstance(key, str) or key not in self.ledger_keys:
                bad += 1
                continue
            if item["kind"] == "event":
                events[key] = events.get(key, 0) + 1
            else:
                n = self.count_of(item.get("count"))
                if n is None or n < 0:
                    bad += 1
                    continue
                baselines[key] = max(baselines.get(key, 0), n)
        if bad:
            return "unreadable", {}
        if not seen:
            return "empty", {}
        totals = {}
        for key in self.ledger_keys:
            totals[key] = {"events": events.get(key, 0), "baseline": baselines.get(key, 0),
                           "total": events.get(key, 0) + baselines.get(key, 0)}
        return "ok", totals

    def ledger_append(self, key, payload, doc):
        path = self.ledger_path()
        if not path:
            return False
        ts = self._ledger_ts() if callable(self._ledger_ts) else (self._ledger_ts or now_iso())
        lines = []
        try:
            counts = doc.get("tool_call_counts") if isinstance(doc, dict) else None
            if not os.path.isfile(path):
                for k in self.ledger_keys:
                    mirror = self.count_of(counts.get(k) if isinstance(counts, dict) else None)
                    if mirror is not None and mirror > 0:
                        lines.append(json.dumps({"ts": ts, "kind": "baseline", "key": k,
                                                 "count": mirror, "skill": self.skill,
                                                 "note": self.ledger_baseline_note},
                                                ensure_ascii=False))
            entry = {"ts": ts, "kind": "event", "key": key, "skill": self.skill,
                     "tool": self.tool_of(payload.get("tool_name")),
                     "session_id": (doc.get("session_id") if isinstance(doc, dict)
                                    and isinstance(doc.get("session_id"), str) else ""),
                     "has_tool_response": bool(payload.get("tool_response"))}
            lines.append(json.dumps(entry, ensure_ascii=False))
            directory = os.path.dirname(path)
            if directory and not os.path.isdir(directory):
                os.makedirs(directory, exist_ok=True)
            with io.open(path, "a", encoding="utf-8", newline="\n") as fh:
                for line in lines:
                    fh.write(line + "\n")
            return True
        except Exception:
            return False

    def judgement_counts(self, doc):
        """判据用的计数：账本可用（ok）以账本为准，否则回退 state 镜像（fail-open）。"""
        status, totals = self.ledger_summary()
        raw = doc.get("tool_call_counts") if isinstance(doc, dict) else None
        raw = raw if isinstance(raw, dict) else {}
        values = {}
        for key in self.ledger_keys:
            if status == "ok":
                values[key] = totals[key]["total"]
            elif self.fallback_of is not None:
                values[key] = self.fallback_of(doc, key)
            else:
                values[key] = self.mirror_of(raw.get(key))
        return status, totals, values

    def mirror_mismatches(self, doc, status, totals):
        """[(key, 镜像, 账本, "inflated"|"behind")]。账本不可用时一律不判。"""
        if status != "ok":
            return []
        raw = doc.get("tool_call_counts") if isinstance(doc, dict) else None
        out = []
        for key in self.ledger_keys:
            if not isinstance(raw, dict) or key not in raw:
                continue
            mirror = self.mirror_of(raw.get(key))
            if mirror is None:
                continue                      # 非整数由结构层报，这里不重复判
            led = totals[key]["total"]
            if mirror > led:
                out.append((key, mirror, led, "inflated"))
            elif mirror < led:
                out.append((key, mirror, led, "behind"))
        return out

    def inflated(self, doc):
        """prewrite 用：镜像比账本大的那些格。账本不可用一律空（fail-open）。"""
        status, totals, _ = self.judgement_counts(doc)
        return [item for item in self.mirror_mismatches(doc, status, totals)
                if item[3] == "inflated"]

    # ── argv ──
    # 带值旗标后面的那个 token 是它的取值，不能当位置参数，也不能当未知旗标。
    # 上一版 proposal 只处理 --state-dir/--kb-dir，于是 `atoms x.jsonl --atoms y.jsonl`
    # 把 y.jsonl 当成了产物路径——调用方怎么都没法显式说清「这一份是原子层」。

    def _token_stream(self):
        return token_stream(sys.argv[1:], self.value_flags)

    def bare_tokens(self):
        return bare_tokens_in(sys.argv[1:], self.value_flags)

    def positionals(self, mode_names=()):
        """全部「既不是旗标也不是模式名」的裸 token，按出现顺序。
        有的线要第二个位置参数（industry/career/radar 的 explicit 路径），所以给列表版。"""
        names = set(mode_names)
        return [t for t in self.bare_tokens() if t not in names]

    def positional(self, mode_names=()):
        """路径 = 第一个既不是旗标也不是模式名的裸 token；旗标放在模式名前后都认。"""
        found = self.positionals(mode_names)
        return found[0] if found else None

    def unknown_flags(self):
        return unknown_flags_in(sys.argv[1:], self.value_flags, self.known_flags)

    def flag_present(self, name):
        return name in sys.argv[1:]

    def flag_value(self, name):
        return flag_value_in(sys.argv[1:], name)

    def flag_values(self, name):
        return flag_values_in(sys.argv[1:], name)

    # ── hook 出口 ──

    def hook_exit(self):
        sys.exit(0)

    def deny(self, reason, hook_event="PreToolUse"):
        out = {"hookSpecificOutput": {"hookEventName": hook_event,
                                      "permissionDecision": "deny",
                                      "permissionDecisionReason": reason}}
        utf8_stdout()
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
        sys.stdout.flush()
        self.hook_exit()

    # ── 调度与退出码策略 ──

    def resolve_mode(self, mode_names, default_mode, aliases=None, scan=False):
        """scan=True：模式名可以出现在旗标之后（proposal 形状）。
        scan=False：第一个裸 token 就是模式名（其余五条线）。"""
        tokens = self.bare_tokens() if scan else [t for t in self.bare_tokens()[:1]]
        if scan:
            for t in tokens:
                if t in mode_names:
                    mode = t
                    break
            else:
                return default_mode if not tokens else None
        else:
            mode = tokens[0] if tokens else default_mode
        if mode is None:
            return None
        return (aliases or {}).get(mode, mode)

    def run(self, handlers, kinds, mode_names=None, default_mode=None, aliases=None,
            scan=False, usage=None, usage_stream="stdout", usage_rc=EXIT_USAGE,
            reject_unknown=True, exc_msg=None, exc_rc=EXIT_FAIL, unmatched=None):
        """按 spec 分派。kinds 把每个模式标成 HOOK / EXPLICIT / FAILOPEN，退出码由档位决定，
        不由模式名决定——「显式传的旗标不许被静默忽略」和「闸坏了不许拦住使用者的活」
        这两条因此在六条线里同口径。
        exc_rc 给显式档异常时的退出码（int 或 callable(mode, exc) -> int）：industry 那条线
        「没指名路径时按老 bash 口径放行」，靠这一个参数表达，不用为它开一档新策略。"""
        mode = self.resolve_mode(mode_names or tuple(handlers.keys()), default_mode,
                                 aliases, scan)
        if mode is None or mode not in handlers:
            if unmatched is not None:
                unmatched(mode)
                raise SystemExit(usage_rc)
            if usage is not None:
                if usage_stream == "stderr":
                    utf8_stdout(sys.stderr)
                    usage(sys.stderr)
                else:
                    utf8_stdout()
                    usage(sys.stdout)
            else:
                utf8_stdout()
            raise SystemExit(usage_rc)
        self.raw_mode = self.bare_tokens()[0] if self.bare_tokens() else default_mode
        self.mode = mode
        kind = kinds.get(mode, EXPLICIT)
        reject = (reject_unknown if isinstance(reject_unknown, bool)
                  else mode in reject_unknown)
        if kind == EXPLICIT and reject:
            bad = self.unknown_flags()
            if bad:
                utf8_stdout()
                print(u"✘ 不认识的旗标: %s" % " ".join(bad))
                if usage is not None:
                    usage(sys.stdout)
                raise SystemExit(EXIT_USAGE)
        try:
            handlers[mode]()
        except SystemExit:
            raise
        except BaseException as exc:
            if kind in (HOOK, FAILOPEN):
                self.hook_exit()
            if kind == PASSTHROUGH:
                raise                  # 这条线原本的口径：回溯直接冒出去，不粉饰
            utf8_stdout()
            if exc_msg is not None:
                line = exc_msg(mode, exc)
            else:
                line = u"✘ %s 无法完成（%s: %s）—— 拿不到结论不等于通过" % (
                    mode, type(exc).__name__, exc)
            if line:
                print(line)
            rc = exc_rc(mode, exc) if callable(exc_rc) else exc_rc
            raise SystemExit(EXIT_FAIL if rc is None else rc)


def gatekit_rel_paths():
    return ("lj-skills/scripts/gatekit.py",)          # 套件里的唯一一份


def bootstrap(skill_dir, env_var="LJ_GATEKIT", rel_paths=None):
    """引导解析器：环境变量 > 兄弟目录 lj-skills/scripts > 三个常见安装根目录。
    返回文件路径或 None。skill_dir 是各 gate 所在技能的根（scripts 的上一级），
    与 atoms_check_path() 同一条解析链、同一组候选根。
    这段必须在内核外面——内核没法用来载入自己。"""
    env = os.environ.get(env_var)
    if env and os.path.isfile(env):
        return env
    suite = os.path.dirname(os.path.abspath(skill_dir))
    rels = tuple(rel_paths or gatekit_rel_paths())
    for root in (suite, os.path.join(os.path.expanduser("~"), ".qoder", "skills"),
                 os.path.join(os.path.expanduser("~"), ".claude", "skills"),
                 os.path.join(".qoder", "skills")):
        for rel in rels:
            cand = os.path.normpath(os.path.join(root, rel))
            if os.path.isfile(cand):
                return cand
    return None


def load_module(skill_dir, env_var="LJ_GATEKIT", module_name="lj_gatekit", rel_paths=None):
    """载入内核，返回 (module 或异常, 候选路径)。载入失败绝不静默退回「本地再抄一份」——
    那份抄本正是本文件要消灭的东西；由调用方决定怎么大声报错。"""
    import importlib.util
    path = bootstrap(skill_dir, env_var, rel_paths)
    if not path:
        return None, path
    try:
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:
        return exc, path
    return module, path


def gate_interface():
    return ("state_dir", "state_path", "ledger_path", "ledger_summary", "ledger_append",
            "judgement_counts", "mirror_mismatches", "inflated", "bare_tokens",
            "unknown_flags", "flag_value", "flag_values", "flag_present", "stdin_payload",
            "hook_exit", "deny", "run", "resolve_mode")


# ───────────────────────────── 自带自检 ─────────────────────────────
# 内核现在垫在六条门禁下面，所以它必须能自己证明自己没空转：每一组都配一个「坏样本必须被抓到」
# 的反向用例，坏样本没被抓到就报 INSTRUMENT-VACUOUS 并非零退出。
# 跑法：python lj-skills/scripts/gatekit.py --selfcheck

def _selfcheck():
    import shutil
    import tempfile
    misses, checks, bad_examples = [], 0, 0
    tmp = tempfile.mkdtemp(prefix="gatekit-selfcheck-")
    old_argv, old_env = list(sys.argv), os.environ.get("LJ_STATE_DIR")
    try:
        os.environ["LJ_STATE_DIR"] = tmp
        keys = ("search", "Skill(lj-tech-radar)")
        g = Gate("lj-selfcheck", state_filename="state-x.json",
                 ledger_filename="x-calls.jsonl", ledger_keys=keys,
                 ledger_baseline_note="seed", ledger_ts="2026-01-01T00:00:00")

        box = {"n": 0}

        def _bump():
            box["n"] += 1

        def need(label, cond):
            """cond 给值或给 thunk 都认。给 thunk 是因为：内核被变异坏掉时表达式可能抛异常，
            那也必须记成一格 FAIL——自检自己被撞崩时输出没法逐格核对，那条变异会被误记成「抓到」。
            （以前这里只写 `if not cond`，于是传进来的 lambda 恒为真，24 格检查全绿却什么都没判：
              仪表空转就是这么来的。）"""
            _bump()
            try:
                ok = cond() if callable(cond) else cond
            except Exception as exc:
                misses.append("%s (内核在这里抛了 %s)" % (label, type(exc).__name__))
                return
            if not ok:
                misses.append(label)

        # 0) 仪表自己的金丝雀：一格明知为假的断言必须被记成 FAIL。记不上就说明 need() 在空转，
        #    后面那一百格绿都不作数（这条不是可选装饰：need() 曾经就是空转的，24 格全绿）。
        need("__canary__", lambda: 1 == 2)
        need("__canary2__", False)
        if "__canary__" not in misses or "__canary2__" not in misses:
            print("INSTRUMENT-VACUOUS: 自检的 need() 判不出明知为假的断言，后面所有绿都不作数")
            return 1
        misses = [m for m in misses if not m.startswith("__canary")]

        # 1) 计数取值口径：坏写法必须判成「不判」
        for value, want in ((None, 0), (False, 0), (7, 7), ("3", 3), (" -2 ", -2),
                            (True, None), (2.7, None), ("abc", None), ("", None),
                            ("+3", None), ("3_000", None)):
            need("count_value(%r)" % (value,), count_value(value) == want)
        bad_examples += 5

        # 2) 载荷字符串字段
        for value, want in ((None, ""), ("a\r\n", "a\n"), (False, ""), (3, "3"),
                            (3.0, "3"), (True, "true"), ({}, "")):
            need("text_of(%r)" % (value,), text_of(value) == want)

        # 3) 账本状态机四档 + 逐格计数
        need("absent", lambda: g.ledger_summary()[0] == "absent")
        p = g.ledger_path()
        io.open(p, "w", encoding="utf-8").close()
        need("empty", lambda: g.ledger_summary()[0] == "empty")
        with io.open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"ts": "t", "kind": "event", "key": "search"}) + "\n")
            fh.write(json.dumps({"ts": "t", "kind": "event", "key": "search"}) + "\n")
            fh.write(json.dumps({"ts": "t", "kind": "baseline", "key": "search", "count": 3}) + "\n")
            fh.write(json.dumps({"ts": "t", "kind": "event", "key": "Skill(lj-tech-radar)"}) + "\n")
        status, totals = g.ledger_summary()
        need("ok", lambda: status == "ok")
        need("search total 5", lambda: totals["search"]["total"] == 5)
        need("search events 2", lambda: totals["search"]["events"] == 2)
        need("search baseline 3", lambda: totals["search"]["baseline"] == 3)
        need("radar total 1", lambda: totals["Skill(lj-tech-radar)"]["total"] == 1)
        need("baseline not an event", lambda: totals["Skill(lj-tech-radar)"]["events"] == 1)
        with io.open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("not json\n")
        need("unreadable", lambda: g.ledger_summary()[0] == "unreadable")
        need("unreadable => fail-open", lambda: g.inflated(
            {"tool_call_counts": {"search": 999}}) == [])
        bad_examples += 2
        os.remove(p)

        # 3b) 账本里出现清单外的 key、非法 kind、负基线、非数字基线：脏行必须让整层闭嘴
        dirty_rows = [
            ("off-list key", {"ts": "t", "kind": "event", "key": "whatever"}),
            ("bogus kind", {"ts": "t", "kind": "vote", "key": "search"}),
            ("negative baseline", {"ts": "t", "kind": "baseline", "key": "search", "count": -2}),
            ("count not a number", {"ts": "t", "kind": "baseline", "key": "search", "count": "x"}),
            ("not an object", [1, 2]),
        ]
        for label, row in dirty_rows:
            with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps({"ts": "t", "kind": "event", "key": "search"}) + "\n")
                fh.write(json.dumps(row) + "\n")
            need("dirty ledger (%s) => unreadable" % label,
                 lambda label=label: g.ledger_summary()[0] == "unreadable")
            bad_examples += 1
        os.remove(p)

        # 3c) 账本写不动时必须回报 False（count 是 hook 档：不拦使用者的活，但也不许谎报记上了）
        blocker = os.path.join(tmp, "blocked-dir")
        io.open(blocker, "w", encoding="utf-8").close()        # 同名文件挡在父目录位置
        g_block = Gate("lj-selfcheck", ledger_filename=os.path.join(blocker, "x.jsonl"),
                       ledger_keys=keys)
        need("ledger_append 写不动 => False", lambda: g_block.ledger_append(
            "search", {"tool_name": "WebSearch"}, {}) is False)
        need("judgement 回退镜像", lambda: g_block.judgement_counts(
            {"tool_call_counts": {"search": 2}})[0] == "absent")
        bad_examples += 1

        # 3d) 判据到底读哪一个：账本能读时读账本，读不懂时退回镜像——两个方向都要有证据
        with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
            for _i in range(3):
                fh.write(json.dumps({"ts": "t", "kind": "event", "key": "search"}) + "\n")
        need("judgement 读账本（镜像更大也不算数）", lambda: g.judgement_counts(
            {"tool_call_counts": {"search": 99}})[2]["search"] == 3)
        with io.open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("garbage\n")
        need("judgement 账本坏 → 回退镜像", lambda: g.judgement_counts(
            {"tool_call_counts": {"search": 7}})[2]["search"] == 7)
        need("judgement 账本坏 → 不判手写", lambda: g.inflated(
            {"tool_call_counts": {"search": 7}}) == [])
        bad_examples += 2

        # 3f) 取值口径可注入：内核统一的是状态机，不是各线对着自家 bash 兄弟校准出来的算法。
        #     efficiency 的 "+3" 在它的 count_for_increment 里算 3（bash $((+3)) 也这么算），
        #     缺省口径把 "+3" 当坏数据。注入点必须两头都有证据，否则它就是装饰。
        def lenient(value):
            if isinstance(value, str):
                try:
                    return int(value.strip())
                except ValueError:
                    return None
            return count_value(value)

        lp2 = os.path.join(tmp, "lenient-calls.jsonl")
        g_len = Gate("lj-selfcheck", ledger_filename=lp2, ledger_keys=keys,
                     count_of=lenient, tool_of=lambda v: "" if not isinstance(v, str) else v,
                     mirror_of=lenient, ledger_ts="2026-01-01T00:00:00")
        g_len.ledger_append("search", {"tool_name": 7},
                            {"tool_call_counts": {"search": "+3"}})
        rows = [json.loads(x) for x in read_text(lp2).splitlines() if x.strip()]
        need("基线行按注入的 count_of 落盘", lambda: rows[0]["count"] == 3)
        need("事件行按注入的 tool_of 归一", lambda: rows[1]["tool"] == "")
        need("账本汇总按注入的 count_of", lambda: g_len.ledger_summary()[1]["search"]["total"] == 4)
        need("缺省口径把 '+3' 当坏数据", lambda: count_value("+3") is None)
        need("缺省口径把非字符串 tool 变成字符串",
             lambda: text_of(7) == "7")
        g_fb = Gate("lj-selfcheck", ledger_filename="absent-ledger.jsonl", ledger_keys=keys,
                    mirror_of=lenient)
        need("mirror_of 决定账本不在时的回退值", lambda: g_fb.judgement_counts(
            {"tool_call_counts": {"search": "+9"}})[2]["search"] == 9)
        g_fb2 = Gate("lj-selfcheck", ledger_filename="absent-fallback.jsonl", ledger_keys=keys,
                     mirror_of=lambda v: None,
                     fallback_of=lambda doc, key: 42)
        need("fallback_of 是另一条独立口径（账本不在时按 doc+key 取）",
             lambda: g_fb2.judgement_counts({"tool_call_counts": {"search": 9}})[2]["search"] == 42)
        need("fallback_of 不参与改大判定（那条仍走 mirror_of）",
             lambda: g_fb2.mirror_mismatches({"tool_call_counts": {"search": 9}},
                                             "ok", {"search": {"total": 1}})
             == [] )   # mirror_of=lambda v: None → 非整数由结构层报，这里不重复判
        need("mirror_of 也参与改大判定", lambda: g_fb.mirror_mismatches(
            {"tool_call_counts": {"search": "+9"}}, "ok",
            {"search": {"total": 1}}) == [("search", 9, 1, "inflated")])
        bad_examples += 4

        # 读侧也要有证据：手写的账本行里放 "+3"，宽松口径数成 3，缺省口径判读不懂。
        # 只有写侧被注入的话，「注入的 count_of 被忽略」这种变异活得住（实测就是这样漏的）。
        lp3 = os.path.join(tmp, "lenient-read.jsonl")
        with io.open(lp3, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"ts": "t", "kind": "baseline", "key": "search",
                                 "count": "+3"}) + "\n")
        g_read = Gate("lj-selfcheck", ledger_filename=lp3, ledger_keys=keys, count_of=lenient)
        g_strict_read = Gate("lj-selfcheck", ledger_filename=lp3, ledger_keys=keys)
        need("injected count_of 管账本行的读侧",
             lambda: g_read.ledger_summary()[1]["search"]["total"] == 3)
        need("缺省口径把账本里的 '+3' 判成读不懂",
             lambda: g_strict_read.ledger_summary()[0] == "unreadable")
        bad_examples += 1

        # 3e) 原子写：不留 .tmp 残骸，覆盖旧内容，父目录自动建
        deep = os.path.join(tmp, "a", "b", "c.json")
        write_text_atomic(deep, u"第一版\n")
        write_text_atomic(deep, u"第二版\n")
        need("atomic write 覆盖", lambda: read_text(deep) == u"第二版\n")
        need("atomic write 不留 tmp", lambda: not os.path.exists(deep + ".tmp"))
        need("atomic write 建目录", lambda: os.path.isfile(deep))

        # 4) 镜像 vs 账本：改大要抓到，改小只点名，账本不可用一律不判
        with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"ts": "t", "kind": "event", "key": "search"}) + "\n")
        st, tt = g.ledger_summary()
        need("inflated caught", lambda: g.mirror_mismatches(
            {"tool_call_counts": {"search": 4}}, st, tt) == [("search", 4, 1, "inflated")])
        need("behind named", lambda: g.mirror_mismatches(
            {"tool_call_counts": {"search": 0}}, st, tt) == [("search", 0, 1, "behind")])
        need("inflated() only big", lambda: [i[3] for i in g.inflated(
            {"tool_call_counts": {"search": 4, "Skill(lj-tech-radar)": 0}})] == ["inflated"])
        bad_examples += 1

        # 5) 第一次建账本要给旧镜像补 baseline 行
        os.remove(p)
        ok = g.ledger_append("search", {"tool_name": "WebSearch"},
                             {"tool_call_counts": {"search": 6}, "session_id": "s1"})
        lines = [json.loads(x) for x in read_text(p).splitlines() if x.strip()]
        need("append ok", lambda: ok is True)
        need("two lines seeded+event", lambda: len(lines) == 2)
        need("baseline first", lambda: len(lines) == 2
             and lines[0].get("kind") == "baseline" and lines[0].get("count") == 6)
        need("baseline note kept", lambda: len(lines) == 2 and lines[0].get("note") == "seed")
        need("event second", lambda: len(lines) == 2 and lines[1].get("kind") == "event")
        need("tool recorded", lambda: lines[-1].get("tool") == "WebSearch")
        need("session recorded", lambda: lines[-1].get("session_id") == "s1")
        need("ts injected", lambda: lines[0].get("ts") == "2026-01-01T00:00:00")
        need("skill stamped", lambda: lines[0].get("skill") == "lj-selfcheck")
        need("has_tool_response recorded", lambda: lines[-1].get("has_tool_response") is False)
        bad_examples += 1

        # 6) argv：带值旗标的取值不算位置参数，也不报未知
        g2 = Gate("lj-selfcheck", ledger_keys=keys,
                  value_flags=("--atoms", "--kb-dir"), bool_flags=("--strict",))

        def setargv(*extra):
            sys.argv = ["gate.py"] + list(extra)

        # 每条断言前自己摆好 argv：以前靠上一段留下的状态，改一段就震到下一段（真翻过一次）
        setargv("atoms", "--atoms", "a.jsonl", "--state-dir", tmp, "--strict", "--bogus", "x")
        need("bare_tokens", lambda: g2.bare_tokens() == ["atoms", "x"])
        need("flag_values", lambda: g2.flag_values("--atoms") == ["a.jsonl"])
        need("flag_present", lambda: g2.flag_present("--strict") is True)
        need("unknown_flags caught", lambda: g2.unknown_flags() == ["--bogus"])
        need("state-dir flag", lambda: g2.state_dir() == tmp)
        # 取值必须与环境变量不同，否则「旗标没生效但回退到环境变量」也会蒙对
        setargv("--state-dir=" + tmp + "=eq", "doc")
        need("state-dir=DIR 写法同样认", lambda: g2.state_dir() == tmp + "=eq")
        setargv("atoms", "--atoms", "a.jsonl", "--strict", "--bogus", "x")
        need("state-dir env fallback", lambda: g2.state_dir() == tmp)
        bad_examples += 1

        # tech-radar 那种「档案住在自己技能目录」的兜底：注入值必须真的被用上
        g_home = Gate("lj-selfcheck", ledger_keys=keys, state_dir_default="D:/skill-own")
        old_sd = os.environ.get("LJ_STATE_DIR")
        setargv("radar")
        try:
            os.environ.pop("LJ_STATE_DIR", None)
            need("state_dir_default 生效", lambda: g_home.state_dir() == "D:/skill-own")
            need("没注入时仍落到 ~/.lj-skills",
                 lambda: Gate("lj-selfcheck").state_dir().replace("\\", "/")
                 .endswith("/.lj-skills"))
            g_call = Gate("lj-selfcheck", state_dir_default=lambda: "C:/computed")
            need("state_dir_default 可以是 callable",
                 lambda: g_call.state_dir() == "C:/computed")
            setargv("--state-dir", "Z:/flag", "radar")
            need("旗标优先于注入的默认值", lambda: g_home.state_dir() == "Z:/flag")
            setargv("radar")
            os.environ["LJ_STATE_DIR"] = tmp
            need("环境变量优先于注入的默认值", lambda: g_home.state_dir() == tmp)
        finally:
            if old_sd is None:
                os.environ.pop("LJ_STATE_DIR", None)
            else:
                os.environ["LJ_STATE_DIR"] = old_sd
        bad_examples += 2

        # 6b) 纯函数版 argv/载荷取值：各线自带旗标清单时也走同一份实现
        sys.argv = ["gate.py", "doc", "--kb-dir", "K", "p1", "p2", "--atoms"]
        g2b = Gate("lj-selfcheck", ledger_keys=keys,
                   value_flags=("--kb-dir", "--atoms"), bool_flags=("--strict",))
        need("positionals 保序且去掉模式名",
             lambda: g2b.positionals(("doc",)) == ["p1", "p2"])
        need("positionals 不吃带值旗标的取值", lambda: "K" not in g2b.positionals())
        need("flag_values 收可重复旗标", lambda: g2b.flag_values("--atoms") == [])
        need("bare_tokens_in 用外部清单", lambda: bare_tokens_in(
            ["a", "--x", "1", "b"], ("--x",)) == ["a", "b"])
        need("unknown_flags_in 用外部清单", lambda: unknown_flags_in(
            ["--x", "1", "--y"], ("--x",), ("--x",)) == ["--y"])
        need("flag_value_in 取最后一个之前的值", lambda: flag_value_in(
            ["--x", "1"], "--x") == "1")
        need("payload_text 沿路径取值", lambda: payload_text(
            {"tool_input": {"file_path": "a\r"}}, ["tool_input", "file_path"]) == "a")
        need("payload_text 路径断了给空串", lambda: payload_text(
            {"tool_input": "不是对象"}, ["tool_input", "file_path"]) == "")

        class _Recorder(object):
            def __init__(self):
                self.reconfigured = False

            def reconfigure(self, *a, **kw):
                self.reconfigured = True

        _rec = _Recorder()
        utf8_stdout(_rec)
        need("utf8_stdout 真的改了编码", lambda: _rec.reconfigured is True)

        class _ByteBuf(object):
            def __init__(self):
                self.data = b""
                self.flushed = False

            def write(self, b):
                self.data += b

            def flush(self):
                self.flushed = True

        class _ByteStream(object):
            def __init__(self):
                self.buffer = _ByteBuf()
                self.text = []

            def reconfigure(self, *a, **kw):
                pass

            def write(self, s):
                self.text.append(s)
        stream = _ByteStream()
        write_utf8(stream, u"⚠ 中文行\n")
        need("write_utf8 走字节通道", lambda: stream.buffer.data == u"⚠ 中文行\n".encode("utf-8"))
        need("write_utf8 不重复写文本", lambda: "".join(stream.text) == "")

        class _TextOnly(object):
            def __init__(self):
                self.text = []

            def reconfigure(self, *a, **kw):
                pass

            def write(self, s):
                self.text.append(s)
        lone = _TextOnly()
        write_utf8(lone, u"退路行\n")
        need("write_utf8 没有 buffer 时退回文本写", lambda: lone.text == [u"退路行\n"])
        bad_examples += 3
        bad_examples += 1
        bad_examples += 4

        # 7) 模式解析：first-token 与 scan 两种形状、别名、默认、认不出
        sys.argv = ["gate.py", "f.md", "doc", "--atoms", "a.jsonl"]
        need("scan finds late mode", g2.resolve_mode(("doc", "atoms"), "state", scan=True) == "doc")
        need("first-token 只看第一个裸 token",
             g2.resolve_mode(("doc", "f.md"), "state") == "f.md")
        need("first-token 认不出就交给 run 报错",
             g2.resolve_mode(("doc",), "state") == "f.md")
        sys.argv = ["gate.py", "--state-dir", tmp, "doc", "f.md"]
        need("scan 不把旗标取值当模式", g2.resolve_mode(("doc",), "state", scan=True) == "doc")
        sys.argv = ["gate.py", "pretool"]
        need("alias", g2.resolve_mode(("count", "pretool"), "state",
                                      aliases={"pretool": "count"}) == "count")
        sys.argv = ["gate.py", "--atoms", "a.jsonl"]
        need("default", g2.resolve_mode(("count",), "state", scan=True) == "state")
        need("no default => None", g2.resolve_mode(("count",), None, scan=True) is None)

        # 8) 退出码策略：三档各验一次，含「异常不许被吞成通过」
        def boom():
            raise ValueError("x")

        def rc(fn, argv, *a, **kw):
            sys.argv = ["gate.py"] + list(argv)
            try:
                fn(*a, **kw)
            except SystemExit as exc:
                return exc.code
            return None
        g3 = Gate("lj-selfcheck", ledger_keys=keys)
        need("hook => rc0", rc(g3.run, ["prewrite"], {"prewrite": boom}, {"prewrite": HOOK}) == 0)
        need("failopen => rc0", rc(g3.run, ["docs"], {"docs": boom}, {"docs": FAILOPEN}) == 0)
        need("explicit => rc1", rc(g3.run, ["doc"], {"doc": boom}, {"doc": EXPLICIT},
                                   mode_names=("doc",), default_mode="doc") == 1)
        need("unknown mode => rc2", rc(
            g3.run, ["nope"], {"doc": boom}, {"doc": EXPLICIT},
            mode_names=("doc",), default_mode=None, usage=lambda s: None) == 2)
        need("unknown flag in explicit => rc2", rc(
            g3.run, ["doc", "--bogus"], {"doc": boom}, {"doc": EXPLICIT},
            mode_names=("doc",), usage=lambda s: None) == 2)
        need("hook mode 不查未知旗标", rc(
            g3.run, ["count", "--bogus"], {"count": boom}, {"count": HOOK},
            mode_names=("count",)) == 0)
        need("SystemExit 不被包成 rc1", rc(
            g3.run, ["doc"], {"doc": lambda: sys.exit(3)}, {"doc": EXPLICIT},
            mode_names=("doc",)) == 3)
        need("stderr usage + rc0", rc(
            g3.run, ["nope"], {"doc": boom}, {"doc": EXPLICIT}, mode_names=("doc",),
            usage=lambda s: s.write("usage-on-stderr\n"), usage_stream="stderr",
            usage_rc=0) == 0)
        # exc_rc：industry 的 state 档「没指名路径就按老 bash 口径放行」
        need("exc_rc callable 生效", rc(
            g3.run, ["doc"], {"doc": boom}, {"doc": EXPLICIT}, mode_names=("doc",),
            exc_rc=lambda m, e: 0) == 0)
        need("exc_rc 默认 1", rc(
            g3.run, ["doc"], {"doc": boom}, {"doc": EXPLICIT}, mode_names=("doc",)) == 1)
        # PASSTHROUGH：这条线本来就让回溯冒出去的模式，不许被内核粉饰成一行消息
        try:
            g3.run({"doc": boom}, {"doc": PASSTHROUGH}, mode_names=("doc",))
            need("passthrough 冒原文", False)
        except ValueError:
            need("passthrough 冒原文", True)
        except BaseException:
            need("passthrough 冒原文", False)
        need("scan 形状下未知模式仍 rc2", rc(
            g3.run, ["bogus-mode"], {"doc": boom}, {"doc": EXPLICIT},
            mode_names=("doc",), scan=True, usage=lambda s: None) == 2)
        bad_examples += 5

        # 9) deny 给的是合法 hook JSON，且放行（rc=0）
        captured = []
        real_stdout = sys.stdout

        class _Capture(object):
            def write(self, s):
                captured.append(s)
                return len(s)

            def flush(self):
                pass

            def reconfigure(self, *a, **kw):
                pass
        sys.stdout = _Capture()
        try:
            code = rc(g3.deny, [], "boom-reason")
        finally:
            sys.stdout = real_stdout
        blob = "".join(captured)
        need("deny rc0", code == 0)
        need("deny is deny", u'"permissionDecision": "deny"' in blob)
        need("deny carries reason", "boom-reason" in blob)
        need("deny is PreToolUse", '"hookEventName": "PreToolUse"' in blob)
        bad_examples += 2

        # 10) 引导解析器：本文件所在的套件布局必须解到自己；环境变量优先级最高
        need("bootstrap 找到内核",
             bootstrap(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) is not None)
        marker = os.path.join(tmp, "gatekit-marker.py")
        io.open(marker, "w", encoding="utf-8").close()
        old_gk = os.environ.get("LJ_GATEKIT")
        os.environ["LJ_GATEKIT"] = marker
        try:
            need("bootstrap 环境变量优先", bootstrap(tmp) == marker)
            os.environ["LJ_GATEKIT"] = os.path.join(tmp, "no-such-file.py")
            need("bootstrap 不理坏的环境变量",
                 bootstrap(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                 is not None)

            # 11) 安装根那条腿：套件兄弟目录没有内核时，得能从 ~/.qoder/skills 解出来
            fake_home = os.path.join(tmp, "fakehome")
            installed = os.path.join(fake_home, ".qoder", "skills", "lj-skills", "scripts")
            os.makedirs(installed)
            stub = os.path.join(installed, "gatekit.py")
            io.open(stub, "w", encoding="utf-8").close()
            lonely_skill = os.path.join(tmp, "lonely-skill")
            os.makedirs(lonely_skill)
            real_expanduser = os.path.expanduser
            os.path.expanduser = lambda p: fake_home if p == "~" else real_expanduser(p)
            real_cwd = os.getcwd()
            os.chdir(tmp)          # 候选根里有相对路径 .qoder/skills，别让它撞上真实工作区
            try:
                need("bootstrap 走安装根", bootstrap(lonely_skill) == stub)
                # 12) 三处都没有 → None：调用方据此大声报错，不许静默用别处的旧内核
                os.remove(stub)
                need("bootstrap 找不到 => None",
                     bootstrap(os.path.join(tmp, "nothing-here")) is None)
            finally:
                os.chdir(real_cwd)
                os.path.expanduser = real_expanduser
        finally:
            if old_gk is None:
                os.environ.pop("LJ_GATEKIT", None)
            else:
                os.environ["LJ_GATEKIT"] = old_gk
        bad_examples += 3
    finally:
        sys.argv = old_argv
        if old_env is None:
            os.environ.pop("LJ_STATE_DIR", None)
        else:
            os.environ["LJ_STATE_DIR"] = old_env
        shutil.rmtree(tmp, ignore_errors=True)

    checks = box["n"]
    print("[gatekit-selfcheck] checks=%d bad_examples=%d misses=%d"
          % (checks, bad_examples, len(misses)))
    for m in misses:
        print("  FAIL " + m)
    if checks < 40:
        print("INSTRUMENT-VACUOUS: 自检项只有 %d 条，内核行为没被覆盖到" % checks)
        return 1
    if bad_examples < 8:
        print("INSTRUMENT-VACUOUS: 坏样本只有 %d 个，抓不到东西时看不出来" % bad_examples)
        return 1
    return 1 if misses else 0


def main():
    argv = sys.argv[1:]
    if "--selfcheck" in argv:
        utf8_stdout()
        sys.exit(_selfcheck())
    utf8_stdout()
    print("usage: gatekit.py --selfcheck")
    sys.exit(EXIT_USAGE)


if __name__ == "__main__":
    main()
