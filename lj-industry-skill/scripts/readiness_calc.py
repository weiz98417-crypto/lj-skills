#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""readiness_calc.py — lj-industry-skill 确定性数据探针与场景评分/TCO 计算器（零依赖）。

用法:
  python scripts/readiness_calc.py probe <data.csv|data.json> [--pk col] [--max-rows 50000]
  python scripts/readiness_calc.py score <scenarios.json>
  python scripts/readiness_calc.py --selfcheck
"""

import argparse
import csv
import io
import json
import os
import sys

EMPTY_TOKENS = frozenset(("", "null", "none", "na", "n/a", "nan", "-"))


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


def probe_records(rows, pk_col=""):
    if not rows:
        return {"rows": 0, "columns": 0, "readiness_grade": "D", "summary": "空数据集，无法评估就绪度"}
    cols = []
    seen_c = set()
    for r in rows:
        if isinstance(r, dict):
            for k in r:
                if k not in seen_c:
                    seen_c.add(k)
                    cols.append(k)
    n = len(rows)
    col_stats = []
    total_cells = n * max(1, len(cols))
    total_missing = 0
    for c in cols:
        miss = 0
        vals = set()
        num_ok = 0
        for r in rows:
            v = "" if not isinstance(r, dict) else str(r.get(c, "") if r.get(c) is not None else "").strip()
            if v.lower() in EMPTY_TOKENS:
                miss += 1
            else:
                vals.add(v)
                try:
                    float(v.replace(",", ""))
                    num_ok += 1
                except ValueError:
                    pass
        total_missing += miss
        non_empty = n - miss
        col_stats.append({
            "column": c,
            "missing_rate": round(miss / float(n), 4),
            "unique_count": len(vals),
            "numeric_ratio": round(num_ok / float(non_empty), 3) if non_empty else 0.0,
        })
    miss_rate = round(total_missing / float(total_cells), 4)
    pk_dup_rate = None
    if pk_col and pk_col in seen_c:
        pk_vals = [str(r.get(pk_col, "")).strip() for r in rows if isinstance(r, dict)]
        pk_dup_rate = round(1.0 - len(set(pk_vals)) / float(max(1, len(pk_vals))), 4)

    # 简单透明的客观档位映射（供 Phase 3 就绪度举证，替代纯口述估算）
    if n >= 1000 and miss_rate < 0.05 and (pk_dup_rate is None or pk_dup_rate < 0.01):
        grade = "A"
    elif n >= 200 and miss_rate < 0.15 and (pk_dup_rate is None or pk_dup_rate < 0.05):
        grade = "B"
    elif n >= 50 and miss_rate < 0.30:
        grade = "C"
    else:
        grade = "D"
    return {
        "rows": n,
        "columns": len(cols),
        "overall_missing_rate": miss_rate,
        "pk_column": pk_col or None,
        "pk_duplicate_rate": pk_dup_rate,
        "readiness_grade_data_only": grade,
        "column_stats": col_stats[:30],
        "caveat": "仅衡量数据完整性与规模，不替代业务流程/组织/合规就绪度评估。",
    }


def score_scenarios(cfg):
    """输入 {"weights": {dim: w}, "scenarios": [{"name": ..., "scores": {dim: 1..5}, "tco_wan": {...}}]}。"""
    weights = cfg.get("weights") or {}
    w_sum = sum(float(v) for v in weights.values())
    if w_sum <= 0:
        raise ValueError("weights 之和必须 > 0")
    out = []
    for s in cfg.get("scenarios") or []:
        scores = s.get("scores") or {}
        weighted = sum((float(weights[d]) / w_sum) * float(scores.get(d, 0.0)) for d in weights)
        tco = s.get("tco_wan") or {}
        tco_total = round(sum(float(v) for v in tco.values() if isinstance(v, (int, float))), 2)
        out.append({
            "name": s.get("name") or "未命名场景",
            "weighted_score": round(weighted, 3),
            "tco_total_wan": tco_total,
            "tco_breakdown": tco,
            "scores": scores,
        })
    out.sort(key=lambda x: (-x["weighted_score"], x["tco_total_wan"]))
    return {"weights_normalized": {k: round(float(v) / w_sum, 4) for k, v in weights.items()},
            "ranked_scenarios": out}


def _selfcheck():
    rows = [{"id": str(i), "amt": str(i * 10), "note": "" if i % 10 == 0 else "ok"} for i in range(250)]
    pr = probe_records(rows, pk_col="id")
    sc = score_scenarios({
        "weights": {"value": 3, "feasibility": 2, "data": 1},
        "scenarios": [
            {"name": "客服问答", "scores": {"value": 4, "feasibility": 5, "data": 4}, "tco_wan": {"api": 3, "impl": 5}},
            {"name": "自动排产", "scores": {"value": 5, "feasibility": 2, "data": 2}, "tco_wan": {"gpu": 20, "impl": 40}},
        ],
    })
    ok = (pr["readiness_grade_data_only"] == "B" and pr["pk_duplicate_rate"] == 0.0
          and sc["ranked_scenarios"][0]["name"] == "客服问答"
          and sc["ranked_scenarios"][0]["tco_total_wan"] == 8.0)
    _emit("[readiness-calc-selfcheck] checks=2 misses=%d" % (0 if ok else 1))
    return 0 if ok else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="lj-industry-skill 数据探针与场景评分计算器")
    sub = ap.add_subparsers(dest="cmd")

    p_pr = sub.add_parser("probe")
    p_pr.add_argument("path")
    p_pr.add_argument("--pk", default="")
    p_pr.add_argument("--max-rows", type=int, default=50000)

    p_sc = sub.add_parser("score")
    p_sc.add_argument("path")

    ns = ap.parse_args(args_in)
    if ns.cmd == "probe":
        if not os.path.isfile(ns.path):
            _emit(f"✘ 文件不存在：{ns.path}")
            return 2
        if ns.path.lower().endswith(".json"):
            data = json.load(io.open(ns.path, encoding="utf-8", errors="replace"))
            rows = data if isinstance(data, list) else []
        else:
            rows = []
            with io.open(ns.path, encoding="utf-8-sig", errors="replace", newline="") as fh:
                reader = csv.DictReader(fh)
                for idx, row in enumerate(reader):
                    if idx >= ns.max_rows:
                        break
                    rows.append(row)
        _emit(json.dumps(probe_records(rows, pk_col=ns.pk), ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "score":
        if not os.path.isfile(ns.path):
            _emit(f"✘ 文件不存在：{ns.path}")
            return 2
        cfg = json.load(io.open(ns.path, encoding="utf-8", errors="replace"))
        _emit(json.dumps(score_scenarios(cfg), ensure_ascii=False, indent=2))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
