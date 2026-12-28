#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""proposal_cli.py — lj-proposal-skill 2026 跨平台提案编排、财务装配、门禁核验与经验演进 CLI（零依赖）。

解决的核心问题：
  1. 跨平台替代手工 jq / bash 状态拼接，原生支持 --from-handoff 无损承接 industry / efficiency 诊断包；
  2. 按目标决策角色（ceo / cfo / cto / biz / soe）定制一页纸与完整报告骨架，直连 roi_calc.py 填入
     NPV / IRR / AI Full TCO / 单次成功交付成本 / 90 天分期拨款敞口，杜绝表间数字打架；
  3. 自动挂载 ~/.lj-skills/stack-snapshot.json 鲜活度基线与共享运行时经验库 lessons_store.py；
  4. verify 统一串联占位符拦截、gate.py doc 结构与内容校验、gate.py atoms 公告回指校验与跨文档数字一致性检查。

用法:
  python scripts/proposal_cli.py init <project_dir> [--name 项目名] [--reader ceo|cfo|cto|biz|soe]
                                      [--soe 国企|央企|事业单位|民企|外企] [--tier L|M|S] [--from-handoff handoff.json]
  python scripts/proposal_cli.py checkpoint <input_identified|reader_oriented|soe_checked|one_page_confirmed|objections_prepared|report_generated>
                                      [--soe 国企|民企] [--tier L|M|S] [--project-dir DIR]
  python scripts/proposal_cli.py scaffold <project_dir> [--kind onepage|report|both] [--reader ceo|cfo|cto|biz|soe]
                                      [--capex 15] [--opex 4] [--annual-benefit 45] [--daily-tasks 400] [--stage-gate]
  python scripts/proposal_cli.py verify <project_dir_or_doc> [--strict] [--record-lessons] [--no-stack-check]
  python scripts/proposal_cli.py lessons <record|query|list|activate|prune|promote> ...
  python scripts/proposal_cli.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILL_DIR = os.path.dirname(_HERE)
_SUITE_ROOT = os.path.dirname(_SKILL_DIR)
_SUITE_SCRIPTS = os.path.join(_SUITE_ROOT, "lj-skills", "scripts")
_RADAR_SCRIPTS = os.path.join(_SUITE_ROOT, "lj-tech-radar", "scripts")

for _p in (_HERE, _SUITE_SCRIPTS, _RADAR_SCRIPTS):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import roi_calc as RC

try:
    import handoff as HO
except Exception:
    HO = None

try:
    import lessons_store as LS
except Exception:
    LS = None

try:
    import stack_sync as SS
except Exception:
    SS = None

SKILL_NAME = "lj-proposal-skill"
STACK_TTL_DAYS = 14
VALID_READERS = ("ceo", "cfo", "cto", "biz", "soe")
VALID_TIERS = ("L", "M", "S", "")
SOE_ACTIVE_SET = ("国企", "央企", "国有", "事业单位")
CHECKPOINT_TO_NEXT_PHASE = {
    "input_identified": "phase-2",
    "reader_oriented": "phase-2.5",
    "soe_checked": "phase-3",
    "one_page_confirmed": "phase-4",
    "objections_prepared": "phase-5",
    "report_generated": "phase-5",
}
SCAFFOLD_PLACEHOLDERS = ("【待填", "待填具体", "待补充", "XX", "{{", "}}", "X人×", "×X月")

READER_META = {
    "ceo": {
        "label": "CEO / 业务一把手",
        "focus": "回本周期、不做 AI 的机会成本、首期 90 天止损上限与竞争壁垒",
        "ask_hint": "申请首期 90 天试点预算与业务数据授权，达标后再解锁扩量预算",
    },
    "cfo": {
        "label": "CFO / 财务与投委会",
        "focus": "3 年 NPV / IRR、含 Token 与人工接管（HITL）的 Full TCO、单次成功交付成本与网关硬封顶",
        "ask_hint": "按 90 天里程碑分期拨款（首期锁定最大下行风险敞口），网关设 70%/90%/100% 预算硬熔断",
    },
    "cto": {
        "label": "CTO / 技术与安全委员会",
        "focus": "架构成熟度环位、多轮 Agent 网关限流与降级、数据不出域隔离及供应商无锁定退出",
        "ask_hint": "批准沙箱环境、只读数据视图接入与网关预算配额，约定模型/提示词可迁移条款",
    },
    "biz": {
        "label": "业务总监 / 一线部门负责人",
        "focus": "一线员工日均减负时长、人工复核接管上限、零额外填表负担与差错率下降",
        "ask_hint": "指派 2 名业务骨干参与黄金评测样本校准，试点期不考核未达标 AI 建议",
    },
    "soe": {
        "label": "央国企领导 / 双线评审专家组",
        "focus": "主业高价值刚需场景、政治账六维度、一利五率六项对表、信创/数据不出域与标准验收交付物",
        "ask_hint": "纳入数字化专项预算并启动三重一大前置合规审查，首期在域内环境完成试点验收",
    },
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


def _atomic_write(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def _state_dir():
    env = (os.environ.get("LJ_STATE_DIR") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".lj-skills")


def _default_state_path(explicit=""):
    if explicit:
        return os.path.abspath(explicit)
    return os.path.join(_state_dir(), "state-proposal.json")


def _default_stack_snapshot_path():
    explicit = (os.environ.get("LJ_STACK_SNAPSHOT") or "").strip()
    if explicit:
        return explicit
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json")


def _load_stack_freshness(ttl_days=STACK_TTL_DAYS):
    """委托 lj-tech-radar/scripts/stack_sync.py 作为唯一权威快照摘要解析层。"""
    if SS is not None:
        return SS.summarize_snapshot(ttl_days=ttl_days, max_highlights=5)
    return {
        "path": _default_stack_snapshot_path(),
        "exists": False,
        "stale": True,
        "age_days": None,
        "updated_at": "",
        "fresh_count": 0,
        "highlights": [],
    }


def _emit_active_lessons(scopes, top_k=5, max_chars=600):
    if LS is None:
        return []
    try:
        hits = LS.query(SKILL_NAME, scopes=scopes, top_k=top_k, max_chars=max_chars, bump_hits=True)
    except Exception:
        return []
    if hits:
        _emit(f"参考历史提案避坑经验（{len(hits)} 条，预算 <= {max_chars} 字）：")
        for h in hits:
            _emit("  " + LS.format_lesson_line(h))
    return hits


def _is_soe_mode(soe_mode, reader=""):
    return (soe_mode in SOE_ACTIVE_SET) or (reader == "soe")


def cmd_init(project_dir, name="", reader="ceo", soe_mode="", tier="", from_handoff="", state_path=""):
    proj = os.path.abspath(project_dir)
    os.makedirs(os.path.join(proj, ".lj"), exist_ok=True)
    prod_name = (name or os.path.basename(proj) or "AI立项项目").strip()

    handoff_doc = None
    if from_handoff:
        if not os.path.isfile(from_handoff):
            _emit(f"✘ 交接文件不存在：{from_handoff}")
            return 2
        handoff_doc = json.load(io.open(from_handoff, encoding="utf-8-sig"))
        if HO is not None:
            h_errs = HO.validate_handoff(handoff_doc)
            if h_errs:
                _emit("✘ handoff 校验失败：" + "；".join(h_errs))
                return 1
        _atomic_write(
            os.path.join(proj, ".lj", "handoff_context.json"),
            json.dumps(handoff_doc, ensure_ascii=False, indent=2) + "\n",
        )
        if not tier and handoff_doc.get("customer_tier") in ("L", "M", "S"):
            tier = handoff_doc["customer_tier"]
        if not soe_mode and handoff_doc.get("soe_mode"):
            soe_mode = str(handoff_doc["soe_mode"])

    if reader == "soe" and not soe_mode:
        soe_mode = "国企"
    if _is_soe_mode(soe_mode, reader) and not tier:
        tier = "L"

    checkpoints = []
    phase = "phase-1"
    if handoff_doc is not None:
        checkpoints.append("input_identified")
        phase = "phase-2"
    if reader:
        if "input_identified" in checkpoints:
            checkpoints.append("reader_oriented")
            phase = "phase-2.5"
    if soe_mode and "reader_oriented" in checkpoints:
        checkpoints.append("soe_checked")
        phase = "phase-3"

    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    sp = _default_state_path(state_path)
    state_obj = {
        "schema_version": "2.1",
        "session_id": os.environ.get("CLAUDE_SESSION_ID") or f"cli-{int(time.time())}",
        "skill": SKILL_NAME,
        "customer_tier": tier,
        "soe_mode": soe_mode,
        "project": prod_name,
        "project_dir": proj,
        "current_phase": phase,
        "started_at": now_iso,
        "phases": {},
        "checkpoints_passed": checkpoints,
        "checkpoints_failed": [],
        "tool_call_counts": {"search": 0, "Skill(lj-tech-radar)": 0},
    }
    _atomic_write(sp, json.dumps(state_obj, ensure_ascii=False, indent=2) + "\n")

    profile = {
        "schema": "lj-proposal-profile-1",
        "project_name": prod_name,
        "reader": reader,
        "soe_mode": soe_mode,
        "customer_tier": tier,
        "from_handoff": bool(handoff_doc),
        "created_at": time.strftime("%Y-%m-%d"),
    }
    _atomic_write(os.path.join(proj, ".lj", "profile.json"), json.dumps(profile, ensure_ascii=False, indent=2) + "\n")

    _emit(f"✔ 已初始化提案项目：{proj}（reader={reader}, soe_mode={soe_mode or '未定'}, tier={tier or '未定'}, phase={phase}）")
    _emit_active_lessons([reader, "soe" if _is_soe_mode(soe_mode, reader) else "commercial", "general"])
    return 0


def cmd_checkpoint(step, soe_mode=None, tier=None, project_dir=None, state_path=""):
    sp = _default_state_path(state_path)
    if not os.path.isfile(sp):
        _emit(f"✘ 状态文件不存在，请先运行 init：{sp}")
        return 2
    doc = json.load(io.open(sp, encoding="utf-8-sig"))
    passed = list(doc.get("checkpoints_passed") or [])
    if step not in passed:
        passed.append(step)
    doc["checkpoints_passed"] = passed
    doc["current_phase"] = CHECKPOINT_TO_NEXT_PHASE[step]
    if soe_mode is not None:
        doc["soe_mode"] = soe_mode
    if tier is not None:
        doc["customer_tier"] = tier
    if project_dir:
        doc["project_dir"] = os.path.abspath(project_dir)
    _atomic_write(sp, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    _emit(f"✔ 已记录检查点 `{step}` → current_phase={doc['current_phase']}")
    return 0


def _build_onepage_text(prod_name, reader, is_soe, roi_res, handoff_doc, snap):
    rmeta = READER_META.get(reader, READER_META["ceo"])
    today = time.strftime("%Y-%m-%d")
    summary_hint = (handoff_doc or {}).get("summary") or "【待填具体业务环节与当前量化损失/耗时】"

    if roi_res:
        inp = roi_res["inputs"]
        fm = roi_res["financial_metrics"]
        sc_map = {r["scenario"]: r for r in roi_res["scenarios"]}
        irr_txt = f"{fm['irr_3y_pct']}%" if fm["irr_3y_pct"] is not None else f"不适用（{fm['irr_status']}）"
        capex_line = f"一次性：建设与初始化 {inp['capex_wan']}万（含隐性成本 {inp['hidden_cost_wan']}万，首年总计 {inp['year1_total_cost_wan']}万）"
        if roi_res.get("ai_tco"):
            t = roi_res["ai_tco"]
            bg = t["budget_guardrails_monthly_yuan"]
            opex_line = (
                f"年运维：{inp['ongoing_annual_cost_wan']}万/年（含模型 Token {t['annual_token_cost_wan']}万 + "
                f"人工接管 HITL {t['annual_hitl_labor_cost_wan']}万 + 底座 {t['gateway_annual_wan']}万；"
                f"单次成功交付成本 ¥{t['cost_per_successful_outcome_yuan']}/单，月度网关硬封顶 ¥{bg['hard_cap_100pct_yuan']}）"
            )
        else:
            opex_line = f"年运维：{inp['ongoing_annual_cost_wan']}万/年"
        out_lines = [
            f"  保守：年节省/增收 {sc_map['保守']['annual_benefit_wan']}万，ROI {sc_map['保守']['roi_pct']}%，回收期 {sc_map['保守']['payback_months']}月",
            f"  中性：年节省/增收 {sc_map['中性']['annual_benefit_wan']}万，ROI {sc_map['中性']['roi_pct']}%，回收期 {sc_map['中性']['payback_months']}月（3年NPV {fm['npv_3y_wan']}万，IRR {irr_txt}）",
            f"  乐观：年节省/增收 {sc_map['乐观']['annual_benefit_wan']}万，ROI {sc_map['乐观']['roi_pct']}%，回收期 {sc_map['乐观']['payback_months']}月",
        ]
        if roi_res.get("stage_gate"):
            sg = roi_res["stage_gate"]
            ask_budget = f"1. 预算：首年总预算 {inp['year1_total_cost_wan']}万元（按 90 天分期拨款：首期试点仅批 {sg['phase1_pilot_budget_wan']}万元锁定最大止损敞口，验收达标后解锁二期 {sg['phase2_scale_unlock_wan']}万元）"
        else:
            ask_budget = f"1. 预算：首年总预算 {inp['year1_total_cost_wan']}万元（稳态年运维 {inp['ongoing_annual_cost_wan']}万元）"
    else:
        capex_line = "一次性：【待填硬件/软件/实施分项与合计万元】"
        opex_line = "年运维：【待填模型 Token、人工接管 HITL 与运维合计万元】"
        out_lines = [
            "  保守：年节省/增收 【待填】万，回收期 【待填】月",
            "  中性：年节省/增收 【待填】万，回收期 【待填】月",
            "  乐观：年节省/增收 【待填】万，回收期 【待填】月",
        ]
        ask_budget = "1. 预算：【待填首期试点预算与总预算万元】"

    soe_block = ""
    if is_soe:
        soe_block = (
            "\n【政治账】\n"
            "创新：【待填本项目对研发投入强度与知识资产沉淀的贡献】 · 绿色：【待填或写“本项目不直接涉及”】 · 安全：【待填数据不出域、人工确认门与安全生产贡献】\n"
            "共享：【待填跨部门/下属单位复用机制】 · 生态：【待填国产算力/信创与上下游协同】 · 政策响应：落实国务院《关于深入实施\"人工智能+\"行动的意见》（国发〔2025〕11号）重点领域融合要求\n\n"
            "【经济账】（对表一利五率，六项齐全）\n"
            "利润总额：【待填扣除年运维后的净成本节约或增收贡献】 · 资产负债率：【待填，不举债写“本项目不新增负债”】 · 净资产收益率：【待填资产效率改善】\n"
            "研发经费投入强度：【待填研发归集口径】 · 全员劳动生产率：【待填人效提升及分子口径】 · 营业收现率：【待填对销售回款的改善或写“内部降本项目不直接影响收现率”】\n"
        )

    radar_items = (handoff_doc or {}).get("radar_snapshot") or []
    radar_date = ""
    if radar_items:
        tech_parts = []
        for it in radar_items[:4]:
            if isinstance(it, dict):
                tech_parts.append(f"{it.get('name', '组件')} [{str(it.get('ring', 'Adopt')).capitalize()}]")
                d_cand = str(it.get("verified_at") or it.get("retrieved_at") or "")[:10]
                if len(d_cand) == 10 and not radar_date:
                    radar_date = d_cand
        tech_str = " · ".join(tech_parts) or "【待填核心技术组件】 [Adopt]"
    else:
        tech_str = "【待填核心技术组件】 [Adopt]"

    if radar_date:
        snap_note = f"验证于{radar_date}"
    elif snap["exists"] and not snap["stale"] and len(snap["updated_at"]) == 10:
        snap_note = f"验证于{snap['updated_at']}"
    else:
        snap_note = f"【待填实时核验日期，格式 验证于{today}】"

    ho_atoms = (handoff_doc or {}).get("atom_ids") or []
    ho_gaps = (handoff_doc or {}).get("open_gaps") or []
    bench_line = (
        "上游交接已引原子：" + "、".join(f"〔{aid}〕" for aid in ho_atoms) + "（核对原话与日期后保留，其余查不到明标【未核验·估算】）"
        if ho_atoms
        else "【待填同行对标（格式 同行名：场景·效果·可回访来源与2026年份；或带 〔jl-...〕 原子号；查不到明标【未核验·估算】）】"
    )
    risk_gap_hint = (
        "（上游交接缺口：" + "；".join(str(g) for g in ho_gaps) + "）"
        if ho_gaps else ""
    )
    snap_hl_note = ("；快照样本：" + "、".join(snap["highlights"][:3])) if snap.get("highlights") else ""

    return (
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"项目名称：{prod_name}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"> 汇报视角：{rmeta['label']}（决策锚点：{rmeta['focus']}）\n\n"
        "【场景痛点】\n"
        f"{summary_hint}\n\n"
        "【方案】\n"
        "【待填 1-2 句业务语言方案：说明为何传统 RPA/BI 无法解决、AI 如何闭环以及高危动作人工确认门】\n\n"
        "【投入】\n"
        f"{capex_line}\n"
        f"{opex_line}\n\n"
        "【产出】（三场景，由 roi_calc.py 统一分母测算）\n"
        + "\n".join(out_lines)
        + "\n"
        + soe_block
        + "\n【最大风险+退出条件】\n"
        f"风险：【待填头号落地风险与前置防控措施】{risk_gap_hint}\n"
        "退出：首期 90 天试点结束时核心准确率 < 85% 或人工接管率 > 35%，由项目负责人发起并在 2 周内关停止损\n\n"
        "【同行对标】\n"
        f"{bench_line}\n\n"
        "【申请事项】\n"
        f"{ask_budget}\n"
        "2. 人力：【待填业务与技术配合人力及周期】\n"
        f"3. 授权：{rmeta['ask_hint']}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"技术标注：{tech_str} · {snap_note}{snap_hl_note}\n"
        f"成本标注：【待填模型 API / 算力 / 人力单价来源】 · {snap_note}\n"
        "⚠️ 本报告仅供参考，不构成投资决策。建议首期试点验证达标后扩量。\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    )


def _build_report_text(prod_name, onepage_filename, reader, is_soe, roi_res, snap, handoff_doc=None):
    rmeta = READER_META.get(reader, READER_META["ceo"])
    today = time.strftime("%Y-%m-%d")
    roi_md = RC.render_markdown(roi_res) if roi_res else "【待运行 roi_calc.py 填入三场景 ROI、NPV/IRR、Full TCO 与 3 年现金流表】"
    snap_note = (
        f"验证于{snap['updated_at']}"
        if (snap["exists"] and not snap["stale"] and len(snap["updated_at"]) == 10)
        else f"【待填实时核验日期，格式 验证于{today}】"
    )
    ho = handoff_doc or {}
    ho_summary = ho.get("summary") or ""
    ho_atoms = ho.get("atom_ids") or []
    ho_gaps = ho.get("open_gaps") or []
    baseline_line = (
        f"- **上游诊断基线（来源 `lj-{ho.get('source_skill', 'upstream')}-skill`）**：{ho_summary}\n"
        if ho_summary
        else "- **业务痛点与基线**：【待填当前流程耗时、差错率或损失基线，无实测数据须标【未核验·估算】并附推算依据】\n"
    )
    atom_block = (
        "- **上游交接已引原子清单**：" + "、".join(f"〔{aid}〕" for aid in ho_atoms) + "（核对原文后保留，勿扩写为行业普遍值）\n"
        if ho_atoms
        else "- 【待填可回访同行案例或 `〔jl-...〕` 采购公示原子线索；单点采购包不得表述为行业平均水平】\n"
    )
    gap_block = (
        "\n### 上游交接待补数据缺口\n\n" + "\n".join(f"- {g}" for g in ho_gaps) + "\n"
        if ho_gaps else ""
    )
    snap_hl_line = (
        f"- **技术栈快照摘要**：" + "、".join(snap["highlights"]) + "\n"
        if snap.get("highlights") else ""
    )

    soe_chapters = ""
    if is_soe:
        soe_chapters = (
            "\n## B1. 政策依据\n\n"
            "- 国务院《关于深入实施\"人工智能+\"行动的意见》（国发〔2025〕11号，成文 2025-08-21，发布 2025-08-26）\n"
            "- 【待填本行业工信部/国资委/主管部门 2025-2026 专项政策文件与文号】\n\n"
            "## B2. 政治账六维度评估\n\n"
            "| 维度 | 本项目贡献 |\n"
            "|---|---|\n"
            "| 创新价值 | 【待填研发归集与专有知识资产沉淀】 |\n"
            "| 绿色价值 | 【待填节能减排贡献或写“本项目不直接涉及”】 |\n"
            "| 安全价值 | 【待填数据不出域、防幻觉越权与生产合规红利】 |\n"
            "| 共享价值 | 【待填集团内跨单位复用接口】 |\n"
            "| 生态价值 | 【待填国产软硬件适配与生态协同】 |\n"
            "| 政策响应 | 对齐国发〔2025〕11号重点领域智能体融合方向 |\n\n"
            "## B3. 经济账：一利五率对表\n\n"
            "| 考核指标 | 本项目贡献与口径说明 |\n"
            "|---|---|\n"
            "| 利润总额（一利） | 【待填净降本或增收金额】 |\n"
            "| 资产负债率 | 【待填，不举债写“本项目不新增负债”】 |\n"
            "| 净资产收益率 | 【待填净利与资产周转改善】 |\n"
            "| 研发经费投入强度 | 【待填研发投入占比】 |\n"
            "| 全员劳动生产率 | 【待填人均产出改善及分子口径（总值或增加值）】 |\n"
            "| 营业收现率 | 【待填销售商品提供劳务收现/营业收入改善，或明示不直接涉及】 |\n\n"
            "## B4. 自主可控与数据不出域说明\n\n"
            "- **算力与基础模型底座**：【待填国产芯片/信创环境适配情况及开源/国产模型选型】\n"
            "- **数据安全闭环**：业务敏感数据域内脱敏处理，零外部训练留存，审计日志留存不少于 180 天。\n"
            "- **标准验收交付物清单**：《数据治理与脱敏报告》《模型离线评测与对抗安全报告》《提示词与智能体资产包》《操作运维手册》《项目 ROI 后评估报告》。\n\n"
            "## B5. 退出机制\n\n"
            "- **量化触发阈值**：试点期准确率 < 85%、人工接管率 > 35% 或单次成功交付成本超预算 30% 且连续 2 周未收敛。\n"
            "- **资产与数据处置**：知识库结构化文档、评测集与提示词资产 100% 归属甲方，支持一键导出切换底层模型；算力/许可按分期合同止损。\n"
            "- **团队安置与审批流**：业务项目经理提出 → 技术与财务双线复核 → 分管领导批准，决策周期不超过 2 周。\n"
        )

    return (
        f"# {prod_name} · AI 项目立项提案报告\n\n"
        f"> 决策读者视角：{rmeta['label']} · 核心关注：{rmeta['focus']}\n\n"
        "## 1. 一页纸决策摘要\n\n"
        f"独立成文见同目录 `{onepage_filename}`（可由 `export_pdf.py` 直接导出高管版 A4 PDF）。\n\n"
        "## 2. 现状与痛点（含不做 AI 的代价）\n\n"
        f"{baseline_line}"
        "- **为什么传统 RPA / BI 解决不了**：【待填非结构化输入、跨系统语义推理或动态异常处理边界】\n"
        "- **延迟立项的机会成本**：【待填每推迟一季度的持续损耗或同业差距】\n"
        f"{gap_block}\n"
        "## 3. 行业对标与竞争态势\n\n"
        f"{atom_block}\n"
        "## 4. 方案建议与技术架构治理\n\n"
        f"- **核心技术栈与雷达环位**：【待填选型】 [Adopt]（{snap_note}）\n"
        f"{snap_hl_line}"
        "- **成本核验口径**：【待填 API / 算力 / 实施单价与来源】（" + snap_note + "）\n"
        "- **AI 网关预算熔断与安全护栏**：70% 预算告警、90% 自动路由至轻量模型、100% 硬封顶转人工；高危外部写操作强制停在人工确认门。\n\n"
        "## 5. ROI 与全生命周期 TCO 测算\n\n"
        f"{roi_md}\n\n"
        "## 6. 分阶段实施路线（Stage-Gate）\n\n"
        "- **首期试点（第 1–12 周 / 90 天）**：完成黄金评测集构建、核心链路最小闭环与影子运行对拍，达到预设准确率与单次成本红线后申请二期解锁。\n"
        "- **二期扩量（第 4–6 月）**：接入生产系统、上线网关自动降级与部门级费用分摊看板。\n\n"
        "## 7. 风险与应对（含退出条件）\n\n"
        "| 风险类别 | 具体表现 | 防控手段 | 退出触发阈值 |\n"
        "|---|---|---|---|\n"
        "| 费用失控风险 | 多轮 Agent 循环导致 Token 激增 | 网关循环上限 + 语义缓存 + 70%/90%/100% 熔断 | 单次成功交付成本超基线 30% |\n"
        "| 幻觉与合规风险 | 编造条款或敏感数据外泄 | 强制原文溯源、PII 前置脱敏、查不到转人工 | 严重越权/泄密事件 > 0 即刻熔断 |\n"
        "| 供应商锁定风险 | 模型涨价或停服 | 统一 OpenAI 兼容网关 + 提示词与评测集本地版本化 | 切换备选模型耗时不超过 3 个工作日 |\n"
        f"{gap_block}"
        + soe_chapters
        + "\n## 8. 申请事项\n\n"
        "- **预算与拨款方式**：【待填首期试点拨款与全年预算】\n"
        "- **人力与跨部门配合**：【待填业务骨干、IT 接口人与安全审批配合清单】\n"
        f"- **关键授权**：{rmeta['ask_hint']}\n\n"
        "## 9. 附录：反对问题预案（供提案人内部备战）\n\n"
        "> 说明：优先采用项目目录 `objection-log.md` 中的现场真实质询记录；未采集现场记录时，以下为 2026 评审高频通用推断，不代表客户原话。\n\n"
        "1. **质疑 Token 与运维费用不可控** → 【待结合第 5 章月度硬封顶金额与单次成功交付成本填入应答】\n"
        "2. **质疑大模型幻觉引发业务事故** → 【待结合高危人工确认门、原文页码溯源与离线对抗集填入应答】\n"
        "3. **质疑数据出域与隐私合规** → 【待结合前置 PII 脱敏、零数据留存协议或域内私有化方案填入应答】\n"
        "4. **质疑为何不用现有 RPA / BI** → 【待结合第 2 章非结构化输入与异常长尾比例填入应答】\n"
        "5. **质疑供应商锁定与后期涨价** → 【待结合网关多模型路由、提示词/评测集甲方自有产权与退出机制填入应答】\n\n"
        "> 本报告仅供参考，不构成投资决策。\n"
    )


def cmd_scaffold(
    project_dir,
    kind="both",
    reader="",
    name="",
    capex=None,
    opex=None,
    annual_benefit=None,
    daily_tasks=None,
    stage_gate=False,
    roi_input="",
    state_path="",
):
    proj = os.path.abspath(project_dir)
    os.makedirs(os.path.join(proj, ".lj"), exist_ok=True)
    prof_path = os.path.join(proj, ".lj", "profile.json")
    prof = json.load(io.open(prof_path, encoding="utf-8-sig")) if os.path.isfile(prof_path) else {}
    handoff_path = os.path.join(proj, ".lj", "handoff_context.json")
    handoff_doc = json.load(io.open(handoff_path, encoding="utf-8-sig")) if os.path.isfile(handoff_path) else None

    sp = _default_state_path(state_path)
    st_doc = json.load(io.open(sp, encoding="utf-8-sig")) if os.path.isfile(sp) else {}

    eff_reader = reader or prof.get("reader") or "ceo"
    prod_name = (name or prof.get("project_name") or st_doc.get("project") or os.path.basename(proj)).strip()
    soe_mode = st_doc.get("soe_mode") or prof.get("soe_mode") or ("国企" if eff_reader == "soe" else "")
    is_soe = _is_soe_mode(soe_mode, eff_reader)

    # 统一消费 roi_calc.py 全量参数契约（--roi-input > CLI 快捷参数 > handoff.cost_summary）
    roi_cfg = {}
    if roi_input:
        if not os.path.isfile(roi_input):
            _emit(f"✘ ROI 参数文件不存在：{roi_input}")
            return 2
        roi_cfg = json.load(io.open(roi_input, encoding="utf-8-sig"))

    cs = (handoff_doc or {}).get("cost_summary") or {}
    eff_capex = capex if capex is not None else roi_cfg.get("capex_wan", cs.get("capex_wan"))
    eff_opex = opex if opex is not None else roi_cfg.get("opex_wan", cs.get("opex_wan", 0.0))
    eff_ben = annual_benefit if annual_benefit is not None else roi_cfg.get("annual_benefit_wan", cs.get("annual_benefit_wan"))
    eff_daily = daily_tasks if daily_tasks is not None else roi_cfg.get("daily_tasks")
    roi_res = None
    if eff_capex is not None and eff_ben is not None:
        ai_tco = None
        tot_opex = float(eff_opex or 0.0)
        if eff_daily is not None:
            sal = roi_cfg.get("monthly_salary_yuan")
            derived_hourly = round(float(sal) / 21.75 / 8.0, 2) if sal is not None else 86.0
            ai_tco = RC.compute_ai_tco(
                daily_tasks=eff_daily,
                workdays=roi_cfg.get("workdays", 250.0),
                calls_per_task=roi_cfg.get("calls_per_task", 3.0),
                tokens_per_call_k=roi_cfg.get("tokens_per_call_k", 4.0),
                price_per_1k_yuan=roi_cfg.get("price_per_1k_yuan", 0.004),
                cache_hit_rate=roi_cfg.get("cache_hit_rate", 0.25),
                hitl_rate=roi_cfg.get("hitl_rate", 0.15),
                hitl_minutes=roi_cfg.get("hitl_minutes", 5.0),
                hitl_hourly_yuan=roi_cfg.get("hitl_hourly_yuan", derived_hourly),
                gateway_annual_wan=roi_cfg.get("gateway_annual_wan", 0.0),
                task_success_rate=roi_cfg.get("task_success_rate", 0.90),
                steady_non_ai_opex_wan=tot_opex,
            )
            tot_opex = round(tot_opex + ai_tco["annual_ai_opex_wan"], 2)
        roi_res = RC.calculate_proposal(
            eff_capex,
            tot_opex,
            eff_ben,
            hidden_cost_pct=roi_cfg.get("hidden_cost_pct", 10.0),
            year1_benefit_ratio=roi_cfg.get("year1_benefit_ratio", 0.5),
            roi_basis=roi_cfg.get("roi_basis", "avg3y"),
            discount_rate_pct=roi_cfg.get("discount_rate_pct", 8.0),
            stage_gate=bool(stage_gate or roi_cfg.get("stage_gate") or eff_reader in ("cfo", "ceo", "soe")),
            pilot_ratio=roi_cfg.get("pilot_ratio", 0.30),
            ai_tco=ai_tco,
        )
        _atomic_write(os.path.join(proj, ".lj", "roi_result.json"), json.dumps(roi_res, ensure_ascii=False, indent=2) + "\n")

    snap = _load_stack_freshness()
    onepage_fn = f"一页纸-{prod_name}.md"
    onepage_fp = os.path.join(proj, onepage_fn)
    report_fp = os.path.join(proj, "立项提案报告.md")
    written = []

    if kind in ("onepage", "both"):
        _atomic_write(onepage_fp, _build_onepage_text(prod_name, eff_reader, is_soe, roi_res, handoff_doc, snap))
        written.append(onepage_fn)
    if kind in ("report", "both"):
        _atomic_write(report_fp, _build_report_text(prod_name, onepage_fn, eff_reader, is_soe, roi_res, snap, handoff_doc=handoff_doc))
        written.append("立项提案报告.md")

    _emit(f"✔ 已生成提案骨架（reader={eff_reader}, soe={is_soe}，共 {len(written)} 份）：" + "、".join(written))
    _emit_active_lessons([eff_reader, "soe" if is_soe else "commercial", "general"])
    return 0


def _normalize_md_for_numbers(text):
    """剥离 Markdown 强调符与反引号，避免 **中性** 等排版修饰绕过数字防打架校验。"""
    s = str(text or "")
    s = s.replace("**", "").replace("__", "").replace("`", "")
    s = s.replace("　", " ")
    return s


def _extract_neutral_payback(text):
    norm = _normalize_md_for_numbers(text)
    m = re.search(r"中性[^\n]*?(?:回收期|回本时间)[^\d\n]*([0-9]+(?:\.[0-9]+)?)", norm)
    if m:
        return m.group(1)
    m_tbl = re.search(r"\|\s*中性\s*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*([0-9]+(?:\.[0-9]+)?)\s*\|", norm)
    return m_tbl.group(1) if m_tbl else None


def _extract_npv(text):
    norm = _normalize_md_for_numbers(text)
    m = re.search(r"NPV[^\n]{0,28}?(-?[0-9]+(?:\.[0-9]+)?)\s*万", norm, re.I)
    return m.group(1) if m else None


def _extract_irr(text):
    norm = _normalize_md_for_numbers(text)
    m = re.search(r"IRR[^\n]{0,16}?(-?[0-9]+(?:\.[0-9]+)?)\s*%", norm, re.I)
    return m.group(1) if m else None


def _extract_year1_cost(text):
    norm = _normalize_md_for_numbers(text)
    m = re.search(r"首年总(?:计|成本|预算)[^0-9\n]{0,8}([0-9]+(?:\.[0-9]+)?)\s*万", norm)
    return m.group(1) if m else None


def _num_diff_exceeds(a, b, tol=0.15):
    try:
        return abs(float(a) - float(b)) > tol
    except Exception:
        return str(a) != str(b)


def _run_gate_sub(args_list, state_path=""):
    gate_py = os.path.join(_HERE, "gate.py")
    cmd = [sys.executable, gate_py]
    if state_path:
        cmd.extend(["--state-dir", os.path.dirname(os.path.abspath(state_path))])
    cmd.extend(args_list)
    proc = subprocess.run(
        cmd,
        cwd=_SKILL_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return proc.returncode, (proc.stdout or "").strip()


def _record_lessons_from_verify(target_path, errs, warns):
    if LS is None:
        return
    base = os.path.abspath(target_path)
    proj_dir = base if os.path.isdir(base) else os.path.dirname(base)
    proj_name = os.path.basename(proj_dir) or proj_dir
    rules = [
        ("占位", "general", "提案残留未替换的占位符或骨架提示", "交付前必须替换全部【待填】与 XX/{{}}，无实测基数统一改标【未核验·估算】并写依据。"),
        ("验证日期", "general", "技术或成本标注缺少真实核验日期", "技术环位与成本价格行必须附“验证于YYYY-MM-DD”真实核验日期。"),
        ("政治账", "soe", "国企提案遗漏政治账/经济账或位置错乱", "国企一页纸必须在【产出】与【最大风险+退出条件】之间成对放置【政治账】与【经济账】。"),
        ("B1-B5", "soe", "国企完整报告缺少 B1-B5 专属章节", "国企完整报告必须齐备政策依据、政治账、一利五率、自主可控与退出机制章节。"),
        ("回本周期不一致", "cfo", "一页纸与完整报告的中性回本周期数字打架", "一页纸与完整报告财务数字必须同源取自同一次 roi_calc.py 测算输出。"),
        ("atoms", "general", "同行对标或采购公告引文未能逐字回指原子库", "引用公告事实须标真实〔jl-...〕号且数字原话精确匹配，无原子依据改标【未核验·估算】。"),
    ]
    combined = list(errs) + list(warns)
    for tok, scope, trig, gr in rules:
        hits = [m for m in combined if tok in m]
        if hits:
            LS.record(
                SKILL_NAME,
                scope=scope,
                trigger=trig,
                symptom=hits[0][:160],
                guardrail=gr,
                source_project=proj_name,
                evidence=f"proposal_verify({len(hits)} hit)",
            )


def verify_target(target, check_stack=True, record_lessons=False, state_path=""):
    ap = os.path.abspath(target)
    errors, warnings = [], []
    docs = []
    if os.path.isfile(ap):
        docs.append(ap)
        proj_dir = os.path.dirname(ap)
    elif os.path.isdir(ap):
        proj_dir = ap
        for fn in sorted(os.listdir(ap)):
            if fn.endswith(".md") and (fn.startswith("一页纸") or fn.startswith("立项提案报告")):
                docs.append(os.path.join(ap, fn))
        if not docs:
            errors.append(f"目录内未找到 一页纸*.md 或 立项提案报告*.md：{ap}")
    else:
        return [f"路径不存在：{ap}"], []

    onepage_pb = None
    report_pb = None
    roi_truth = None
    roi_truth_path = os.path.join(proj_dir, ".lj", "roi_result.json")
    if os.path.isfile(roi_truth_path):
        try:
            roi_truth = json.load(io.open(roi_truth_path, encoding="utf-8-sig"))
        except Exception:
            roi_truth = None

    for fp in docs:
        rel = os.path.basename(fp)
        txt = io.open(fp, encoding="utf-8-sig", errors="replace").read()
        bad_toks = [t for t in SCAFFOLD_PLACEHOLDERS if t in txt]
        if bad_toks:
            errors.append(f"{rel} 残留未深填占位词：{', '.join(bad_toks)}")

        rc_doc, out_doc = _run_gate_sub(["doc", fp], state_path=state_path)
        if rc_doc != 0:
            fail_lines = [ln.strip() for ln in out_doc.splitlines() if "❌" in ln or "FAIL" in ln]
            detail = " | ".join(fail_lines[:4]) if fail_lines else out_doc[-200:]
            errors.append(f"{rel} 未通过 gate.py doc 校验：{detail}")

        rc_at, out_at = _run_gate_sub(["atoms", fp], state_path=state_path)
        if rc_at != 0:
            errors.append(f"{rel} 未通过 gate.py atoms 公告回指校验：{out_at.splitlines()[-1] if out_at else 'rc=' + str(rc_at)}")

        pb_val = _extract_neutral_payback(txt)
        if rel.startswith("一页纸"):
            onepage_pb = pb_val
        elif rel.startswith("立项提案报告"):
            report_pb = pb_val

        # 结构化财务真值反向校验（消除表格加粗等格式变体绕过）
        if isinstance(roi_truth, dict):
            sc_neu = next((s for s in (roi_truth.get("scenarios") or []) if s.get("scenario") == "中性"), None)
            truth_pb = (sc_neu or {}).get("payback_months")
            truth_npv = (roi_truth.get("financial_metrics") or {}).get("npv_3y_wan")
            truth_irr = (roi_truth.get("financial_metrics") or {}).get("irr_3y_pct")
            truth_y1 = (roi_truth.get("inputs") or {}).get("year1_total_cost_wan")
            if pb_val is not None and truth_pb is not None and _num_diff_exceeds(pb_val, truth_pb):
                errors.append(f"财务真值不一致：{rel} 中性回收期 {pb_val} 月 ≠ roi_result.json ({truth_pb} 月)")
            npv_val = _extract_npv(txt)
            if npv_val is not None and truth_npv is not None and _num_diff_exceeds(npv_val, truth_npv):
                errors.append(f"财务真值不一致：{rel} NPV {npv_val} 万 ≠ roi_result.json ({truth_npv} 万)")
            irr_val = _extract_irr(txt)
            if irr_val is not None and truth_irr is not None and _num_diff_exceeds(irr_val, truth_irr):
                errors.append(f"财务真值不一致：{rel} IRR {irr_val}% ≠ roi_result.json ({truth_irr}%)")
            y1_val = _extract_year1_cost(txt)
            if y1_val is not None and truth_y1 is not None and _num_diff_exceeds(y1_val, truth_y1):
                errors.append(f"财务真值不一致：{rel} 首年总成本 {y1_val} 万 ≠ roi_result.json ({truth_y1} 万)")

    if onepage_pb and report_pb and _num_diff_exceeds(onepage_pb, report_pb):
        errors.append(f"跨文档回本周期不一致：一页纸中性回收期为 {onepage_pb} 月，完整报告为 {report_pb} 月")

    # 若存在对应 state-proposal.json，顺带校一次状态结构
    sp_check = _default_state_path(state_path)
    if os.path.isdir(ap) and os.path.isfile(sp_check):
        rc_st, out_st = _run_gate_sub(["state"], state_path=sp_check)
        if rc_st != 0:
            fail_st = [ln.strip() for ln in out_st.splitlines() if "❌" in ln or "FAIL" in ln]
            errors.append("state-proposal.json 未通过 gate.py state 校验：" + (" | ".join(fail_st[:3]) or out_st[-180:]))

    if check_stack:
        snap = _load_stack_freshness()
        if not snap["exists"]:
            warnings.append("技术栈快照缺失：建议运行 `python lj-tech-radar/scripts/stack_sync.py refresh`")
        elif snap["stale"]:
            warnings.append(f"技术栈快照已过期（{snap['updated_at']}，距今 {snap['age_days']} 天 > {STACK_TTL_DAYS} 天），"
                            "建议先运行 `python lj-tech-radar/scripts/stack_sync.py refresh`")

    if record_lessons and (errors or warnings):
        _record_lessons_from_verify(proj_dir, errors, warnings)

    return errors, warnings


def _selfcheck():
    checks = []

    def ok(label, cond):
        checks.append((label, bool(cond)))

    tmp = tempfile.mkdtemp(prefix="lj_prop_cli_")
    old_state_env = os.environ.get("LJ_STATE_DIR")
    old_lessons_env = os.environ.get("LJ_LESSONS_DIR")
    old_snap_env = os.environ.get("LJ_STACK_SNAPSHOT")
    sdir = os.path.join(tmp, "_state")
    ldir = os.path.join(tmp, "_lessons")
    fresh_snap = os.path.join(tmp, "_fresh_snap.json")
    stale_snap = os.path.join(tmp, "_stale_snap.json")
    today_iso = datetime.now(timezone.utc).date().isoformat()
    os.makedirs(sdir, exist_ok=True)
    _atomic_write(fresh_snap, json.dumps({
        "schema": "stack-snapshot-1",
        "updated_at": today_iso,
        "entries": {"dify": {"latest_version": "1.10.0", "retrieved_at": today_iso}},
    }, ensure_ascii=False))
    _atomic_write(stale_snap, json.dumps({
        "schema": "stack-snapshot-1",
        "updated_at": "2025-01-01",
        "entries": {"dify": {"latest_version": "0.15.0", "retrieved_at": "2025-01-01"}},
    }, ensure_ascii=False))
    os.environ["LJ_STATE_DIR"] = sdir
    os.environ["LJ_LESSONS_DIR"] = ldir
    os.environ["LJ_STACK_SNAPSHOT"] = fresh_snap

    try:
        # 1. handoff 导入 + CFO 初始化 + gate.py state 校验通过
        ho_path = os.path.join(tmp, "handoff.json")
        _atomic_write(ho_path, json.dumps({
            "schema_version": "handoff-1",
            "source_skill": "industry",
            "target_skill": "proposal",
            "created_at": "2026-12-27T10:00:00Z",
            "customer_tier": "M",
            "soe_mode": "民企",
            "summary": "应付账款三单核对日均 400 单，人工耗时高且差错漏检频发，年度返工与人力成本约 48 万元。",
            "atom_ids": [],
            "radar_snapshot": [{"name": "RAGFlow", "ring": "Adopt"}],
            "cost_summary": {"capex_wan": 12.0, "opex_wan": 3.0, "annual_benefit_wan": 48.0},
            "open_gaps": ["ERP 接口权限待审批"],
        }, ensure_ascii=False))
        cfo_dir = os.path.join(tmp, "cfo_proj")
        rc_i = cmd_init(cfo_dir, name="三单智核", reader="cfo", from_handoff=ho_path)
        rc_gs, _out_gs = _run_gate_sub(["state"], state_path=os.path.join(sdir, "state-proposal.json"))
        ok("init --from-handoff writes valid state passing gate.py state", rc_i == 0 and rc_gs == 0)

        # 2. scaffold 生成带 NPV/IRR/AI Full TCO/Stage-Gate 的骨架
        rc_sc = cmd_scaffold(cfo_dir, kind="both", reader="cfo", daily_tasks=400, stage_gate=True)
        op_fp = os.path.join(cfo_dir, "一页纸-三单智核.md")
        rp_fp = os.path.join(cfo_dir, "立项提案报告.md")
        op_raw = io.open(op_fp, encoding="utf-8").read()
        rp_raw = io.open(rp_fp, encoding="utf-8").read()
        ok("scaffold cfo emits onepage + report with NPV/IRR/TCO/Stage-Gate",
           rc_sc == 0 and "3年NPV" in op_raw and "单次成功交付成本" in op_raw and "分期拨款" in rp_raw)

        # 3. 未深填骨架必须被 verify 拦截
        e_unfilled, _ = verify_target(cfo_dir)
        ok("verify rejects unfilled scaffold placeholders", any("占位" in e for e in e_unfilled))

        # 4. 深填民企 CFO 提案后通过 verify（串联真实 gate.py doc + gate.py atoms）
        def fill_common(txt):
            txt = re.sub(r"【待填[^】]*】", "已完成业务实测口径填充（非公开基数按【未核验·估算】推算）", txt)
            txt = txt.replace(
                "同行对标】\n已完成业务实测口径填充（非公开基数按【未核验·估算】推算）",
                "同行对标】\n暂无同口径公开同行披露，按【未核验·估算】以内部 400 单/日实测样本推算",
            )
            return txt

        op_filled = fill_common(op_raw).replace(
            "【同行对标】\n已完成业务实测口径填充（非公开基数按【未核验·估算】推算）",
            "【同行对标】\n暂无同口径公开披露，按【未核验·估算】以本企业财务共享中心样本自下而上测算",
        )
        _atomic_write(op_fp, op_filled)
        _atomic_write(rp_fp, fill_common(rp_raw))
        e_cfo, w_cfo = verify_target(cfo_dir)
        ok("deep-filled CFO commercial proposal passes gate.py doc & atoms", not e_cfo and not w_cfo)

        # 5. 篡改报告中的回本周期触发跨文档数字打架拦截
        _atomic_write(rp_fp, io.open(rp_fp, encoding="utf-8").read().replace("| 中性 | 1.0× | 48.0 |", "| 中性 | 1.0× | 48.0 |\n| 伪行 |") )
        bad_rp = re.sub(r"(\|\s*中性\s*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*)([0-9.]+)(\s*\|)", r"\g<1>99.9\3", fill_common(rp_raw))
        _atomic_write(rp_fp, bad_rp)
        e_drift, _ = verify_target(cfo_dir)
        ok("verify catches cross-doc payback number mismatch", any("跨文档回本周期不一致" in e for e in e_drift))
        _atomic_write(rp_fp, fill_common(rp_raw))

        # 6. checkpoint 推进状态机
        rc_cp = cmd_checkpoint("one_page_confirmed")
        st_after = json.load(io.open(os.path.join(sdir, "state-proposal.json"), encoding="utf-8"))
        ok("checkpoint advances phase without jq", rc_cp == 0 and st_after["current_phase"] == "phase-4")

        # 7. 国企（SOE）提案初始化、双账位置、B1-B5 章节与门禁通过
        soe_dir = os.path.join(tmp, "soe_proj")
        cmd_init(soe_dir, name="检修规程助手", reader="soe", soe_mode="央企", tier="L")
        cmd_scaffold(soe_dir, kind="both", reader="soe", capex=30, opex=10, annual_benefit=75, stage_gate=True)
        soe_op = os.path.join(soe_dir, "一页纸-检修规程助手.md")
        soe_rp = os.path.join(soe_dir, "立项提案报告.md")
        _atomic_write(
            soe_op,
            fill_common(io.open(soe_op, encoding="utf-8").read()).replace(
                "【同行对标】\n已完成业务实测口径填充（非公开基数按【未核验·估算】推算）",
                "【同行对标】\n未检索到同集团同工序公开成交基准，按【未核验·估算】依据班组工单台账测算",
            ),
        )
        _atomic_write(soe_rp, fill_common(io.open(soe_rp, encoding="utf-8").read()))
        e_soe, w_soe = verify_target(soe_dir)
        ok("deep-filled SOE proposal passes dual-ledger & B1-B5 gate checks", not e_soe and not w_soe)

        # 8. 国企模式下删掉【政治账】/【经济账】必须被 gate.py doc 联动拦下
        broken_soe = re.sub(r"【政治账】[\s\S]*?【最大风险\+退出条件】", "【最大风险+退出条件】", io.open(soe_op, encoding="utf-8").read())
        _atomic_write(soe_op, broken_soe)
        e_soe_bad, _ = verify_target(soe_dir)
        ok("SOE mode rejects one-pager missing political/economic ledgers", bool(e_soe_bad))

        # 9. 过期 stack-snapshot 触发温和警告
        os.environ["LJ_STACK_SNAPSHOT"] = stale_snap
        _e_st, w_st = verify_target(cfo_dir)
        ok("stale stack snapshot triggers refresh warning", any("技术栈快照已过期" in w for w in w_st))
        os.environ["LJ_STACK_SNAPSHOT"] = fresh_snap

        # 10. 跨两个不同项目 verify --record-lessons 自动将经验升格为 active
        lp1 = os.path.join(tmp, "l_proj_1")
        lp2 = os.path.join(tmp, "l_proj_2")
        cmd_init(lp1, name="项目甲", reader="ceo", soe_mode="民企")
        cmd_scaffold(lp1, kind="onepage", capex=10, opex=2, annual_benefit=25)
        verify_target(lp1, record_lessons=True, check_stack=False)
        cands = LS.list_lessons(SKILL_NAME, status="candidate") if LS else []
        cmd_init(lp2, name="项目乙", reader="ceo", soe_mode="民企")
        cmd_scaffold(lp2, kind="onepage", capex=10, opex=2, annual_benefit=25)
        verify_target(lp2, record_lessons=True, check_stack=False)
        act_hits = LS.query(SKILL_NAME, scopes=["general"], top_k=5, max_chars=600) if LS else []
        ok("cross-project verify --record-lessons promotes lesson to active",
           LS is not None and len(cands) >= 1 and len(act_hits) >= 1)

        # 11. 无损交接：atom_ids、open_gaps 与雷达日期同时进入一页纸与完整报告
        ho2_path = os.path.join(tmp, "handoff_full.json")
        _atomic_write(ho2_path, json.dumps({
            "schema_version": "handoff-1",
            "source_skill": "industry",
            "target_skill": "proposal",
            "created_at": "2026-12-28T01:00:00Z",
            "customer_tier": "M",
            "soe_mode": "民企",
            "summary": "发票审核耗时长",
            "atom_ids": ["jl-h01"],
            "radar_snapshot": [{"name": "RAGFlow", "ring": "Adopt", "verified_at": "2026-12-27"}],
            "cost_summary": {"capex_wan": 12.0, "opex_wan": 3.0, "annual_benefit_wan": 48.0},
            "open_gaps": ["历史错付明细待财务导出"],
        }, ensure_ascii=False))
        ho2_dir = os.path.join(tmp, "ho2_proj")
        cmd_init(ho2_dir, name="无损交接测试", reader="cfo", from_handoff=ho2_path)
        cmd_scaffold(ho2_dir, kind="both", reader="cfo")
        ho2_op = io.open(os.path.join(ho2_dir, "一页纸-无损交接测试.md"), encoding="utf-8").read()
        ho2_rp = io.open(os.path.join(ho2_dir, "立项提案报告.md"), encoding="utf-8").read()
        ok("lossless handoff propagates atom_ids, open_gaps, and radar date to both docs",
           "jl-h01" in ho2_op and "jl-h01" in ho2_rp
           and "历史错付明细待财务导出" in ho2_op and "历史错付明细待财务导出" in ho2_rp
           and "验证于2026-12-27" in ho2_op)

        # 12. 加粗表格 **中性** 与 NPV 漂移均必须被结构化真值校验拦截
        bold_rp = os.path.join(cfo_dir, "立项提案报告.md")
        bold_txt = re.sub(
            r"\|\s*中性\s*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*[0-9.]+\s*\|",
            "| **中性** | 1.0× | 48.0 | 100.0% | 99.9 |",
            fill_common(io.open(os.path.join(cfo_dir, "立项提案报告.md"), encoding="utf-8").read()),
        )
        _atomic_write(bold_rp, bold_txt)
        e_bold, _ = verify_target(cfo_dir, check_stack=False)
        ok("verify catches bold '**中性**' table payback drift",
           any("99.9" in e for e in e_bold))

        npv_txt = re.sub(r"(3 年净现值（NPV[^\n]*?)(-?[0-9.]+)(\s*万元)", r"\g<1>999.9\g<3>", fill_common(rp_raw))
        _atomic_write(bold_rp, npv_txt)
        e_npv, _ = verify_target(cfo_dir, check_stack=False)
        ok("verify catches NPV drift against .lj/roi_result.json truth",
           any("NPV" in e and "999.9" in e for e in e_npv))

        # 13. --roi-input 透传自定义 hitl_rate 与 discount_rate_pct
        ri_path = os.path.join(tmp, "roi_params.json")
        _atomic_write(ri_path, json.dumps({
            "capex_wan": 10.0, "opex_wan": 2.0, "annual_benefit_wan": 40.0,
            "daily_tasks": 200, "hitl_rate": 0.40, "discount_rate_pct": 12.0,
        }, ensure_ascii=False))
        ri_dir = os.path.join(tmp, "roi_in_proj")
        cmd_init(ri_dir, name="参数透传", reader="cfo", soe_mode="民企")
        cmd_scaffold(ri_dir, kind="onepage", roi_input=ri_path)
        ri_res = json.load(io.open(os.path.join(ri_dir, ".lj", "roi_result.json"), encoding="utf-8"))
        ok("scaffold --roi-input forwards hitl_rate and discount_rate_pct",
           ri_res["ai_tco"]["hitl_rate"] == 0.40 and ri_res["financial_metrics"]["discount_rate_pct"] == 12.0)
    finally:
        for k, old in (("LJ_STATE_DIR", old_state_env), ("LJ_LESSONS_DIR", old_lessons_env), ("LJ_STACK_SNAPSHOT", old_snap_env)):
            if old is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[proposal-cli-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-proposal-skill 2026 跨平台立项提案编排与门禁 CLI")
    sub = ap.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init")
    p_init.add_argument("dir")
    p_init.add_argument("--name", default="")
    p_init.add_argument("--reader", choices=VALID_READERS, default="ceo")
    p_init.add_argument("--soe", dest="soe_mode", default="")
    p_init.add_argument("--tier", choices=("L", "M", "S", ""), default="")
    p_init.add_argument("--from-handoff", default="")
    p_init.add_argument("--state", default="")

    p_cp = sub.add_parser("checkpoint")
    p_cp.add_argument("step", choices=tuple(CHECKPOINT_TO_NEXT_PHASE.keys()))
    p_cp.add_argument("--soe", dest="soe_mode", default=None)
    p_cp.add_argument("--tier", default=None)
    p_cp.add_argument("--project-dir", default=None)
    p_cp.add_argument("--state", default="")

    p_sc = sub.add_parser("scaffold")
    p_sc.add_argument("dir")
    p_sc.add_argument("--kind", choices=("onepage", "report", "both"), default="both")
    p_sc.add_argument("--reader", choices=("",) + VALID_READERS, default="")
    p_sc.add_argument("--name", default="")
    p_sc.add_argument("--capex", type=float, default=None)
    p_sc.add_argument("--opex", type=float, default=None)
    p_sc.add_argument("--annual-benefit", type=float, default=None)
    p_sc.add_argument("--daily-tasks", type=float, default=None)
    p_sc.add_argument("--stage-gate", action="store_true")
    p_sc.add_argument("--roi-input", default="", help="复用 roi_calc.py 同构 JSON 参数文件")
    p_sc.add_argument("--state", default="")

    p_vr = sub.add_parser("verify")
    p_vr.add_argument("target", nargs="?", default=".")
    p_vr.add_argument("--strict", action="store_true")
    p_vr.add_argument("--record-lessons", action="store_true")
    p_vr.add_argument("--no-stack-check", action="store_true")
    p_vr.add_argument("--state", default="")

    p_lsn = sub.add_parser("lessons")
    lsn_sub = p_lsn.add_subparsers(dest="lessons_cmd")
    pl_rec = lsn_sub.add_parser("record")
    pl_rec.add_argument("--scope", default="general")
    pl_rec.add_argument("--trigger", required=True)
    pl_rec.add_argument("--symptom", required=True)
    pl_rec.add_argument("--guardrail", required=True)
    pl_rec.add_argument("--project", default="")
    pl_rec.add_argument("--evidence", default="")
    pl_rec.add_argument("--activate", action="store_true")
    pl_qry = lsn_sub.add_parser("query")
    pl_qry.add_argument("--scope", action="append", default=[])
    pl_qry.add_argument("--top-k", type=int, default=5)
    pl_qry.add_argument("--max-chars", type=int, default=600)
    pl_qry.add_argument("--no-bump", action="store_true")
    pl_lst = lsn_sub.add_parser("list")
    pl_lst.add_argument("--status", default=None)
    pl_act = lsn_sub.add_parser("activate")
    pl_act.add_argument("lesson_id")
    lsn_sub.add_parser("prune")
    pl_prm = lsn_sub.add_parser("promote")
    pl_prm.add_argument("lesson_id")
    pl_prm.add_argument("--suite-root", default=None)
    pl_prm.add_argument("--no-gate", action="store_true")

    ns = ap.parse_args(args_in)
    if ns.cmd == "init":
        return cmd_init(
            ns.dir, name=ns.name, reader=ns.reader, soe_mode=ns.soe_mode,
            tier=ns.tier, from_handoff=ns.from_handoff, state_path=ns.state,
        )
    if ns.cmd == "checkpoint":
        return cmd_checkpoint(
            ns.step, soe_mode=ns.soe_mode, tier=ns.tier,
            project_dir=ns.project_dir, state_path=ns.state,
        )
    if ns.cmd == "scaffold":
        return cmd_scaffold(
            ns.dir, kind=ns.kind, reader=ns.reader, name=ns.name,
            capex=ns.capex, opex=ns.opex, annual_benefit=ns.annual_benefit,
            daily_tasks=ns.daily_tasks, stage_gate=ns.stage_gate,
            roi_input=ns.roi_input, state_path=ns.state,
        )
    if ns.cmd == "verify":
        errs, warns = verify_target(
            ns.target, check_stack=not ns.no_stack_check,
            record_lessons=ns.record_lessons, state_path=ns.state,
        )
        for w in warns:
            _emit(f"⚠ {w}")
        if ns.record_lessons and (errs or warns):
            _emit("（已将本次校验发现归类写入运行时经验库 candidate；跨 2 个项目复现将自动升格为 active）")
        all_fail = errs + (warns if ns.strict else [])
        if all_fail:
            _emit(f"VERIFY FAIL {ns.target} (errors={len(errs)}, warnings={len(warns)}, strict={ns.strict}):")
            for e in errs:
                _emit(f"  ✘ {e}")
            if ns.strict:
                for w in warns:
                    _emit(f"  ✘ [strict] {w}")
            return 1
        _emit(f"VERIFY PASS {ns.target} (errors=0, warnings={len(warns)})")
        return 0
    if ns.cmd == "lessons":
        if LS is None:
            _emit("✘ 未找到共享经验库模块 lj-skills/scripts/lessons_store.py")
            return 2
        if ns.lessons_cmd == "record":
            proj_label = ns.project or os.path.basename(os.getcwd()) or "unknown"
            res = LS.record(
                SKILL_NAME, ns.scope, ns.trigger, ns.symptom, ns.guardrail,
                source_project=proj_label, evidence=ns.evidence, activate=ns.activate,
            )
            les = res["lesson"]
            extra = "（跨项目自动升格 active）" if res.get("promoted_to_active") and res["action"] == "merged" else ""
            _emit(f"✔ {res['action']} {les['id']} [{les['status']}]{extra}")
            return 0
        if ns.lessons_cmd == "query":
            hits = LS.query(
                SKILL_NAME, scopes=ns.scope, top_k=ns.top_k,
                max_chars=ns.max_chars, bump_hits=not ns.no_bump,
            )
            if not hits:
                _emit("（无匹配的活跃经验）")
            else:
                for h in hits:
                    _emit(LS.format_lesson_line(h))
            return 0
        if ns.lessons_cmd == "list":
            rows = LS.list_lessons(SKILL_NAME, status=ns.status)
            if not rows:
                _emit("（经验库为空）")
                return 0
            for r in rows:
                _emit(f"{r['id']} [{r['status']}] scope={r.get('scope')} hits={r.get('hit_count', 0)} "
                      f"projects={len(r.get('source_projects') or [])} · {r.get('guardrail')}")
            return 0
        if ns.lessons_cmd == "activate":
            row = LS.activate_lesson(SKILL_NAME, ns.lesson_id)
            _emit(f"✔ 已激活 {row['id']} → {row['status']}")
            return 0
        if ns.lessons_cmd == "prune":
            retired = LS.prune(SKILL_NAME)
            _emit(f"✔ 已退场 {len(retired)} 条超期经验" + (f"：{', '.join(retired)}" if retired else ""))
            return 0
        if ns.lessons_cmd == "promote":
            res = LS.promote(SKILL_NAME, ns.lesson_id, suite_root=ns.suite_root, run_gate=not ns.no_gate)
            if not res["ok"]:
                if res.get("rolled_back"):
                    _emit(f"✘ 晋升门禁失败，已自动回滚 {res['ref_path']}（rc={res['gate_rc']}）")
                    if res.get("gate_output"):
                        _emit(res["gate_output"])
                else:
                    _emit(f"✘ 晋升拒绝：{res.get('error') or '未知错误'}")
                return 1
            _emit(f"✔ 已晋升 {ns.lesson_id} → {res['ref_path']}")
            if res.get("hint"):
                _emit(f"  提示：{res['hint']}")
            return 0
        p_lsn.print_help()
        return 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
