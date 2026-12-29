#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""handoff.py — 跨技能无损交接契约（handoff-1）：把上游诊断结论、已引原子编号、雷达快照与成本基数
以结构化 JSON 交给下游（proposal / product），避免切换技能时靠大模型口头转述丢失溯源与口径。

用法:
  python lj-skills/scripts/handoff.py export --from industry --to proposal [--state state.json] [--doc report.md] [--out handoff.json]
  python lj-skills/scripts/handoff.py validate <handoff.json>
  python lj-skills/scripts/handoff.py show <handoff.json>
  python lj-skills/scripts/handoff.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import sys
import time

SCHEMA_VERSION = "handoff-1"
VALID_SOURCES = ("efficiency", "industry", "product", "career", "radar")
VALID_TARGETS = ("proposal", "product", "industry", "efficiency", "career", "radar")
REQUIRED_KEYS = (
    "schema_version", "source_skill", "target_skill", "created_at",
    "customer_tier", "summary", "atom_ids", "radar_snapshot",
    "cost_summary", "open_gaps",
)
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _known_atom_regexes():
    """从 lines.json 单一权威源推导合法原子 ID 正则，杜绝硬编码前缀漂移。"""
    rx_list = [re.compile(r"^ci-[a-z][a-z0-9_-]*[0-9a-zA-Z]$")]
    try:
        import lines_registry
        reg = lines_registry.load_lines(_HERE)["lines"]
        for entry in reg.values():
            if entry.get("id_re"):
                rx_list.append(re.compile(entry["id_re"]))
            elif entry.get("example_id") and "-" in entry["example_id"]:
                prefix = entry["example_id"].split("-", 1)[0]
                rx_list.append(re.compile(r"^%s-[a-z]\d{2,3}$" % re.escape(prefix)))
    except Exception:
        rx_list.extend([
            re.compile(r"^jl-[a-z]\d{2,3}$"),
            re.compile(r"^zjtx-[a-z]\d{2,3}$"),
            re.compile(r"^wfai-[a-z]\d{2,3}$"),
        ])
    return tuple(rx_list)


# 只抓括号内符合套件真实编号形状的 token（彻底排除 [GPT-4o] / [ISO-8601] / [RFC-9110]）
CITE_ID_RE = re.compile(r"[〔【\[]([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+)[〕】\]]")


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


def _atomic_write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _state_dir():
    return os.environ.get("LJ_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".lj-skills")


def extract_atom_ids(text):
    rxs = _known_atom_regexes()
    ids = []
    seen = set()
    for m in CITE_ID_RE.findall(text or ""):
        if m not in seen and any(rx.match(m) for rx in rxs):
            seen.add(m)
            ids.append(m)
    return ids


def validate_handoff(doc):
    errs = []
    if not isinstance(doc, dict):
        return ["顶层必须是 JSON 对象"]
    for k in REQUIRED_KEYS:
        if k not in doc:
            errs.append("缺必填字段 %s" % k)
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 必须是 %s（当前 %r）" % (SCHEMA_VERSION, doc.get("schema_version")))
    if doc.get("source_skill") not in VALID_SOURCES:
        errs.append("source_skill 非法：%r" % (doc.get("source_skill"),))
    if doc.get("target_skill") not in VALID_TARGETS:
        errs.append("target_skill 非法：%r" % (doc.get("target_skill"),))
    if not isinstance(doc.get("summary"), str) or not doc.get("summary", "").strip():
        errs.append("summary 必须是非空字符串")
    for lk in ("atom_ids", "radar_snapshot", "open_gaps"):
        if lk in doc and not isinstance(doc[lk], list):
            errs.append("%s 必须是数组" % lk)
    if "cost_summary" in doc and not isinstance(doc["cost_summary"], dict):
        errs.append("cost_summary 必须是对象")
    return errs


def build_handoff(source_skill, target_skill, state_doc=None, doc_text="",
                  summary="", cost_summary=None, open_gaps=None, radar_snapshot=None):
    st = state_doc if isinstance(state_doc, dict) else {}
    atom_ids = extract_atom_ids(doc_text)
    if not summary:
        summary = ("来自 lj-%s-skill 的诊断交接（阶段 %s）"
                   % (source_skill, st.get("current_phase") or st.get("phase") or "unknown"))
    gaps = list(open_gaps or [])
    if not gaps and isinstance(st.get("data_sources"), list):
        for ds in st["data_sources"]:
            if isinstance(ds, dict) and ds.get("status") in ("pending", "skipped"):
                gaps.append("数据源未接通：%s（%s）" % (ds.get("name") or "未命名", ds.get("status")))
    return {
        "schema_version": SCHEMA_VERSION,
        "source_skill": source_skill,
        "target_skill": target_skill,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "customer_tier": str(st.get("customer_tier") or ""),
        "soe_mode": st.get("soe_mode"),
        "source_phase": str(st.get("current_phase") or st.get("phase") or ""),
        "summary": summary,
        "atom_ids": atom_ids,
        "radar_snapshot": list(radar_snapshot or []),
        "cost_summary": dict(cost_summary or {}),
        "open_gaps": gaps,
        "tool_call_counts": dict(st.get("tool_call_counts") or {}),
    }


def _selfcheck():
    checks = []
    def ok(name, cond):
        checks.append((name, bool(cond)))

    h = build_handoff("industry", "proposal",
                      state_doc={"customer_tier": "M", "current_phase": "phase-4-done",
                                 "data_sources": [{"name": "CRM", "status": "skipped"}],
                                 "tool_call_counts": {"search": 3}},
                      doc_text="参考 〔zjtx-a12〕 与 [GPT-4o] 与 [ISO-8601] 与 [RFC-9110] 与 〔zjtx-c10〕，另见 〔zjtx-a12〕。",
                      radar_snapshot=[{"name": "vLLM", "ring": "adopt"}],
                      cost_summary={"year1_total_cost_wan": 16.5})
    ok("valid handoff passes", validate_handoff(h) == [])
    ok("atom_ids deduplicated and rejects non-atom tokens", h["atom_ids"] == ["zjtx-a12", "zjtx-c10"])
    ok("radar_snapshot and cost_summary preserved", len(h["radar_snapshot"]) == 1 and h["cost_summary"]["year1_total_cost_wan"] == 16.5)
    ok("open_gaps auto-populated from skipped source", len(h["open_gaps"]) == 1)

    bad = dict(h)
    bad.pop("summary")
    bad["schema_version"] = "old"
    errs = validate_handoff(bad)
    ok("missing summary and bad schema rejected", len(errs) >= 2)

    bad_src = dict(h, source_skill="unknown")
    ok("bad source_skill rejected", bool(validate_handoff(bad_src)))

    misses = [n for n, passed in checks if not passed]
    _emit("[handoff-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-skills 跨线无损交接契约")
    sub = ap.add_subparsers(dest="cmd")

    p_exp = sub.add_parser("export")
    p_exp.add_argument("--from", dest="source", required=True, choices=VALID_SOURCES)
    p_exp.add_argument("--to", dest="target", required=True, choices=VALID_TARGETS)
    p_exp.add_argument("--state", default="")
    p_exp.add_argument("--doc", default="")
    p_exp.add_argument("--summary", default="")
    p_exp.add_argument("--radar", default="", help="雷达快照 JSON 文件（数组）")
    p_exp.add_argument("--cost", default="", help="成本/ROI 汇总 JSON 文件（对象）")
    p_exp.add_argument("--out", default="")

    p_val = sub.add_parser("validate")
    p_val.add_argument("path")

    p_show = sub.add_parser("show")
    p_show.add_argument("path")

    ns = ap.parse_args(args_in)
    if not ns.cmd:
        ap.print_help()
        return 2

    if ns.cmd == "export":
        st_path = ns.state or os.path.join(_state_dir(), "state-%s.json" % ns.source)
        st_doc = {}
        if os.path.isfile(st_path):
            with io.open(st_path, encoding="utf-8", errors="replace") as fh:
                st_doc = json.load(fh)
        doc_text = ""
        if ns.doc and os.path.isfile(ns.doc):
            with io.open(ns.doc, encoding="utf-8", errors="replace") as fh:
                doc_text = fh.read()
        radar_snap = []
        if ns.radar and os.path.isfile(ns.radar):
            with io.open(ns.radar, encoding="utf-8", errors="replace") as fh:
                loaded_r = json.load(fh)
                radar_snap = loaded_r if isinstance(loaded_r, list) else [loaded_r]
        cost_sum = {}
        if ns.cost and os.path.isfile(ns.cost):
            with io.open(ns.cost, encoding="utf-8", errors="replace") as fh:
                loaded_c = json.load(fh)
                if not isinstance(loaded_c, dict):
                    _emit("✘ --cost JSON 必须是对象")
                    return 2
                cost_sum = loaded_c
        packet = build_handoff(ns.source, ns.target, state_doc=st_doc,
                               doc_text=doc_text, summary=ns.summary,
                               radar_snapshot=radar_snap, cost_summary=cost_sum)
        errs = validate_handoff(packet)
        if errs:
            _emit("✘ handoff 校验未通过：%s" % "；".join(errs))
            return 1
        out_path = ns.out or os.path.join(_state_dir(), "handoff-%s-%s.json" % (ns.source, ns.target))
        _atomic_write(out_path, json.dumps(packet, ensure_ascii=False, indent=2) + "\n")
        _emit("✔ handoff 已写入 %s（atom_ids=%d open_gaps=%d）"
              % (out_path, len(packet["atom_ids"]), len(packet["open_gaps"])))
        return 0

    if ns.cmd in ("validate", "show"):
        if not os.path.isfile(ns.path):
            _emit("✘ 文件不存在：%s" % ns.path)
            return 2
        with io.open(ns.path, encoding="utf-8", errors="replace") as fh:
            doc = json.load(fh)
        errs = validate_handoff(doc)
        if errs:
            _emit("✘ handoff 不合法：%s" % "；".join(errs))
            return 1
        if ns.cmd == "validate":
            _emit("✔ handoff 合法（%s → %s，atom_ids=%d，open_gaps=%d）"
                  % (doc["source_skill"], doc["target_skill"],
                     len(doc["atom_ids"]), len(doc["open_gaps"])))
            return 0
        _emit(json.dumps(doc, ensure_ascii=False, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
