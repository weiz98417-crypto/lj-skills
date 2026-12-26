#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""套件级门禁调度器：把一条 hook 载荷分发给各技能自己的 gate.py，合并拦截理由。

为什么要有这一层：每个技能的 state 协议不同（career 管账本与档案，product 管编号文档，
industry/efficiency/proposal 管各自状态文件），但 hook 只能注册一条命令。这里读一次 stdin，
逐个转发，任何一个技能判出不合法就合并成一条 deny 回给模型。

单个 gate.py 崩了不影响别的技能：异常吞掉继续下一个。全部没有意见时不输出任何内容。
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = ["lj-career-skill", "lj-efficiency-skill", "lj-industry-skill",
          "lj-product-skill", "lj-proposal-skill", "lj-tech-radar"]
PREFIX = "lj-gate suite"


def utf8_out():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def run_one(skill, mode, raw):
    gate = os.path.join(ROOT, "skills", skill, "scripts", "gate.py")
    if not os.path.isfile(gate):
        return None
    try:
        p = subprocess.run([sys.executable, gate, mode], input=raw,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
    except Exception:
        return None
    text = (p.stdout or b"").decode("utf-8", "replace").strip()
    return text or None


def merge(reasons):
    out = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason":
                                       PREFIX + "：" + " ｜ ".join(reasons)}}
    utf8_out()
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "prewrite"
    raw = sys.stdin.buffer.read()
    if mode not in ("prewrite", "count"):
        sys.exit(0)
    reasons = []
    for skill in SKILLS:
        text = run_one(skill, mode, raw)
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
