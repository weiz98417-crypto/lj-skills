#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""roi_calc.py — 立项提案确定性财务引擎（统一分母 + NPV/IRR + AI Token/HITL Full TCO + 分期拨款）。

设计原则：
  1. 三场景表与敏感性表必须使用**同一个** ROI 成本分母函数（默认 `avg3y`：3 年年均总成本
     `(首年总成本 + 稳态年成本×2) / 3`），使得「中性场景」与「敏感性·收益不变」的 ROI 在数学上恒等。
  2. 2026 企业 AI 财务核算：支持折现率 NPV 与确定性 IRR（无期初资本支出或未回正时显式输出 null 并附原因，
     绝不编造）；支持 Agent 多轮调用 Token 成本、语义缓存折扣、人工接管（HITL）隐性人力成本与
     单次成功交付成本（Cost per Successful Outcome），以及 70%/90%/100% 网关预算熔断线与 90 天分期拨款敞口。

用法:
  python scripts/roi_calc.py --capex 12 --opex 6 --annual-benefit 35 [--discount-rate 8] [--stage-gate]
  python scripts/roi_calc.py --capex 15 --opex 4 --daily-tasks 500 --calls-per-task 4 --hitl-rate 0.15 --annual-benefit 48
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


def compute_ai_tco(
    daily_tasks,
    workdays=250.0,
    calls_per_task=3.0,
    tokens_per_call_k=4.0,
    price_per_1k_yuan=0.004,
    cache_hit_rate=0.25,
    cache_discount=0.20,
    hitl_rate=0.15,
    hitl_minutes=5.0,
    hitl_hourly_yuan=86.0,
    gateway_annual_wan=0.0,
    task_success_rate=0.90,
    steady_non_ai_opex_wan=0.0,
):
    """核算 Agent 多轮 Token + 语义缓存 + HITL 人工接管 + 网关可观测 Full TCO。"""
    dt = max(0.0, float(daily_tasks))
    wd = max(1.0, float(workdays))
    annual_tasks = dt * wd
    calls = max(1.0, float(calls_per_task))
    ktok = max(0.0, float(tokens_per_call_k))
    price = max(0.0, float(price_per_1k_yuan))
    chr_val = min(1.0, max(0.0, float(cache_hit_rate)))
    cdisc = min(1.0, max(0.0, float(cache_discount)))
    hrate = min(1.0, max(0.0, float(hitl_rate)))
    hmin = max(0.0, float(hitl_minutes))
    hhour = max(0.0, float(hitl_hourly_yuan))
    gw_wan = max(0.0, float(gateway_annual_wan))
    srate = min(1.0, max(0.01, float(task_success_rate)))

    effective_price_factor = (1.0 - chr_val) + chr_val * cdisc
    raw_token_yuan = annual_tasks * calls * ktok * price
    net_token_yuan = raw_token_yuan * effective_price_factor
    hitl_yuan = annual_tasks * hrate * (hmin / 60.0) * hhour
    gw_yuan = gw_wan * 10000.0

    ai_opex_yuan = net_token_yuan + hitl_yuan + gw_yuan
    full_steady_yuan = ai_opex_yuan + float(steady_non_ai_opex_wan) * 10000.0
    successful_tasks = annual_tasks * srate
    cost_per_outcome = round(full_steady_yuan / successful_tasks, 4) if successful_tasks > 0 else None

    monthly_token_gw_yuan = (net_token_yuan + gw_yuan) / 12.0
    monthly_ceiling = round(monthly_token_gw_yuan * 1.25, 2)  # 预留 25% 峰值缓冲作为硬上限

    return {
        "daily_tasks": dt,
        "annual_tasks": round(annual_tasks, 0),
        "calls_per_task": calls,
        "tokens_per_call_k": ktok,
        "price_per_1k_yuan": price,
        "cache_hit_rate": chr_val,
        "hitl_rate": hrate,
        "hitl_minutes": hmin,
        "hitl_hourly_yuan": round(hhour, 2),
        "task_success_rate": srate,
        "annual_token_cost_wan": round(net_token_yuan / 10000.0, 2),
        "annual_token_saved_by_cache_wan": round((raw_token_yuan - net_token_yuan) / 10000.0, 2),
        "annual_hitl_labor_cost_wan": round(hitl_yuan / 10000.0, 2),
        "gateway_annual_wan": round(gw_wan, 2),
        "annual_ai_opex_wan": round(ai_opex_yuan / 10000.0, 2),
        "cost_per_successful_outcome_yuan": cost_per_outcome,
        "budget_guardrails_monthly_yuan": {
            "expected_monthly_yuan": round(monthly_token_gw_yuan, 2),
            "warn_70pct_yuan": round(monthly_ceiling * 0.70, 2),
            "downgrade_90pct_yuan": round(monthly_ceiling * 0.90, 2),
            "hard_cap_100pct_yuan": monthly_ceiling,
        },
    }


def compute_npv(cashflows, discount_rate_pct):
    r = float(discount_rate_pct) / 100.0
    if r <= -1.0:
        raise ValueError("折现率不能 <= -100%")
    total = 0.0
    for t, cf in enumerate(cashflows):
        total += float(cf) / ((1.0 + r) ** t)
    return round(total, 2)


def compute_irr_pct(cashflows):
    """对标准资本预算现金流 [t0, t1, t2, t3] 求确定性 IRR（%）；不可解时返回 (None, reason)。"""
    if not cashflows or len(cashflows) < 2:
        return None, "现金流期数不足"
    cf0 = float(cashflows[0])
    if cf0 >= 0:
        return None, "无期初资本支出（纯 OPEX 模式），IRR 不适用"
    if sum(float(x) for x in cashflows) <= 0:
        return None, "3 年累计净现金流未回正，IRR <= 0%"

    def f(rate):
        return sum(float(c) / ((1.0 + rate) ** t) for t, c in enumerate(cashflows))

    lo, hi = -0.90, 20.0
    f_lo, f_hi = f(lo), f(hi)
    if f_lo * f_hi > 0:
        return None, "现金流多次变号或超出常规区间，IRR 不收敛"
    for _ in range(90):
        mid = (lo + hi) / 2.0
        f_mid = f(mid)
        if abs(f_mid) < 1e-7:
            lo = hi = mid
            break
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    irr = (lo + hi) / 2.0
    return round(irr * 100.0, 1), "ok"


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
                       year1_benefit_ratio=0.5, roi_basis="avg3y",
                       discount_rate_pct=8.0, stage_gate=False, pilot_ratio=0.30,
                       ai_tco=None, extra_meta=None):
    """返回完整、全表同口径的财务测算字典（单位：万元）。"""
    if roi_basis not in ROI_BASIS_LABEL:
        raise ValueError("未知 roi_basis=%r（可选：avg3y/year1/steady）" % (roi_basis,))
    capex = float(capex_wan)
    opex = float(opex_wan)
    base_benefit = float(annual_benefit_wan)
    h_ratio = float(hidden_cost_pct) / 100.0
    hidden = round((capex + opex) * h_ratio, 2)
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

    # 资本预算 4 时点现金流 [t0, t1, t2, t3]，保证 t0 + t1 == 第1年净收益
    t0_outlay = round(capex * (1.0 + h_ratio), 2)
    t1_opex = round(year1_cost - t0_outlay, 2)
    y1_ben = cashflow[0]["benefit_wan"]
    capital_cfs = [
        round(-t0_outlay, 2),
        round(y1_ben - t1_opex, 2),
        cashflow[1]["net_wan"],
        cashflow[2]["net_wan"],
    ]
    npv_wan = compute_npv(capital_cfs, discount_rate_pct)
    irr_pct, irr_note = compute_irr_pct(capital_cfs)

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
            "discount_rate_pct": float(discount_rate_pct),
        },
        "financial_metrics": {
            "discount_rate_pct": float(discount_rate_pct),
            "capital_cashflows_t0_t3_wan": capital_cfs,
            "npv_3y_wan": npv_wan,
            "irr_3y_pct": irr_pct,
            "irr_status": irr_note,
        },
        "scenarios": scenario_rows,
        "cashflow_3y": cashflow,
        "sensitivity": sensitivity,
        "disclaimer": "仅供参考，不构成投资决策；所有假设参数须按项目实际基数核实。",
    }
    if ai_tco:
        out["ai_tco"] = ai_tco
    if stage_gate:
        pr = min(0.90, max(0.10, float(pilot_ratio)))
        p1_wan = round(year1_cost * pr, 2)
        p2_wan = round(year1_cost - p1_wan, 2)
        out["stage_gate"] = {
            "pilot_days": 90,
            "pilot_ratio": round(pr, 2),
            "phase1_pilot_budget_wan": p1_wan,
            "max_downside_exposure_wan": p1_wan,
            "phase2_scale_unlock_wan": p2_wan,
            "unlock_rule": "首期 90 天试点达到预设准确率、人工接管率与单次成功交付成本红线后，解锁二期预算；未达标即按退出机制止损。",
        }
    if extra_meta:
        out["benefit_derivation"] = extra_meta
    return out


def render_markdown(res):
    basis_desc = f"{res['roi_basis_label']} {res['roi_denominator_wan']} 万元"
    fm = res["financial_metrics"]
    irr_disp = f"{fm['irr_3y_pct']}%" if fm["irr_3y_pct"] is not None else f"不适用（{fm['irr_status']}）"
    lines = [
        f"### 三场景 ROI 测算（主口径分母：{basis_desc}）",
        "",
        f"- **3 年净现值（NPV，折现率 {fm['discount_rate_pct']}%）**：`{fm['npv_3y_wan']} 万元` · **内部收益率（IRR）**：`{irr_disp}`",
        "",
        "| 场景 | 收益系数 | 年化收益（万元） | ROI | 回本周期（月） |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in res["scenarios"]:
        roi_s = "—" if r["roi_pct"] is None else f"{r['roi_pct']}%"
        pb_s = "—" if r["payback_months"] is None else f"{r['payback_months']}"
        lines.append(f"| {r['scenario']} | {r['multiplier']:.1f}× | {r['annual_benefit_wan']} | {roi_s} | {pb_s} |")

    if res.get("ai_tco"):
        t = res["ai_tco"]
        bg = t["budget_guardrails_monthly_yuan"]
        cpo = "—" if t["cost_per_successful_outcome_yuan"] is None else f"¥{t['cost_per_successful_outcome_yuan']}"
        lines += [
            "",
            "### AI 运行态全成本（Full TCO）与预算熔断线",
            "",
            "| 成本项 / 治理指标 | 测算值 | 口径说明 |",
            "|---|---:|---|",
            f"| 年化模型 Token 净成本 | {t['annual_token_cost_wan']} 万元/年 | 日均 {int(t['daily_tasks'])} 单 × {t['calls_per_task']} 轮 × {t['tokens_per_call_k']}k Tokens（缓存命中率 {int(t['cache_hit_rate']*100)}%，已省 {t['annual_token_saved_by_cache_wan']} 万） |",
            f"| 人工复核接管（HITL）隐性成本 | {t['annual_hitl_labor_cost_wan']} 万元/年 | 接管率 {int(t['hitl_rate']*100)}% × 单次 {t['hitl_minutes']} 分钟 × 时薪 ¥{t['hitl_hourly_yuan']} |",
            f"| 向量库 / 网关 / 评测底座 | {t['gateway_annual_wan']} 万元/年 | 持续可观测、限流与检索基础设施 |",
            f"| **单次成功交付成本** | **{cpo} / 单** | 含 Token、接管人力与稳态运维（有效交付率 {int(t['task_success_rate']*100)}%） |",
            f"| **月度网关预算熔断阈值** | **¥{bg['hard_cap_100pct_yuan']} / 月** | 70%（¥{bg['warn_70pct_yuan']}）告警 · 90%（¥{bg['downgrade_90pct_yuan']}）切轻量模型 · 100% 硬封顶转人工 |",
        ]

    if res.get("stage_gate"):
        sg = res["stage_gate"]
        lines += [
            "",
            "### 分期拨款与止损敞口（Stage-Gate）",
            "",
            f"- **首期试点拨款（{sg['pilot_days']} 天）**：`{sg['phase1_pilot_budget_wan']} 万元`（最大止损风险敞口锁定在此金额）",
            f"- **二期扩量预算**：`{sg['phase2_scale_unlock_wan']} 万元`（{sg['unlock_rule']}）",
        ]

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
    ap = argparse.ArgumentParser(description="AI 立项提案确定性 ROI / NPV / IRR / Full TCO 测算引擎")
    ap.add_argument("--input", default="", help="JSON 参数文件（可覆盖 CLI 参数）")
    ap.add_argument("--capex", type=float, default=None, help="一次性建设/数据/培训投入（万元）")
    ap.add_argument("--opex", type=float, default=None, help="非模型基础年运维/订阅成本（万元/年）")
    ap.add_argument("--annual-benefit", type=float, default=None, help="直接给出的年化收益（万元/年）")
    ap.add_argument("--hidden-cost-pct", type=float, default=10.0, help="隐性成本比例（%%，默认 10）")
    ap.add_argument("--year1-benefit-ratio", type=float, default=0.5, help="第1年收益折算系数（默认 0.5）")
    ap.add_argument("--discount-rate", type=float, default=8.0, help="NPV 折现率（%%，默认 8.0）")
    ap.add_argument("--roi-basis", choices=("avg3y", "year1", "steady"), default="avg3y")
    ap.add_argument("--stage-gate", action="store_true", help="启用 90 天试点分期拨款测算")
    ap.add_argument("--pilot-ratio", type=float, default=0.30, help="首期试点拨款比例（默认 0.30）")
    # 人效折算参数
    ap.add_argument("--headcount", type=float, default=None)
    ap.add_argument("--monthly-salary", type=float, default=None, help="月薪（元/人/月）")
    ap.add_argument("--hours-saved", type=float, default=None, help="每人每天节省小时数")
    ap.add_argument("--workdays", type=float, default=250.0)
    ap.add_argument("--value-multiplier", type=float, default=1.0)
    # 2026 AI Token & HITL Full TCO 参数
    ap.add_argument("--daily-tasks", type=float, default=None, help="日均 AI 任务单量（启用 AI Full TCO 核算）")
    ap.add_argument("--calls-per-task", type=float, default=3.0, help="单任务平均模型调用轮次（默认 3.0）")
    ap.add_argument("--tokens-per-call", type=float, default=4.0, help="单轮平均千 Token 数 kTokens（默认 4.0）")
    ap.add_argument("--price-per-1k-tokens", type=float, default=0.004, help="每千 Token 综合单价（元，默认 0.004）")
    ap.add_argument("--cache-hit-rate", type=float, default=0.25, help="缓存命中率 0~1（默认 0.25）")
    ap.add_argument("--hitl-rate", type=float, default=0.15, help="人工复核接管率 0~1（默认 0.15）")
    ap.add_argument("--hitl-minutes", type=float, default=5.0, help="单次人工接管分钟数（默认 5.0）")
    ap.add_argument("--hitl-hourly-yuan", type=float, default=None, help="接管人员时薪（元/时，默认按月薪或 86）")
    ap.add_argument("--gateway-annual-wan", type=float, default=0.0, help="向量库/网关/评测年化成本（万元/年）")
    ap.add_argument("--task-success-rate", type=float, default=0.90, help="任务有效交付率 0~1（默认 0.90）")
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
                             hidden_cost_pct=10, year1_benefit_ratio=0.5,
                             discount_rate_pct=8.0, stage_gate=True, pilot_ratio=0.30)
    ok("year1 cost = 16.5", res["inputs"]["year1_total_cost_wan"] == 16.5)
    ok("neutral payback = 6.6 months", res["scenarios"][1]["payback_months"] == 6.6)
    ok("neutral ROI strictly equals sensitivity base ROI",
       res["scenarios"][1]["roi_pct"] == res["sensitivity"][1]["roi_pct"])
    ok("cumulative cashflow matches sum of nets",
       round(sum(c["net_wan"] for c in res["cashflow_3y"]), 2)
       == res["cashflow_3y"][-1]["cumulative_net_wan"])
    # 资本预算现金流守恒：t0 + t1 必须恒等于第 1 年净收益
    cfs = res["financial_metrics"]["capital_cashflows_t0_t3_wan"]
    ok("capital cashflows t0+t1 equals year1 net",
       round(cfs[0] + cfs[1], 2) == res["cashflow_3y"][0]["net_wan"])
    # NPV(IRR) ≈ 0 数学验算
    irr = res["financial_metrics"]["irr_3y_pct"]
    ok("IRR solves NPV(IRR) ~= 0 and NPV@8% > 0",
       irr is not None and abs(compute_npv(cfs, irr)) <= 0.15 and res["financial_metrics"]["npv_3y_wan"] > 0)
    # 纯 OPEX（capex=0）不瞎算 IRR
    pure_opex = calculate_proposal(capex_wan=0, opex_wan=8, annual_benefit_wan=20)
    ok("zero capex returns null IRR with clear explanation",
       pure_opex["financial_metrics"]["irr_3y_pct"] is None
       and "纯 OPEX" in pure_opex["financial_metrics"]["irr_status"])
    # Stage-Gate 首期与二期之和恒等于首年总成本
    sg = res["stage_gate"]
    ok("stage-gate phase1 + phase2 equals year1 cost",
       round(sg["phase1_pilot_budget_wan"] + sg["phase2_scale_unlock_wan"], 2) == 16.5)
    # AI Full TCO 与单次成功交付成本、预算熔断线
    tco = compute_ai_tco(daily_tasks=400, workdays=250, calls_per_task=4, tokens_per_call_k=5,
                         price_per_1k_yuan=0.004, cache_hit_rate=0.25, hitl_rate=0.10,
                         hitl_minutes=6, hitl_hourly_yuan=100, gateway_annual_wan=2.0,
                         task_success_rate=0.90, steady_non_ai_opex_wan=3.0)
    res_ai = calculate_proposal(capex_wan=12, opex_wan=3.0 + tco["annual_ai_opex_wan"],
                                annual_benefit_wan=45, ai_tco=tco, stage_gate=True)
    md_ai = render_markdown(res_ai)
    ok("AI Full TCO computes token + HITL + cost per outcome & circuit breakers",
       tco["annual_hitl_labor_cost_wan"] == 10.0
       and tco["cost_per_successful_outcome_yuan"] > 0
       and tco["budget_guardrails_monthly_yuan"]["warn_70pct_yuan"]
       < tco["budget_guardrails_monthly_yuan"]["downgrade_90pct_yuan"]
       < tco["budget_guardrails_monthly_yuan"]["hard_cap_100pct_yuan"])
    ok("markdown contains NPV/IRR, Full TCO, Stage-Gate, disclaimer and basis",
       all(k in md_ai for k in ("仅供参考，不构成投资决策", "3年均摊年成本", "净现值（NPV", "单次成功交付成本", "分期拨款")))
    ok("zero benefit handles payback and negative IRR gracefully",
       calculate_proposal(10, 5, 0)["scenarios"][1]["payback_months"] is None
       and calculate_proposal(10, 5, 0)["financial_metrics"]["irr_3y_pct"] is None)
    ok("argparse format_help renders without percent-format error",
       "--hidden-cost-pct" in _build_parser().format_help() and "--daily-tasks" in _build_parser().format_help())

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
        with io.open(ns.input, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
    capex = ns.capex if ns.capex is not None else cfg.get("capex_wan")
    base_opex = ns.opex if ns.opex is not None else cfg.get("opex_wan", 0.0)
    if capex is None:
        _emit("✘ 必须提供 --capex（或 JSON 中的 capex_wan）")
        return 2

    sal = ns.monthly_salary if ns.monthly_salary is not None else cfg.get("monthly_salary_yuan")
    derived_hourly = round(float(sal) / 21.75 / 8.0, 2) if sal is not None else 86.0

    daily_tasks = ns.daily_tasks if ns.daily_tasks is not None else cfg.get("daily_tasks")
    ai_tco = None
    total_opex = float(base_opex or 0.0)
    if daily_tasks is not None:
        hitl_hr = (
            ns.hitl_hourly_yuan
            if ns.hitl_hourly_yuan is not None
            else cfg.get("hitl_hourly_yuan", derived_hourly)
        )
        ai_tco = compute_ai_tco(
            daily_tasks=daily_tasks,
            workdays=cfg.get("workdays", ns.workdays),
            calls_per_task=cfg.get("calls_per_task", ns.calls_per_task),
            tokens_per_call_k=cfg.get("tokens_per_call_k", ns.tokens_per_call),
            price_per_1k_yuan=cfg.get("price_per_1k_yuan", ns.price_per_1k_tokens),
            cache_hit_rate=cfg.get("cache_hit_rate", ns.cache_hit_rate),
            hitl_rate=cfg.get("hitl_rate", ns.hitl_rate),
            hitl_minutes=cfg.get("hitl_minutes", ns.hitl_minutes),
            hitl_hourly_yuan=hitl_hr,
            gateway_annual_wan=cfg.get("gateway_annual_wan", ns.gateway_annual_wan),
            task_success_rate=cfg.get("task_success_rate", ns.task_success_rate),
            steady_non_ai_opex_wan=total_opex,
        )
        total_opex = round(total_opex + ai_tco["annual_ai_opex_wan"], 2)

    extra = None
    ben = ns.annual_benefit if ns.annual_benefit is not None else cfg.get("annual_benefit_wan")
    if ben is None:
        hc = ns.headcount if ns.headcount is not None else cfg.get("headcount")
        hs = ns.hours_saved if ns.hours_saved is not None else cfg.get("hours_saved_per_day")
        if None in (hc, sal, hs):
            _emit("✘ 必须提供 --annual-benefit，或同时提供 --headcount --monthly-salary --hours-saved")
            return 2
        ben, hourly = compute_time_saving_wan(hc, sal, hs, ns.workdays, ns.value_multiplier)
        extra = {"method": "time_saving", "headcount": hc, "monthly_salary_yuan": sal,
                 "hourly_rate_yuan": hourly, "hours_saved_per_day": hs,
                 "workdays": ns.workdays, "value_multiplier": ns.value_multiplier}

    res = calculate_proposal(
        capex,
        total_opex,
        ben,
        hidden_cost_pct=cfg.get("hidden_cost_pct", ns.hidden_cost_pct),
        year1_benefit_ratio=cfg.get("year1_benefit_ratio", ns.year1_benefit_ratio),
        roi_basis=cfg.get("roi_basis", ns.roi_basis),
        discount_rate_pct=cfg.get("discount_rate_pct", ns.discount_rate),
        stage_gate=bool(ns.stage_gate or cfg.get("stage_gate")),
        pilot_ratio=cfg.get("pilot_ratio", ns.pilot_ratio),
        ai_tco=ai_tco,
        extra_meta=extra,
    )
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
