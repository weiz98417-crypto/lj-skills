#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""roi_calc.py — 立项提案确定性财务引擎（单一主口径，从根本上杜绝表间数字打架）。

设计原则：
  三场景表与敏感性表必须使用**同一个** ROI 成本分母函数（默认 `avg3y`：3 年年均总成本
  `(首年总成本 + 稳态年成本×2) / 3`），使得「中性场景」与「敏感性·收益不变」的 ROI
  在数学上恒等。如需切换口径，显式传 `--roi-basis year1|steady|avg3y`，所有表头同步标注分母。

用法:
  python scripts/roi_calc.py --capex 12 --opex 6 --annual-benefit 35 [--roi-basis avg3y]
  python scripts/roi_calc.py --capex 12 --opex 6 --headcount 10 --monthly-salary 15000 --hours-saved 1.0 --format md
  python scripts/roi_calc.py --input params.json --format json
  python scripts/roi_calc.py --selfcheck
"""

import argparse
import io
import json
import sys

ROI_BASIS_LABEL = {
    "avg3y": "3年均摊年成本",
    "year1": "首年总成本",
    "steady": "稳态年成本",
}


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


def compute_time_saving_wan(headcount, monthly_salary_yuan, hours_saved_per_day,
                            workdays=250, value_multiplier=1.0):
    """按 roi-calculator.md §2.2 公式计算年化时间节省收益（万元/年）。"""
    hourly = float(monthly_salary_yuan) / 21.75 / 8.0
    yuan = float(hours_saved_per_day) * float(headcount) * hourly * float(workdays) * float(value_multiplier)
    return round(yuan / 10000.0, 2), round(hourly, 2)


def roi_denominator(basis, year1_cost, ongoing_cost, avg_3y_cost):
    if basis == "year1":
        return year1_cost
    if basis == "steady":
        return ongoing_cost if ongoing_cost > 0 else year1_cost
    return avg_3y_cost


def _roi_metrics(annual_benefit_wan, denom_cost_wan, total_invest_wan):
    roi_pct = None if denom_cost_wan <= 0 else round((annual_benefit_wan - denom_cost_wan) / denom_cost_wan * 100.0, 1)
    payback_m = None if annual_benefit_wan <= 0 else round(total_invest_wan / (annual_benefit_wan / 12.0), 1)
    return roi_pct, payback_m


def calculate_proposal(capex_wan, opex_wan, annual_benefit_wan,
                       hidden_cost_pct=0.0, scenarios=None,
                       year1_benefit_ratio=0.5, roi_basis="avg3y", extra_meta=None):
    """返回完整、全表同口径的财务测算字典（单位：万元）。"""
    if roi_basis not in ROI_BASIS_LABEL:
        raise ValueError("未知 roi_basis=%r（可选：avg3y/year1/steady）" % (roi_basis,))
    capex = float(capex_wan)
    opex = float(opex_wan)
    base_benefit = float(annual_benefit_wan)
    hidden = round((capex + opex) * (float(hidden_cost_pct) / 100.0), 2)
    year1_cost = round(capex + opex + hidden, 2)
    ongoing_cost = round(opex, 2)
    annual_avg_cost = round((year1_cost + ongoing_cost * 2) / 3.0, 2)
    denom = roi_denominator(roi_basis, year1_cost, ongoing_cost, annual_avg_cost)

    scen_cfg = scenarios or [("保守", 0.7), ("中性", 1.0), ("乐观", 1.3)]
    scenario_rows = []
    for label, mult in scen_cfg:
        ben = round(base_benefit * float(mult), 2)
        roi_main, pb = _roi_metrics(ben, denom, year1_cost)
        scenario_rows.append({
            "scenario": label,
            "multiplier": float(mult),
            "annual_benefit_wan": ben,
            "roi_denominator_wan": denom,
            "roi_pct": roi_main,
            "payback_months": pb,
        })

    cashflow = []
    cum = 0.0
    for yr in (1, 2, 3):
        cost = year1_cost if yr == 1 else ongoing_cost
        ben = round(base_benefit * (float(year1_benefit_ratio) if yr == 1 else 1.0), 2)
        net = round(ben - cost, 2)
        cum = round(cum + net, 2)
        cashflow.append({
            "year": yr,
            "cost_wan": cost,
            "benefit_wan": ben,
            "net_wan": net,
            "cumulative_net_wan": cum,
        })

    sensitivity = []
    for label, mult in (("收益下调20%", 0.8), ("收益不变", 1.0), ("收益上调20%", 1.2)):
        ben = round(base_benefit * mult, 2)
        roi_s, pb_s = _roi_metrics(ben, denom, year1_cost)
        sensitivity.append({
            "label": label,
            "annual_benefit_wan": ben,
            "roi_denominator_wan": denom,
            "roi_pct": roi_s,
            "payback_months": pb_s,
        })

    out = {
        "unit": "万元",
        "roi_basis": roi_basis,
        "roi_basis_label": ROI_BASIS_LABEL[roi_basis],
        "roi_denominator_wan": denom,
        "inputs": {
            "capex_wan": capex,
            "opex_wan": opex,
            "hidden_cost_pct": float(hidden_cost_pct),
            "hidden_cost_wan": hidden,
            "year1_total_cost_wan": year1_cost,
            "ongoing_annual_cost_wan": ongoing_cost,
            "avg_3y_annual_cost_wan": annual_avg_cost,
            "base_annual_benefit_wan": base_benefit,
            "year1_benefit_ratio": float(year1_benefit_ratio),
        },
        "scenarios": scenario_rows,
        "cashflow_3y": cashflow,
        "sensitivity": sensitivity,
        "disclaimer": "仅供参考，不构成投资决策；所有假设参数须按项目实际基数核实。",
    }
    if extra_meta:
        out["benefit_derivation"] = extra_meta
    return out


def render_markdown(res):
    basis_desc = f"{res['roi_basis_label']} {res['roi_denominator_wan']} 万元"
    lines = [
        f"### 三场景 ROI 测算（主口径分母：{basis_desc}）",
        "",
        "| 场景 | 收益系数 | 年化收益（万元） | ROI | 回本周期（月） |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in res["scenarios"]:
        roi_s = "—" if r["roi_pct"] is None else f"{r['roi_pct']}%"
        pb_s = "—" if r["payback_months"] is None else f"{r['payback_months']}"
        lines.append(f"| {r['scenario']} | {r['multiplier']:.1f}× | {r['annual_benefit_wan']} | {roi_s} | {pb_s} |")
    lines += [
        "",
        "### 3 年现金流预测（中性场景，单位：万元）",
        "",
        "| 年份 | 投入 | 收益 | 当年净收益 | 累计净收益 |",
        "|---|---:|---:|---:|---:|",
    ]
    for c in res["cashflow_3y"]:
        lines.append(f"| 第{c['year']}年 | {c['cost_wan']} | {c['benefit_wan']} | {c['net_wan']} | {c['cumulative_net_wan']} |")
    lines += [
        "",
        f"### 敏感性分析（同口径分母：{basis_desc}）",
        "",
        "| 情形 | 年化收益（万元） | ROI | 回本周期（月） |",
        "|---|---:|---:|---:|",
    ]
    for s in res["sensitivity"]:
        roi_s = "—" if s["roi_pct"] is None else f"{s['roi_pct']}%"
        pb_s = "—" if s["payback_months"] is None else f"{s['payback_months']}"
        lines.append(f"| {s['label']} | {s['annual_benefit_wan']} | {roi_s} | {pb_s} |")
    lines += ["", f"> {res['disclaimer']}"]
    return "\n".join(lines)


def _build_parser():
    ap = argparse.ArgumentParser(description="AI 立项提案确定性 ROI 测算引擎（全表统一分母）")
    ap.add_argument("--input", default="", help="JSON 参数文件（可覆盖 CLI 参数）")
    ap.add_argument("--capex", type=float, default=None, help="一次性建设/数据/培训投入（万元）")
    ap.add_argument("--opex", type=float, default=None, help="年化持续成本：订阅/API/运维（万元/年）")
    ap.add_argument("--annual-benefit", type=float, default=None, help="直接给出的年化收益（万元/年）")
    ap.add_argument("--hidden-cost-pct", type=float, default=10.0, help="隐性成本比例（%%，默认 10）")
    ap.add_argument("--year1-benefit-ratio", type=float, default=0.5, help="第1年收益折算系数（默认 0.5）")
    ap.add_argument("--roi-basis", choices=("avg3y", "year1", "steady"), default="avg3y")
    ap.add_argument("--headcount", type=float, default=None)
    ap.add_argument("--monthly-salary", type=float, default=None, help="月薪（元/人/月）")
    ap.add_argument("--hours-saved", type=float, default=None, help="每人每天节省小时数")
    ap.add_argument("--workdays", type=float, default=250.0)
    ap.add_argument("--value-multiplier", type=float, default=1.0)
    ap.add_argument("--format", choices=("md", "json", "both"), default="both")
    return ap


def _selfcheck():
    checks = []
    def ok(name, cond):
        checks.append((name, bool(cond)))

    ben, hourly = compute_time_saving_wan(10, 15000, 1.0, 250)
    ok("hourly rate matches doc example (~86)", 85.5 <= hourly <= 86.5)
    ok("annual time saving matches doc example (~21.5万)", 21.0 <= ben <= 22.0)

    res = calculate_proposal(capex_wan=10, opex_wan=5, annual_benefit_wan=30,
                             hidden_cost_pct=10, year1_benefit_ratio=0.5)
    ok("year1 cost = 16.5", res["inputs"]["year1_total_cost_wan"] == 16.5)
    ok("neutral payback = 6.6 months", res["scenarios"][1]["payback_months"] == 6.6)
    # 根本不变式：三场景·中性 ROI 必须恒等于敏感性·收益不变 ROI
    ok("neutral ROI strictly equals sensitivity base ROI",
       res["scenarios"][1]["roi_pct"] == res["sensitivity"][1]["roi_pct"])
    ok("cumulative cashflow matches sum of nets",
       round(sum(c["net_wan"] for c in res["cashflow_3y"]), 2)
       == res["cashflow_3y"][-1]["cumulative_net_wan"])
    ok("markdown contains disclaimer and basis",
       "仅供参考，不构成投资决策" in render_markdown(res) and "3年均摊年成本" in render_markdown(res))
    ok("zero benefit handles payback gracefully",
       calculate_proposal(10, 5, 0)["scenarios"][1]["payback_months"] is None)
    ok("argparse format_help renders without percent-format error",
       "--hidden-cost-pct" in _build_parser().format_help())

    misses = [n for n, passed in checks if not passed]
    _emit("[roi-calc-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = _build_parser()
    ns = ap.parse_args(args_in)

    cfg = {}
    if ns.input:
        with io.open(ns.input, encoding="utf-8") as fh:
            cfg = json.load(fh)
    capex = ns.capex if ns.capex is not None else cfg.get("capex_wan")
    opex = ns.opex if ns.opex is not None else cfg.get("opex_wan", 0.0)
    if capex is None:
        _emit("✘ 必须提供 --capex（或 JSON 中的 capex_wan）")
        return 2

    extra = None
    ben = ns.annual_benefit if ns.annual_benefit is not None else cfg.get("annual_benefit_wan")
    if ben is None:
        hc = ns.headcount if ns.headcount is not None else cfg.get("headcount")
        sal = ns.monthly_salary if ns.monthly_salary is not None else cfg.get("monthly_salary_yuan")
        hs = ns.hours_saved if ns.hours_saved is not None else cfg.get("hours_saved_per_day")
        if None in (hc, sal, hs):
            _emit("✘ 必须提供 --annual-benefit，或同时提供 --headcount --monthly-salary --hours-saved")
            return 2
        ben, hourly = compute_time_saving_wan(hc, sal, hs, ns.workdays, ns.value_multiplier)
        extra = {"method": "time_saving", "headcount": hc, "monthly_salary_yuan": sal,
                 "hourly_rate_yuan": hourly, "hours_saved_per_day": hs,
                 "workdays": ns.workdays, "value_multiplier": ns.value_multiplier}

    res = calculate_proposal(capex, opex, ben,
                             hidden_cost_pct=ns.hidden_cost_pct,
                             year1_benefit_ratio=ns.year1_benefit_ratio,
                             roi_basis=ns.roi_basis,
                             extra_meta=extra)
    if ns.format == "json":
        _emit(json.dumps(res, ensure_ascii=False, indent=2))
    elif ns.format == "md":
        _emit(render_markdown(res))
    else:
        _emit(render_markdown(res))
        _emit("")
        _emit("```json")
        _emit(json.dumps(res, ensure_ascii=False, indent=2))
        _emit("```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
