#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""retry_scheduler.py — 面试弱项量化复练调度器（严格对齐 references/retry.md 字段契约）。

唯一依据 references/retry.md 的 retry_queue 口径：
  claim_id / weak / axis / next_question_type / from / status / attempts / note
行为纪律：
  · status == "verified" 的项按规定视为已出队，不再排入调度；
  · 绝不推荐与上次死因轴 `axis` 相同的题型（同轴换说法不算变体）；
  · 若原记录本身存在 `axis == next_question_type` 或 `note` 提及场次与 `attempts` 不符，显式产出 warnings，不静默吞掉矛盾；
  · 只读 state-career.json，不篡改档案。

用法:
  python scripts/retry_scheduler.py [--state state-career.json] [--limit 5] [--as-of YYYY-MM-DD] [--format md|json]
  python scripts/retry_scheduler.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import sys
from datetime import datetime

# retry.md「变体化原则」六条轴
VARIANT_AXES = ("变体", "反事实", "故障", "压缩", "口径", "证据")
ACTIVE_STATUSES = frozenset(("partial", "unverified", "contradictory"))
_CN_NUM = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5}
_NOTE_SESSIONS_RE = re.compile(r"连续\s*([一两二三四五\d]+)\s*场")
_DATE_RE = re.compile(r"20\d{2}-\d{2}-\d{2}")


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


def _parse_date(s):
    if not isinstance(s, str) or len(s) < 10:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _pick_distinct_axis(last_axis, preferred, attempts):
    """选出严格不同于 last_axis 的推荐变体轴。"""
    if preferred in VARIANT_AXES and preferred != last_axis:
        return preferred
    pool = [a for a in VARIANT_AXES if a != last_axis]
    return pool[attempts % len(pool)]


def _check_note_consistency(note, attempts):
    if not isinstance(note, str) or not note.strip():
        return None
    m = _NOTE_SESSIONS_RE.search(note)
    if m:
        raw = m.group(1)
        mentioned = int(raw) if raw.isdigit() else _CN_NUM.get(raw)
        if mentioned is not None and mentioned != attempts:
            return "note 写「连续%s场」，但 attempts=%d（矛盾，待确认）" % (raw, attempts)
    dates = sorted(set(_DATE_RE.findall(note)))
    if len(dates) == 1 and attempts >= 2:
        return "note 仅记录 1 个日期（%s），但 attempts=%d（疑似多计，待确认）" % (dates[0], attempts)
    return None


def _death_chain_freq(state_doc):
    freq = {}
    for sess in (state_doc.get("profiles") or []):
        if not isinstance(sess, dict):
            continue
        for dc in (sess.get("death_chains") or []):
            key = (dc.get("claim_id") or dc.get("question") or "") if isinstance(dc, dict) else str(dc)
            key = str(key).strip()
            if key:
                freq[key] = freq.get(key, 0) + 1
    return freq


def schedule_retries(state_doc, as_of_str, limit=5):
    """返回 (ranked_items, skipped_verified_count)。"""
    as_of = _parse_date(as_of_str) or datetime.utcnow().date()
    queue = state_doc.get("retry_queue") if isinstance(state_doc, dict) else []
    if not isinstance(queue, list):
        queue = []
    death_freq = _death_chain_freq(state_doc if isinstance(state_doc, dict) else {})

    ranked = []
    skipped_verified = 0
    for idx, item in enumerate(queue):
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "unverified").strip().lower()
        if status == "verified":
            skipped_verified += 1
            continue
        claim_id = str(item.get("claim_id") or f"queue-{idx}").strip()
        weak = str(item.get("weak") or "").strip()
        last_axis = str(item.get("axis") or "").strip()
        next_q = str(item.get("next_question_type") or "").strip()
        from_date = _parse_date(item.get("from"))
        try:
            attempts = max(0, int(item.get("attempts") or 0))
        except (TypeError, ValueError):
            attempts = 0
        note = str(item.get("note") or "")

        warnings = []
        if status not in ACTIVE_STATUSES:
            warnings.append("未知 status=%r（应为 partial/unverified/contradictory）" % (status,))
        if last_axis and next_q and last_axis == next_q:
            warnings.append("axis 与 next_question_type 同轴（%s），非有效变体，已自动换轴" % last_axis)
        note_warn = _check_note_consistency(note, attempts)
        if note_warn:
            warnings.append(note_warn)

        days_elapsed = max(0, (as_of - from_date).days) if from_date else 7
        target_interval = (1, 3, 7, 14)[min(attempts, 3)]
        urgency = days_elapsed / float(target_interval)

        status_weight = {"contradictory": 3.0, "unverified": 2.0, "partial": 1.0}.get(status, 1.5)
        df = death_freq.get(claim_id, 0) + (death_freq.get(weak, 0) if weak else 0)
        score = round(status_weight * 1.5 + df * 1.5 + min(urgency, 4.0) * 1.5 + (0.5 if warnings else 0.0), 2)
        recommended_axis = _pick_distinct_axis(last_axis, next_q, attempts)

        ranked.append({
            "claim_id": claim_id,
            "weak": weak or "未填写弱项",
            "status": status,
            "last_axis": last_axis or "—",
            "recommended_axis": recommended_axis,
            "attempts": attempts,
            "days_elapsed": days_elapsed,
            "target_interval_days": target_interval,
            "death_chain_hits": df,
            "priority_score": score,
            "warnings": warnings,
        })
    ranked.sort(key=lambda x: (-x["priority_score"], x["claim_id"]))
    return ranked[:max(1, limit)], skipped_verified


def _selfcheck():
    checks = []
    def ok(name, cond):
        checks.append((name, bool(cond)))

    doc = {
        "retry_queue": [
            {
                "claim_id": "claim-001", "weak": "指标口径讲不清", "axis": "口径",
                "next_question_type": "口径", "from": "2026-12-10",
                "status": "contradictory", "attempts": 1,
                "note": "连续两场停在同一层",
            },
            {
                "claim_id": "claim-002", "weak": "证据留痕不足", "axis": "证据",
                "next_question_type": "故障", "from": "2026-12-25",
                "status": "partial", "attempts": 0, "note": "",
            },
            {
                "claim_id": "claim-003", "weak": "已过关项", "axis": "变体",
                "next_question_type": "压缩", "from": "2026-12-01",
                "status": "verified", "attempts": 2, "note": "",
            },
        ],
        "profiles": [{"death_chains": [{"claim_id": "claim-001", "question": "分子分母是什么"}]}],
    }
    res, skipped = schedule_retries(doc, "2026-12-26", limit=5)
    ok("verified item excluded", skipped == 1 and len(res) == 2)
    ok("contradictory + death_chain ranks first", res[0]["claim_id"] == "claim-001")
    ok("same-axis auto-corrected to distinct axis", res[0]["recommended_axis"] != "口径")
    ok("same-axis warning emitted", any("同轴" in w for w in res[0]["warnings"]))
    ok("note vs attempts contradiction emitted", any("矛盾" in w for w in res[0]["warnings"]))
    ok("valid preferred distinct axis kept", res[1]["recommended_axis"] == "故障")

    misses = [n for n, passed in checks if not passed]
    _emit("[retry-scheduler-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="面试弱项量化复练调度器（对齐 retry.md）")
    ap.add_argument("--state", default=os.path.join(os.path.expanduser("~"), ".lj-skills", "state-career.json"))
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--as-of", default=datetime.utcnow().strftime("%Y-%m-%d"))
    ap.add_argument("--format", choices=("md", "json"), default="md")
    ns = ap.parse_args(args_in)

    if not os.path.isfile(ns.state):
        _emit(f"（未找到档案 {ns.state}，暂无复练队列）")
        return 0
    with io.open(ns.state, encoding="utf-8", errors="replace") as fh:
        doc = json.load(fh)
    ranked, skipped = schedule_retries(doc, ns.as_of, limit=ns.limit)
    if ns.format == "json":
        _emit(json.dumps({"as_of": ns.as_of, "skipped_verified": skipped, "items": ranked},
                         ensure_ascii=False, indent=2))
        return 0
    if not ranked:
        _emit(f"（活跃复练队列为空；已过滤 verified={skipped} 项）")
        return 0
    _emit(f"### 下次复练优先级（截至 {ns.as_of}，已排除 verified={skipped} 项）\n")
    _emit("| 优先级 | claim_id | 弱项 | 状态 | 上次轴 → 推荐轴 | 已练/距今 | 提醒 |")
    _emit("|---:|---|---|---|---|---|---|")
    for r in ranked:
        warn = "；".join(r["warnings"]) or "—"
        _emit(f"| {r['priority_score']} | `{r['claim_id']}` | {r['weak']} | {r['status']} | {r['last_axis']} → {r['recommended_axis']} | {r['attempts']}场 / {r['days_elapsed']}d | {warn} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
