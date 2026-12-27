#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""readiness_calc.py — lj-industry-skill 确定性数据/文档探针、场景评分与人民币单位经济计算器（零依赖）。

模式：
  probe <data.csv|data.json> [--pk col]               结构化数据完整性与重复率探针
  doc-probe <file.pdf|dir> [--max-pages 30]           PDF/文档扫描页比例与复杂版面探针（判断是否须上 RAGFlow）
  score <scenarios.json>                              Phase 4 确定性加权场景评分与 TCO 汇总
  unit-econ [--input cfg.json | CLI flags]            人民币单任务单位经济模型：公有云分层 API vs 私有化/一体机固定摊销 + 盈亏平衡接管率红线
  --selfcheck                                         离线自检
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
        return {"rows": 0, "columns": 0, "readiness_grade_data_only": "D", "summary": "空数据集，无法评估就绪度"}
    cols, seen_c = [], set()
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
        miss, vals, num_ok = 0, set(), 0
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

    if n >= 1000 and miss_rate < 0.05 and (pk_dup_rate is None or pk_dup_rate < 0.01):
        grade = "A"
    elif n >= 200 and miss_rate < 0.15 and (pk_dup_rate is None or pk_dup_rate < 0.05):
        grade = "B"
    elif n >= 50 and miss_rate < 0.30:
        grade = "C"
    else:
        grade = "D"
    return {
        "rows": n, "columns": len(cols), "overall_missing_rate": miss_rate,
        "pk_column": pk_col or None, "pk_duplicate_rate": pk_dup_rate,
        "readiness_grade_data_only": grade, "column_stats": col_stats[:30],
        "caveat": "仅衡量数据完整性与规模，不替代业务流程/组织/合规就绪度评估。",
    }


def score_scenarios(cfg):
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


def calculate_unit_economics(
    monthly_tasks,
    human_unit_cost_yuan,
    avg_input_tokens=4000,
    avg_output_tokens=800,
    avg_steps=3.0,
    cache_hit_rate=0.5,
    fast_ratio=0.7,
    main_ratio=0.25,
    reason_ratio=0.05,
    fast_in_per_m=0.5,
    fast_out_per_m=1.5,
    main_in_per_m=2.0,
    main_out_per_m=8.0,
    reason_in_per_m=4.0,
    reason_out_per_m=16.0,
    takeover_rate=0.15,
    takeover_cost_yuan=None,
    appliance_capex_wan=60.0,
    depreciation_years=3.0,
    appliance_monthly_ops_yuan=8000.0,
):
    """人民币单任务单位经济模型：公有云分层 API vs 私有化/一体机固定摊销 + 盈亏平衡接管率。"""
    tasks = float(monthly_tasks)
    if tasks <= 0:
        raise ValueError("monthly_tasks 必须 > 0")
    human_c = float(human_unit_cost_yuan)
    if human_c < 0:
        raise ValueError("human_unit_cost_yuan 不能为负")
    if float(depreciation_years) <= 0:
        raise ValueError("depreciation_years 必须 > 0")
    if not (0.0 <= float(takeover_rate) <= 1.0):
        raise ValueError("takeover_rate 必须在 0~1 之间")
    if not (0.0 <= float(cache_hit_rate) <= 1.0):
        raise ValueError("cache_hit_rate 必须在 0~1 之间")
    # 审阅错误 AI 草稿 + 人工返工通常不低于纯人工直接干活（默认 1.1x），避免出现“100% 失败仍省钱”失真结论
    tk_cost = float(takeover_cost_yuan) if takeover_cost_yuan is not None else round(human_c * 1.1, 2)
    r_sum = max(1e-9, float(fast_ratio) + float(main_ratio) + float(reason_ratio))
    rf, rm, rr = fast_ratio / r_sum, main_ratio / r_sum, reason_ratio / r_sum

    # 加权每百万 token 输入/输出单价（人民币元）
    blended_in_per_m = rf * fast_in_per_m + rm * main_in_per_m + rr * reason_in_per_m
    blended_out_per_m = rf * fast_out_per_m + rm * main_out_per_m + rr * reason_out_per_m
    # Prompt Caching 命中部分按 25% 计费（国产主流缓存折价近似口径）
    eff_in_factor = (1.0 - float(cache_hit_rate)) + float(cache_hit_rate) * 0.25
    api_token_cost = (
        (float(avg_input_tokens) * float(avg_steps) * eff_in_factor / 1_000_000.0) * blended_in_per_m
        + (float(avg_output_tokens) * float(avg_steps) / 1_000_000.0) * blended_out_per_m
    )
    api_token_cost = round(api_token_cost, 4)

    takeover_expected = round(float(takeover_rate) * tk_cost, 4)
    cloud_unit = round(api_token_cost + takeover_expected, 4)

    # 私有化/国产一体机月固定成本（折旧 + 电费/运维）
    onprem_monthly_fixed = round(float(appliance_capex_wan) * 10000.0 / (float(depreciation_years) * 12.0)
                                 + float(appliance_monthly_ops_yuan), 2)
    onprem_fixed_per_task = round(onprem_monthly_fixed / tasks, 4)
    onprem_unit = round(onprem_fixed_per_task + takeover_expected, 4)

    # 临界月任务量：当 月任务量 > N 时，私有化固定摊销 < 公有云 API 费用
    breakeven_tasks_onprem = (int(onprem_monthly_fixed / api_token_cost) + 1) if api_token_cost > 0 else None

    # 盈亏平衡人工接管率红线：cloud_unit <= human_c ⇔ takeover_rate <= (human_c - api_token_cost) / tk_cost
    if tk_cost > 0:
        max_tk_cloud = round(max(0.0, min(1.0, (human_c - api_token_cost) / tk_cost)), 4)
        max_tk_onprem = round(max(0.0, min(1.0, (human_c - onprem_fixed_per_task) / tk_cost)), 4)
    else:
        max_tk_cloud, max_tk_onprem = 1.0, 1.0

    rec = ("公有云分层 API 更划算（当前月任务量低于私有化摊销临界点）"
           if (breakeven_tasks_onprem is None or tasks < breakeven_tasks_onprem)
           else "私有化/国产一体机单位成本更低（月任务量已超过固定摊销临界点）")
    if cloud_unit >= human_c and onprem_unit >= human_c:
        rec = "警告：按当前接管率与成本结构，公有云与私有化均高于原人工单件成本，须先降接管率或改写流程"

    return {
        "currency": "CNY(元)",
        "monthly_tasks": int(tasks),
        "human_unit_cost_yuan": human_c,
        "cloud_api_model": {
            "blended_in_yuan_per_m": round(blended_in_per_m, 3),
            "blended_out_yuan_per_m": round(blended_out_per_m, 3),
            "ai_token_cost_yuan": api_token_cost,
            "takeover_expected_yuan": takeover_expected,
            "total_unit_cost_yuan": cloud_unit,
            "monthly_total_yuan": round(cloud_unit * tasks, 2),
            "savings_vs_human_pct": round((human_c - cloud_unit) / human_c * 100.0, 1) if human_c > 0 else None,
            "max_takeover_rate_breakeven": max_tk_cloud,
        },
        "onprem_appliance_model": {
            "appliance_capex_wan": float(appliance_capex_wan),
            "depreciation_years": float(depreciation_years),
            "monthly_fixed_yuan": onprem_monthly_fixed,
            "fixed_cost_per_task_yuan": onprem_fixed_per_task,
            "takeover_expected_yuan": takeover_expected,
            "total_unit_cost_yuan": onprem_unit,
            "monthly_total_yuan": round(onprem_unit * tasks, 2),
            "savings_vs_human_pct": round((human_c - onprem_unit) / human_c * 100.0, 1) if human_c > 0 else None,
            "max_takeover_rate_breakeven": max_tk_onprem,
        },
        "breakeven_monthly_tasks_onprem_vs_cloud": breakeven_tasks_onprem,
        "recommendation": rec,
        "caveat": "价格参数须以当期实查人民币口径或采购报价为准；强合规数据不出域场景须以合规红线优先于纯单价。",
    }


def classify_doc_complexity(scanned_ratio, complex_layout_ratio):
    """基于扫描页占比与表格/图形密集页占比，客观判定知识库解析选型。"""
    if scanned_ratio >= 0.25 or complex_layout_ratio >= 0.35:
        return "high_complexity", "建议采用 RAGFlow 等深度版面解析 + OCR 引擎（普通文本切块会严重丢失表格与扫描件信息）"
    if scanned_ratio >= 0.05 or complex_layout_ratio >= 0.15:
        return "medium_complexity", "建议混合解析（纯文本走常规切块，扫描页/跨页表走深度版面解析）"
    return "low_complexity", "纯文本结构良好，轻量混合检索（BM25 + 向量 + 标题切段）即可胜任"


def probe_pdf_docs(target_path, max_pages=30):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"available": False, "error": "未安装 PyMuPDF，无法执行 PDF 版面探针"}
    pdf_files = []
    if os.path.isfile(target_path) and target_path.lower().endswith(".pdf"):
        pdf_files = [target_path]
    elif os.path.isdir(target_path):
        for dp, _dns, fns in os.walk(target_path):
            for fn in sorted(fns):
                if fn.lower().endswith(".pdf"):
                    pdf_files.append(os.path.join(dp, fn))
    if not pdf_files:
        return {"available": True, "files": 0, "error": "未找到 PDF 样本文件"}

    total_pages, scanned_pages, complex_pages, total_chars = 0, 0, 0, 0
    skipped_files = []
    for fp in pdf_files:
        try:
            doc = fitz.open(fp)
        except Exception as exc:
            skipped_files.append({"file": os.path.basename(fp), "reason": f"{type(exc).__name__}: {exc}"})
            continue
        try:
            if getattr(doc, "needs_pass", False):
                skipped_files.append({"file": os.path.basename(fp), "reason": "加密 PDF 需密码"})
                continue
            for i in range(min(len(doc), max_pages)):
                try:
                    page = doc[i]
                    txt = (page.get_text("text") or "").strip()
                    imgs = page.get_images(full=False)
                    drawings = page.get_drawings()
                except Exception:
                    continue
                total_pages += 1
                total_chars += len(txt)
                if len(txt) < 40 and len(imgs) >= 1:
                    scanned_pages += 1
                if len(drawings) >= 25 or len(imgs) >= 3:
                    complex_pages += 1
        finally:
            doc.close()

    scanned_ratio = round(scanned_pages / float(max(1, total_pages)), 3)
    complex_ratio = round(complex_pages / float(max(1, total_pages)), 3)
    level, advice = classify_doc_complexity(scanned_ratio, complex_ratio)
    return {
        "available": True,
        "files_scanned": len(pdf_files),
        "skipped_files": skipped_files,
        "pages_sampled": total_pages,
        "avg_chars_per_page": round(total_chars / float(max(1, total_pages)), 1),
        "scanned_page_ratio": scanned_ratio,
        "complex_layout_ratio": complex_ratio,
        "complexity_level": level,
        "parsing_recommendation": advice,
    }


UNIT_ECON_ALLOWED_KEYS = frozenset((
    "monthly_tasks", "human_unit_cost_yuan", "avg_input_tokens", "avg_output_tokens",
    "avg_steps", "cache_hit_rate", "fast_ratio", "main_ratio", "reason_ratio",
    "fast_in_per_m", "fast_out_per_m", "main_in_per_m", "main_out_per_m",
    "reason_in_per_m", "reason_out_per_m", "takeover_rate", "takeover_cost_yuan",
    "appliance_capex_wan", "depreciation_years", "appliance_monthly_ops_yuan",
))


def filter_unit_econ_cfg(cfg):
    if not isinstance(cfg, dict):
        raise ValueError("unit-econ JSON 顶层必须是对象")
    filtered = {k: v for k, v in cfg.items() if k in UNIT_ECON_ALLOWED_KEYS}
    ignored = sorted(set(cfg) - UNIT_ECON_ALLOWED_KEYS)
    return filtered, ignored


def _selfcheck():
    checks = []
    def ok(name, cond):
        checks.append((name, bool(cond)))

    rows = [{"id": str(i), "amt": str(i * 10), "note": "" if i % 10 == 0 else "ok"} for i in range(250)]
    pr = probe_records(rows, pk_col="id")
    sc = score_scenarios({
        "weights": {"value": 3, "feasibility": 2, "data": 1},
        "scenarios": [
            {"name": "客服问答", "scores": {"value": 4, "feasibility": 5, "data": 4}, "tco_wan": {"api": 3, "impl": 5}},
            {"name": "自动排产", "scores": {"value": 5, "feasibility": 2, "data": 2}, "tco_wan": {"gpu": 20, "impl": 40}},
        ],
    })
    ok("CSV probe grade B + 0 dup", pr["readiness_grade_data_only"] == "B" and pr["pk_duplicate_rate"] == 0.0)
    ok("scenario scorer ranks correctly", sc["ranked_scenarios"][0]["name"] == "客服问答" and sc["ranked_scenarios"][0]["tco_total_wan"] == 8.0)

    ue = calculate_unit_economics(monthly_tasks=5000, human_unit_cost_yuan=15.0,
                                  appliance_capex_wan=60.0, depreciation_years=3.0,
                                  appliance_monthly_ops_yuan=8000.0, takeover_rate=0.15)
    ok("unit-econ low volume favors cloud over appliance",
       ue["cloud_api_model"]["total_unit_cost_yuan"] < ue["onprem_appliance_model"]["total_unit_cost_yuan"])
    ok("unit-econ breakeven monthly tasks positive", (ue["breakeven_monthly_tasks_onprem_vs_cloud"] or 0) > 100000)
    ok("unit-econ high takeover rate flagged",
       "警告" in calculate_unit_economics(monthly_tasks=1000, human_unit_cost_yuan=5.0,
                                          takeover_rate=0.95, takeover_cost_yuan=6.0)["recommendation"])
    ue_100 = calculate_unit_economics(monthly_tasks=5000, human_unit_cost_yuan=15.0, takeover_rate=1.0)
    ok("unit-econ 100% takeover loses money and breakeven < 1.0",
       ue_100["cloud_api_model"]["savings_vs_human_pct"] < 0
       and ue["cloud_api_model"]["max_takeover_rate_breakeven"] < 1.0)
    bad_dep = False
    try:
        calculate_unit_economics(monthly_tasks=100, human_unit_cost_yuan=10, depreciation_years=0)
    except ValueError:
        bad_dep = True
    ok("unit-econ rejects depreciation_years=0", bad_dep)
    flt, ign = filter_unit_econ_cfg({"monthly_tasks": 100, "human_unit_cost_yuan": 10, "scenario": "demo"})
    ok("unit-econ JSON ignores unknown metadata keys", "scenario" in ign and "scenario" not in flt)
    ok("doc complexity classifier",
       classify_doc_complexity(0.4, 0.1)[0] == "high_complexity"
       and classify_doc_complexity(0.0, 0.05)[0] == "low_complexity")

    misses = [n for n, passed in checks if not passed]
    _emit("[readiness-calc-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="lj-industry-skill 数据/文档探针、评分与人民币单位经济计算器")
    sub = ap.add_subparsers(dest="cmd")

    p_pr = sub.add_parser("probe")
    p_pr.add_argument("path")
    p_pr.add_argument("--pk", default="")
    p_pr.add_argument("--max-rows", type=int, default=50000)

    p_dp = sub.add_parser("doc-probe")
    p_dp.add_argument("path")
    p_dp.add_argument("--max-pages", type=int, default=30)

    p_sc = sub.add_parser("score")
    p_sc.add_argument("path")

    p_ue = sub.add_parser("unit-econ")
    p_ue.add_argument("--input", default="", help="JSON 参数文件")
    p_ue.add_argument("--monthly-tasks", type=int, default=10000)
    p_ue.add_argument("--human-unit-cost", type=float, default=12.0, help="原人工单件成本（人民币元）")
    p_ue.add_argument("--takeover-rate", type=float, default=0.15, help="人工接管率 0~1")
    p_ue.add_argument("--appliance-capex-wan", type=float, default=60.0, help="私有化/一体机一次性投入（万元）")
    p_ue.add_argument("--appliance-monthly-ops", type=float, default=8000.0, help="私有化月均电费/运维（元）")
    p_ue.add_argument("--avg-input-tokens", type=int, default=4000)
    p_ue.add_argument("--avg-output-tokens", type=int, default=800)
    p_ue.add_argument("--avg-steps", type=float, default=3.0)
    p_ue.add_argument("--cache-hit-rate", type=float, default=0.5)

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
                for idx, row in enumerate(csv.DictReader(fh)):
                    if idx >= ns.max_rows:
                        break
                    rows.append(row)
        _emit(json.dumps(probe_records(rows, pk_col=ns.pk), ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "doc-probe":
        if not os.path.exists(ns.path):
            _emit(f"✘ 路径不存在：{ns.path}")
            return 2
        _emit(json.dumps(probe_pdf_docs(ns.path, max_pages=ns.max_pages), ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "score":
        if not os.path.isfile(ns.path):
            _emit(f"✘ 文件不存在：{ns.path}")
            return 2
        cfg = json.load(io.open(ns.path, encoding="utf-8", errors="replace"))
        _emit(json.dumps(score_scenarios(cfg), ensure_ascii=False, indent=2))
        return 0
    if ns.cmd == "unit-econ":
        try:
            if ns.input:
                cfg = json.load(io.open(ns.input, encoding="utf-8", errors="replace"))
                filtered, ignored = filter_unit_econ_cfg(cfg)
                res = calculate_unit_economics(**filtered)
                if ignored:
                    res["ignored_keys"] = ignored
            else:
                res = calculate_unit_economics(
                    monthly_tasks=ns.monthly_tasks,
                    human_unit_cost_yuan=ns.human_unit_cost,
                    avg_input_tokens=ns.avg_input_tokens,
                    avg_output_tokens=ns.avg_output_tokens,
                    avg_steps=ns.avg_steps,
                    cache_hit_rate=ns.cache_hit_rate,
                    takeover_rate=ns.takeover_rate,
                    appliance_capex_wan=ns.appliance_capex_wan,
                    appliance_monthly_ops_yuan=ns.appliance_monthly_ops,
                )
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            _emit(f"✘ 参数错误：{exc}")
            return 2
        _emit(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
