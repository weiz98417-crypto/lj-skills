#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""套件级门禁调度器（单进程路由 + 按需加载）：把一条 hook 载荷按声明式规则分发给目标技能的 gate.py。

为什么要有这一层：每个技能的 state 协议不同（career 管账本与档案，product 管编号文档，
industry/efficiency/proposal 管各自状态文件），但 hook 只能注册一条命令。这里读一次 stdin，
先在内存里按受控文件名 / tool_name 做 O(1) 路由：
  · 无关文件写入 / 非检索工具调用 → 零子进程、零子模块 import，直接 exit 0；
  · 命中的技能 → 在同一进程内按需 importlib 载入目标 gate.py 执行并隔离异常（单个崩不影响其他）。

全部没有意见时不输出任何内容；多个技能同时拦截时合并成一条 deny 回给模型。
"""

import io
import json
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = ["lj-career-skill", "lj-efficiency-skill", "lj-industry-skill",
          "lj-product-skill", "lj-proposal-skill", "lj-tech-radar"]
PREFIX = "lj-gate suite"

SEARCH_TOOLS = frozenset(("WebSearch", "WebFetch"))
ANYSEARCH_MARK = "anysearch_cli"
RADAR_SKILL_NAME = "lj-tech-radar"

# prewrite 目标文件路由表（覆盖全部六条技能线的受控文件；命中后仍由目标 gate.py 按原规则精判）
EXACT_TARGETS = {
    "state-claims.json": ("lj-career-skill",),
    "state-career.json": ("lj-career-skill",),
    "state-efficiency.json": ("lj-efficiency-skill",),
    "efficiency-calls.jsonl": ("lj-efficiency-skill",),
    "state-industry.json": ("lj-industry-skill",),
    "industry-calls.jsonl": ("lj-industry-skill",),
    "state-product.json": ("lj-product-skill",),
    "product-calls.jsonl": ("lj-product-skill",),
    "state-proposal.json": ("lj-proposal-skill",),
    "proposal-calls.jsonl": ("lj-proposal-skill",),
    "radar.json": ("lj-tech-radar",),
}
PRODUCT_DOC_RE = re.compile(r"^(?:[0-9]{2}|0|C[12]|B[12])-.*\.md$")
PROPOSAL_PREFIXES = ("一页纸", "立项提案报告")

# count 模式下按活跃 state 文件过滤：不存在对应 state-*.json 的技能直接跳过
COUNT_STATE_FILES = (
    ("lj-career-skill", "state-career.json", False),
    ("lj-efficiency-skill", "state-efficiency.json", True),
    ("lj-industry-skill", "state-industry.json", True),
    ("lj-product-skill", "state-product.json", True),
    ("lj-proposal-skill", "state-proposal.json", True),
)


def utf8_out():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def state_dir():
    env = os.environ.get("LJ_STATE_DIR")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), ".lj-skills")


def route_prewrite(payload):
    """返回需要检查的技能名列表（保持 SKILLS 顺序，去重）。"""
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    if not isinstance(tool_input, dict):
        return []
    raw_path = (tool_input.get("file_path")
                or tool_input.get("path")
                or tool_input.get("notebook_path")
                or "")
    if not raw_path:
        return []
    base = os.path.basename(str(raw_path).replace("\\", "/"))
    low = base.lower()
    hits = set(EXACT_TARGETS.get(low, ()))
    if PRODUCT_DOC_RE.match(base):
        hits.add("lj-product-skill")
    if base.endswith(".md") and base.startswith(PROPOSAL_PREFIXES):
        hits.add("lj-proposal-skill")
    return [s for s in SKILLS if s in hits]


def route_count(payload):
    """返回需要记账的活跃技能名列表（仅在对应 state-*.json 存在时才载入）。"""
    if not isinstance(payload, dict):
        return []
    tool = str(payload.get("tool_name") or "").strip("\r\n")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    is_search_tool = tool in SEARCH_TOOLS
    is_anysearch = (tool == "Bash" and
                    ANYSEARCH_MARK in str(tool_input.get("command") or "").replace("\r", ""))
    is_radar = (tool == "Skill" and
                str(tool_input.get("skill") or "").replace("\r", "") == RADAR_SKILL_NAME)
    if not (is_search_tool or is_anysearch or is_radar):
        return []
    sdir = state_dir()
    hits = []
    for skill, state_name, supports_extended in COUNT_STATE_FILES:
        if not is_search_tool and not supports_extended:
            continue
        if os.path.isfile(os.path.join(sdir, state_name)):
            hits.append(skill)
    return hits


class _BytesStdIO(object):
    """带 .buffer 属性的最小 stdin/stdout 替换对象，满足 gatekit 字节读写纪律。"""

    def __init__(self, data=b""):
        self.buffer = io.BytesIO(data)
        self.encoding = "utf-8"

    def read(self, *args):
        return self.buffer.read(*args).decode("utf-8", "replace")

    def write(self, text):
        if isinstance(text, bytes):
            return self.buffer.write(text)
        return self.buffer.write(str(text).encode("utf-8", "replace"))

    def flush(self):
        pass

    def reconfigure(self, **_kwargs):
        pass


def run_one_inproc(skill, mode, raw):
    """在当前进程内按需载入技能 gate.py 并执行，隔离 IO/argv/SystemExit/异常。"""
    gate = os.path.join(ROOT, "skills", skill, "scripts", "gate.py")
    if not os.path.isfile(gate):
        return None
    old_argv = sys.argv
    old_stdin = sys.stdin
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    buf_out = _BytesStdIO()
    buf_err = _BytesStdIO()
    mod_name = "_lj_gate_%s" % skill.replace("-", "_")
    try:
        sys.argv = [gate, mode]
        sys.stdin = _BytesStdIO(raw)
        sys.stdout = buf_out
        sys.stderr = buf_err
        spec = importlib.util.spec_from_file_location(mod_name, gate)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "main"):
            mod.main()
    except SystemExit:
        pass
    except Exception:
        return None
    finally:
        sys.argv = old_argv
        sys.stdin = old_stdin
        sys.stdout = old_stdout
        sys.stderr = old_stderr
    text = buf_out.buffer.getvalue().decode("utf-8", "replace").strip()
    return text or None


def merge(reasons):
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason":
                                      PREFIX + "：" + " ｜ ".join(reasons)}}
    utf8_out()
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()


def _locate_suite_root():
    """定位技能套件根目录（兼容 ~/.agents/bin/lj-gate.py 与源码态 lj-skills/assets/lj-gate.py）。"""
    cand_install = os.path.join(ROOT, "skills")
    if os.path.isdir(os.path.join(cand_install, "lj-skills")):
        return cand_install
    cand_dev = os.path.dirname(ROOT)
    if os.path.isdir(os.path.join(cand_dev, "lj-skills")):
        return cand_dev
    return None


def _load_auto_refresh(suite_root):
    if not suite_root:
        return None
    ar_path = os.path.join(suite_root, "lj-skills", "scripts", "auto_refresh.py")
    if not os.path.isfile(ar_path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("_lj_auto_refresh", ar_path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def run_session_check():
    """纯本地只读会话启动提醒（零网络阻塞），按需以 SWR 后台脱离进程静默保鲜。"""
    import time
    from datetime import datetime, timezone

    msgs = []
    sdir = state_dir()
    now_ts = int(time.time())
    suite_root = _locate_suite_root()
    ar = _load_auto_refresh(suite_root)

    # 1) 读 24h 更新检查缓存
    upd_path = os.path.join(sdir, "update-check.json")
    if os.path.isfile(upd_path):
        try:
            with io.open(upd_path, encoding="utf-8-sig", errors="replace") as fh:
                upd = json.load(fh)
            snooze_until = int(upd.get("snooze_until") or 0)
            if upd.get("update_available") and now_ts >= snooze_until:
                lv = upd.get("local_version") or "?"
                rv = upd.get("remote_version") or upd.get("remote_sha") or "新提交"
                msgs.append("[lj-skills] 发现新版本（本地 v%s -> 远程 %s），运行 upgrade.py apply 或输入 /lj-upgrade 更新。" % (lv, rv))
        except Exception:
            pass

    # 2) 读动态技术栈快照鲜活度（14 天 TTL），过期则后台脱离进程静默刷新
    snap_env = (os.environ.get("LJ_STACK_SNAPSHOT") or "").strip()
    snap_path = snap_env if snap_env else os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json")
    stale = False
    if not os.path.isfile(snap_path):
        stale = True
    else:
        try:
            with io.open(snap_path, encoding="utf-8-sig", errors="replace") as fh:
                snap = json.load(fh)
            stamp = str(snap.get("updated_at") or "")
            if not stamp:
                entries = snap.get("entries") or {}
                dates = [str(v.get("retrieved_at") or "")[:10] for v in entries.values() if isinstance(v, dict) and v.get("retrieved_at")]
                stamp = max(dates) if dates else ""
            if len(stamp) < 10:
                stale = True
            else:
                dt = datetime.strptime(stamp[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc).date()
                today = datetime.now(timezone.utc).date()
                if (today - dt).days > 14:
                    stale = True
        except Exception:
            stale = True
    if stale:
        spawned_stack = False
        if ar is not None and suite_root:
            stack_cli = os.path.join(suite_root, "lj-tech-radar", "scripts", "stack_sync.py")
            if os.path.isfile(stack_cli):
                try:
                    res = ar.maybe_spawn_refresh(
                        "stack",
                        [sys.executable, "-S", stack_cli, "refresh", "--skip-fresh", "--release-lock-task", "stack"],
                        sdir=sdir,
                    )
                    spawned_stack = bool(res.get("spawned"))
                except Exception:
                    pass
        if spawned_stack:
            msgs.append("[lj-skills] 技术栈快照已超 14 天，已在后台静默触发刷新。")
        else:
            msgs.append("[lj-skills] 技术栈快照缺失或已超 14 天未刷新，建议运行 stack_sync.py refresh。")

    # 3) 轻量探测原子层（合并 overlay 后）是否有临近 14 天到期或待复核条目，按需后台写 overlay
    if ar is not None and suite_root:
        try:
            need_atoms, _cnt = ar.needs_atoms_refresh(suite_root, due_within=14)
            if need_atoms:
                atoms_cli = os.path.join(suite_root, "lj-skills", "scripts", "atoms_refresh.py")
                if os.path.isfile(atoms_cli):
                    ar.maybe_spawn_refresh(
                        "atoms",
                        [sys.executable, atoms_cli, "--line", "all", "--due-within", "14",
                         "--include-needs-recheck", "--overlay", "--release-lock-task", "atoms"],
                        sdir=sdir,
                    )
        except Exception:
            pass

    if msgs:
        utf8_out()
        sys.stdout.write("\n".join(msgs) + "\n")
        sys.stdout.flush()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "prewrite"
    if mode == "session-check":
        run_session_check()
        sys.exit(0)
    if mode not in ("prewrite", "count"):
        sys.exit(0)
    raw = sys.stdin.buffer.read()
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        sys.exit(0)
    targets = route_prewrite(payload) if mode == "prewrite" else route_count(payload)
    if not targets:
        sys.exit(0)
    reasons = []
    for skill in targets:
        text = run_one_inproc(skill, mode, raw)
        if not text:
            continue
        if mode == "prewrite":
            try:
                doc = json.loads(text)
                nested = ((doc.get("hookSpecificOutput") or {}).get("permissionDecisionReason")) or ""
                if nested:
                    reasons.append(nested)
            except Exception:
                pass
    if reasons:
        merge(reasons)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
