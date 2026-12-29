#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""radar_cli.py — lj-tech-radar 确定性选型与交付工作台（v2.18.0）。

零外部依赖（仅 Python 标准库；按需复用同目录 stack_sync.py、套件 handoff.py 及本机无头 Edge/Chrome 导出 PDF）。
stdout 强制 UTF-8，Windows/macOS/Linux 同一条命令。

子命令:
  compare        候选技术加权决策矩阵（缺实测维诚实标「待补实测」，绝不编分）
  cost-matrix    国产 MaaS 实时单价横向对比 + 缓存敏感性（0/50/80%）+ 混合路由降本 + 私有化盈亏平衡
  poc-kit        生成 2026 POC 验收与一票否决清单（Markdown / A4 HTML / PDF）
  render-adr     生成带实时快照时间戳与重评触发条件的 MADR/Nygard ADR
  export-handoff 导出通过 handoff.py 校验的 handoff-1 跨线交接包
  --selfcheck    运行离线自检
"""

import argparse
import datetime as _dt
import html as _html
import io
import json
import math
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILL_DIR = os.path.dirname(_HERE)
_SUITE_DIR = os.path.dirname(_SKILL_DIR)
_SUITE_SCRIPTS = os.path.join(_SUITE_DIR, "lj-skills", "scripts")
for _p in (_HERE, _SUITE_SCRIPTS):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import stack_sync as SS

try:
    import handoff as HO
except Exception:
    HO = None

PROFILE_WEIGHTS = {
    "efficiency": {"quality_eco": 0.35, "cost_lockin": 0.30, "eng_liveness": 0.25, "compliance_deploy": 0.10},
    "industry": {"quality_eco": 0.30, "cost_lockin": 0.25, "eng_liveness": 0.25, "compliance_deploy": 0.20},
    "xinchuang": {"quality_eco": 0.20, "cost_lockin": 0.20, "eng_liveness": 0.20, "compliance_deploy": 0.40},
}

DIM_LABELS = {
    "quality_eco": "效果与生态",
    "cost_lockin": "成本与锁定",
    "eng_liveness": "工程活态",
    "compliance_deploy": "合规部署",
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
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def _esc(v):
    return _html.escape(str(v or ""), quote=True)


def _load_catalog_index():
    cat = SS.load_catalog()
    idx = {}
    for slot_id, slot_meta in (cat.get("slots") or {}).items():
        for it in slot_meta.get("items") or []:
            row = dict(it)
            row["slot"] = slot_id
            row["slot_label"] = slot_meta.get("label") or slot_id
            idx[it["id"]] = row
    return cat, idx


def _load_snapshot(snapshot_path=""):
    fp = snapshot_path or SS.default_snapshot_path()
    if not os.path.isfile(fp):
        return {"entries": {}, "updated_at": None}, fp
    return json.load(io.open(fp, encoding="utf-8")), fp


def _find_browser():
    for c in (
        shutil.which("msedge"), shutil.which("chrome"), shutil.which("google-chrome"),
        shutil.which("chromium"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ):
        if c and os.path.isfile(c):
            return c
    return None


def _render_pdf(html_path, pdf_path):
    browser = _find_browser()
    if not browser:
        return False, "未检测到 Edge/Chrome headless"
    url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
    cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
           "--print-to-pdf=%s" % os.path.abspath(pdf_path), url]
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    except Exception as exc:
        return False, str(exc)
    if p.returncode == 0 and os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0:
        return True, pdf_path
    return False, "浏览器未生成有效 PDF"


# ─────────────────────────── compare ───────────────────────────

def _score_liveness(entry):
    if not isinstance(entry, dict):
        return None, []
    flags = []
    gh = ((entry.get("signals") or {}).get("github")) or {}
    act = entry.get("activity")
    if gh.get("archived") is True:
        flags.append("项目已归档停维（Hold 风险）")
        return 1.0, flags
    days = gh.get("days_since_push")
    if act in ("active", "fresh"):
        if isinstance(days, (int, float)) and days <= 30:
            return 4.5, flags
        if isinstance(days, (int, float)) and days <= 90:
            return 3.8, flags
        return 3.5, flags
    if act == "stale_upstream":
        flags.append(f"上游长期未更新（days_since_push={days}）")
        return 2.0, flags
    if isinstance(days, (int, float)):
        if days <= 30:
            return 4.5, flags
        if days <= 90:
            return 3.5, flags
        if days > 180:
            flags.append(f"上游超过 180 天未推送（{int(days)} 天）")
            return 2.0, flags
        return 3.0, flags
    return None, flags


def _score_compliance_and_cost(item, entry, profile):
    eco = item.get("ecosystem") or "unknown"
    protos = set(p.lower() for p in (item.get("protocols") or []))
    self_host = item.get("self_hostable")
    if self_host is None:
        self_host = (eco == "open_source")
    flags = []

    if eco == "open_source" and self_host:
        comp = 4.5
        cost_lock = 4.2
    elif eco == "hybrid":
        comp = 3.8 if self_host else 3.2
        cost_lock = 3.5
    elif eco == "domestic_closed":
        comp = 3.6 if profile in ("industry", "xinchuang") else 3.4
        cost_lock = 3.0
        flags.append("闭源商用生态，存在供应商锁定与迁移成本")
    else:
        comp = None
        cost_lock = None

    if profile == "xinchuang" and comp is not None:
        if item.get("slot") == "private_xinchuang_appliance" or "xinchuang" in protos:
            comp = min(5.0, comp + 0.5)
        elif not self_host:
            comp = max(1.0, comp - 1.0)
            flags.append("信创/不出域场景下非自托管形态受限")

    if item.get("slot") in ("ai_eval_observability", "code_agent_frameworks") and protos and "otel" not in protos and "ci-eval" not in protos:
        flags.append("未标注 OpenTelemetry GenAI 兼容，存在 Trace 锁定风险")
    if item.get("slot") == "ai_mcp_gateway" and "mcp" not in protos:
        flags.append("未标注 MCP 协议能力")
    if isinstance(entry, dict) and entry.get("activity") == "unverified":
        flags.append("快照尚无自动活态读数（需人工核实官网/近期案例）")
    return comp, cost_lock, flags


def run_compare(item_ids, profile="industry", manual_scores=None, snapshot_path=""):
    _cat, idx = _load_catalog_index()
    snap, snap_fp = _load_snapshot(snapshot_path)
    entries = snap.get("entries") or {}
    weights = PROFILE_WEIGHTS[profile]
    manual = manual_scores or {}

    rows = []
    for raw_id in item_ids:
        iid = raw_id.strip()
        if not iid:
            continue
        item = idx.get(iid)
        if not item:
            rows.append({
                "id": iid, "name": iid, "slot": "unknown", "found_in_catalog": False,
                "dimensions": {k: None for k in weights}, "observable_score": None,
                "missing_dimensions": list(weights.keys()), "red_flags": ["未在 stack-catalog.json 登记，需人工补全"],
                "retrieved_at": None, "source_url": None,
            })
            continue
        ent = entries.get(iid) or {}
        live_sc, lf = _score_liveness(ent)
        comp_sc, cost_sc, cf = _score_compliance_and_cost(item, ent, profile)
        ms = manual.get(iid) if isinstance(manual.get(iid), dict) else {}
        qual_sc = float(ms["quality_eco"]) if isinstance(ms.get("quality_eco"), (int, float)) else None
        if qual_sc is not None:
            qual_sc = max(0.0, min(5.0, qual_sc))
        if isinstance(ms.get("cost_lockin"), (int, float)):
            cost_sc = max(0.0, min(5.0, float(ms["cost_lockin"])))

        dims = {
            "quality_eco": round(qual_sc, 2) if qual_sc is not None else None,
            "cost_lockin": round(cost_sc, 2) if cost_sc is not None else None,
            "eng_liveness": round(live_sc, 2) if live_sc is not None else None,
            "compliance_deploy": round(comp_sc, 2) if comp_sc is not None else None,
        }
        w_sum = 0.0
        val_sum = 0.0
        missing = []
        for k, w in weights.items():
            if dims[k] is None:
                missing.append(k)
            else:
                w_sum += w
                val_sum += dims[k] * w
        obs_score = round(val_sum / w_sum, 2) if w_sum > 0 else None
        gh = ((ent.get("signals") or {}).get("github")) or {}
        pr = ((ent.get("signals") or {}).get("pricing")) or {}
        rows.append({
            "id": iid,
            "name": item.get("name") or iid,
            "slot": item.get("slot"),
            "found_in_catalog": True,
            "ecosystem": item.get("ecosystem"),
            "protocols": item.get("protocols") or [],
            "self_hostable": item.get("self_hostable"),
            "activity": ent.get("activity"),
            "days_since_push": gh.get("days_since_push"),
            "stars": gh.get("stars"),
            "pricing_key": pr.get("pricing_key"),
            "llms_txt": bool(((ent.get("signals") or {}).get("llms_txt") or {}).get("available")),
            "retrieved_at": ent.get("retrieved_at"),
            "source_url": ent.get("source_url") or item.get("official_url"),
            "dimensions": dims,
            "observable_score": obs_score,
            "missing_dimensions": missing,
            "red_flags": lf + cf,
        })

    rows.sort(key=lambda r: (-(r["observable_score"] if r["observable_score"] is not None else -1.0), r["id"]))
    return {
        "profile": profile,
        "weights": weights,
        "snapshot_path": snap_fp,
        "snapshot_updated_at": snap.get("updated_at"),
        "rows": rows,
    }


def _format_compare_md(rep):
    lines = [
        f"# 技术选型决策矩阵（profile=`{rep['profile']}`）",
        "",
        f"- **快照时间**：`{rep.get('snapshot_updated_at') or '未知'}`",
        "- **权重**：" + " / ".join(f"{DIM_LABELS[k]} {int(w*100)}%" for k, w in rep["weights"].items()),
        "",
        "| 候选 | 活态 | 效果与生态 | 成本与锁定 | 工程活态 | 合规部署 | 可观测分 | 待补与风险 |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    def fmt(v):
        return "待补实测" if v is None else f"{v:.2f}"
    for r in rep["rows"]:
        d = r["dimensions"]
        notes = []
        if r["missing_dimensions"]:
            notes.append("待补：" + "/".join(DIM_LABELS[m] for m in r["missing_dimensions"]))
        notes.extend(r["red_flags"][:2])
        lines.append(
            f"| `{r['id']}` {r['name']} | {r.get('activity') or '—'} | {fmt(d['quality_eco'])} | {fmt(d['cost_lockin'])} "
            f"| {fmt(d['eng_liveness'])} | {fmt(d['compliance_deploy'])} | {fmt(r['observable_score'])} | {'；'.join(notes) or '—'} |"
        )
    return "\n".join(lines) + "\n"


# ─────────────────────────── cost-matrix ───────────────────────────

def _calc_monthly_for_pricing(pr, daily_calls, avg_in, avg_out, cache_hit_rate, fx_rate):
    in_p = float(pr["input_usd_per_m"])
    out_p = float(pr["output_usd_per_m"])
    cp = float(pr["cache_read_usd_per_m"]) if pr.get("cache_read_usd_per_m") is not None else in_p
    hr = min(1.0, max(0.0, float(cache_hit_rate)))
    m_calls = max(0, int(daily_calls)) * 30
    in_m = m_calls * float(avg_in) / 1_000_000.0
    out_m = m_calls * float(avg_out) / 1_000_000.0
    usd = in_m * ((1.0 - hr) * in_p + hr * cp) + out_m * out_p
    cny = usd * float(fx_rate)
    return round(usd, 4), round(cny, 2), (round(cny / m_calls, 6) if m_calls else 0.0)


def run_cost_matrix(
    model_ids=None, daily_calls=5000, avg_in_tokens=2500, avg_out_tokens=600,
    cache_hit_rate=0.5, fx_rate=7.2, fast_model="", reasoning_model="",
    fast_ratio=0.8, private_monthly_cny=0.0, snapshot_path="",
):
    cat, idx = _load_catalog_index()
    snap, snap_fp = _load_snapshot(snapshot_path)
    entries = snap.get("entries") or {}

    if not model_ids or model_ids == ["all"]:
        target_ids = [it["id"] for it in (cat["slots"].get("domestic_maas_models", {}).get("items") or [])]
    else:
        target_ids = [m.strip() for m in model_ids if m.strip()]

    rows = []
    by_id = {}
    for mid in target_ids:
        ent = entries.get(mid) or {}
        pr = ((ent.get("signals") or {}).get("pricing")) or {}
        if pr.get("input_usd_per_m") is None or pr.get("output_usd_per_m") is None:
            continue
        usd, cny, per_cny = _calc_monthly_for_pricing(pr, daily_calls, avg_in_tokens, avg_out_tokens, cache_hit_rate, fx_rate)
        _u0, c0, _p0 = _calc_monthly_for_pricing(pr, daily_calls, avg_in_tokens, avg_out_tokens, 0.0, fx_rate)
        _u50, c50, _p50 = _calc_monthly_for_pricing(pr, daily_calls, avg_in_tokens, avg_out_tokens, 0.5, fx_rate)
        _u80, c80, _p80 = _calc_monthly_for_pricing(pr, daily_calls, avg_in_tokens, avg_out_tokens, 0.8, fx_rate)
        breakeven = math.ceil(private_monthly_cny / (30.0 * per_cny)) if (private_monthly_cny > 0 and per_cny > 0) else None
        row = {
            "id": mid,
            "name": (idx.get(mid) or {}).get("name") or mid,
            "pricing_key": pr.get("pricing_key"),
            "provider_source": pr.get("provider_source"),
            "retrieved_at": pr.get("retrieved_at"),
            "source_url": pr.get("source_url"),
            "input_usd_per_m": pr.get("input_usd_per_m"),
            "output_usd_per_m": pr.get("output_usd_per_m"),
            "cache_read_usd_per_m": pr.get("cache_read_usd_per_m"),
            "has_tiered_or_time_overrides": bool(pr.get("has_tiered_or_time_overrides")),
            "monthly_usd": usd,
            "monthly_cny": cny,
            "annual_cny": round(cny * 12.0, 2),
            "per_call_cny": per_cny,
            "cache_sensitivity_cny": {"0%": c0, "50%": c50, "80%": c80},
            "breakeven_daily_calls": breakeven,
        }
        rows.append(row)
        by_id[mid] = row

    rows.sort(key=lambda r: (r["monthly_cny"], r["id"]))

    hybrid = None
    if fast_model and reasoning_model and fast_model in by_id and reasoning_model in by_id:
        fr = min(1.0, max(0.0, float(fast_ratio)))
        fast_r = by_id[fast_model]
        reas_r = by_id[reasoning_model]
        blend_cny = round(fr * fast_r["monthly_cny"] + (1.0 - fr) * reas_r["monthly_cny"], 2)
        blend_per = round(fr * fast_r["per_call_cny"] + (1.0 - fr) * reas_r["per_call_cny"], 6)
        save_pct = round((reas_r["monthly_cny"] - blend_cny) / reas_r["monthly_cny"] * 100.0, 1) if reas_r["monthly_cny"] > 0 else 0.0
        hybrid_be = math.ceil(private_monthly_cny / (30.0 * blend_per)) if (private_monthly_cny > 0 and blend_per > 0) else None
        hybrid = {
            "fast_model": fast_model,
            "reasoning_model": reasoning_model,
            "fast_ratio": fr,
            "monthly_cny": blend_cny,
            "annual_cny": round(blend_cny * 12.0, 2),
            "per_call_cny": blend_per,
            "savings_vs_all_reasoning_pct": save_pct,
            "breakeven_daily_calls": hybrid_be,
        }

    return {
        "snapshot_path": snap_fp,
        "snapshot_updated_at": snap.get("updated_at"),
        "params": {
            "daily_calls": int(daily_calls),
            "monthly_calls": int(daily_calls) * 30,
            "avg_in_tokens": int(avg_in_tokens),
            "avg_out_tokens": int(avg_out_tokens),
            "cache_hit_rate": float(cache_hit_rate),
            "fx_rate_usd_cny": float(fx_rate),
            "private_monthly_cny": float(private_monthly_cny),
        },
        "models": rows,
        "hybrid_routing": hybrid,
        "caveat": "基于 OpenRouter/LiteLLM 实时 USD 汇总快照按汇率折算，国内官方人民币阶梯价/资源包须另核厂商定价页。",
    }


def _format_cost_md(rep):
    p = rep["params"]
    lines = [
        "# 国产 MaaS 实时成本矩阵与缓存敏感性",
        "",
        f"- **测算参数**：日均 `{p['daily_calls']}` 次（月 `{p['monthly_calls']}` 次），输入 `{p['avg_in_tokens']}` / 输出 `{p['avg_out_tokens']}` Token，缓存命中 `{p['cache_hit_rate']*100:.0f}%`，汇率 `{p['fx_rate_usd_cny']}`",
        f"- **快照说明**：{rep['caveat']}",
        "",
        "| 模型槽位 | 映射键 | 月费（USD） | 月费（CNY） | 缓存 0% | 缓存 50% | 缓存 80% | 私有化拐点（次/天） |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for m in rep["models"]:
        cs = m["cache_sensitivity_cny"]
        be = str(m["breakeven_daily_calls"]) if m["breakeven_daily_calls"] is not None else "—"
        lines.append(
            f"| `{m['id']}` | `{m['pricing_key']}` | ${m['monthly_usd']} | ¥{m['monthly_cny']} "
            f"| ¥{cs['0%']} | ¥{cs['50%']} | ¥{cs['80%']} | {be} |"
        )
    hb = rep.get("hybrid_routing")
    if hb:
        be_h = str(hb["breakeven_daily_calls"]) if hb["breakeven_daily_calls"] is not None else "—"
        lines += [
            "", "## 混合路由测算", "",
            f"- 策略：`{int(hb['fast_ratio']*100)}%` `{hb['fast_model']}` + `{int((1-hb['fast_ratio'])*100)}%` `{hb['reasoning_model']}`",
            f"- 月费：`¥{hb['monthly_cny']}`（年 `¥{hb['annual_cny']}`），较全量高价模型**降本 `{hb['savings_vs_all_reasoning_pct']}%`**，私有化拐点：`{be_h}` 次/天",
        ]
    return "\n".join(lines) + "\n"


# ─────────────────────────── poc-kit ───────────────────────────

def build_poc_kit(title, item_ids, tier="enterprise", snapshot_path=""):
    cmp_rep = run_compare(item_ids, profile=("xinchuang" if tier == "xinchuang" else ("efficiency" if tier == "personal" else "industry")), snapshot_path=snapshot_path)
    veto_items = [
        "数据驻留与不出域验证：抓包或审计日志确认敏感提示词/业务数据未流向未授权公有云。",
        "权限前置隔离（RBAC/ABAC）：Agent 检索与工具调用在暴露前强制校验当前用户权限，无越权读取。",
        "注入防护与高风险确认门：外部网页/文档提示词注入拦截测试，写操作/资金动作必须人工确认。",
        "MCP 供应链白名单：禁止把既有内部 API 裸转为 MCP，禁止未审计第三方 Skill/Server 直接接入。",
    ]
    if tier == "xinchuang":
        veto_items.append("信创与国密兼容性验证：确认在目标国产芯片/OS 与内网离线环境下稳定运行并满足等保审计。")
    effect_items = [
        "幻觉率压测：在 >= 200 条真实业务坏案与边界集上，关键事实错误率 < 5%。",
        "RAG 召回底线：人工标定核心切片 Top-3 召回率 >= 85%，并覆盖多源冲突/拒答样本。",
    ]
    eng_items = [
        "首字延迟（TTFT）：在目标并发下 <= 1.5s，端到端 P95 符合业务交互阈值。",
        "连续 72 小时稳定性压测：无接口超时雪崩或内存泄漏，自动重试成功率 >= 95%。",
        "无锁定可观测：导出符合 OpenTelemetry GenAI（gen_ai.* / OTLP）的 Trace，完整串联检索、工具与模型调用。",
        "退出与迁移演练：确认 Prompt、知识切片、评测集与 Trace 可按开放格式导出。",
    ]
    warnings = []
    for r in cmp_rep["rows"]:
        for fl in r["red_flags"]:
            warnings.append(f"`{r['id']}`：{fl}")
    return {
        "title": title,
        "tier": tier,
        "generated_at": _dt.date.today().strftime("%Y-%m-%d"),
        "items": cmp_rep["rows"],
        "effect_gates": effect_items,
        "engineering_gates": eng_items,
        "veto_gates": veto_items,
        "warnings": warnings,
    }


def _format_poc_md(kit):
    lines = [
        f"# POC 验收与止损清单｜{kit['title']}",
        "",
        f"- **档位**：`{kit['tier']}` · **生成日期**：`{kit['generated_at']}`",
        "- **候选组件**：" + "、".join(f"`{r['id']}`" for r in kit["items"]),
        "", "## 一票否决安全与合规红线", "",
    ] + [f"- [ ] {x}" for x in kit["veto_gates"]] + [
        "", "## 业务效果门槛", "",
    ] + [f"- [ ] {x}" for x in kit["effect_gates"]] + [
        "", "## 工程、压测与无锁定可观测", "",
    ] + [f"- [ ] {x}" for x in kit["engineering_gates"]]
    if kit["warnings"]:
        lines += ["", "## 候选组件风险预警", ""] + [f"- {w}" for w in kit["warnings"]]
    return "\n".join(lines) + "\n"


def _render_poc_html(kit):
    def ul(items):
        return "".join(f"<li>☐ {_esc(x)}</li>" for x in items)
    comp_rows = "".join(
        f"<tr><td>{_esc(r['id'])}</td><td>{_esc(r.get('activity') or '—')}</td>"
        f"<td>{_esc(r.get('ecosystem') or '—')}</td><td>{_esc('；'.join(r['red_flags'][:2]) or '—')}</td></tr>"
        for r in kit["items"]
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(kit['title'])}</title>
<style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Arial, "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; color: #1c2430; background: #edf1f5; font-size: 9.9pt; line-height: 1.46; }}
.sheet {{ width: 210mm; min-height: 297mm; margin: 16px auto; padding: 13mm 14mm; background: #fff; box-shadow: 0 8px 24px rgba(20,35,55,.12); }}
h1 {{ margin: 0 0 4px; font-size: 17pt; color: #101824; }}
.hdr {{ border-bottom: 3px solid #244a7c; padding-bottom: 8px; margin-bottom: 12px; }}
.meta {{ color: #475569; font-size: 9.7pt; }}
h2 {{ margin: 13px 0 6px; font-size: 11.2pt; color: #244a7c; border-left: 4px solid #244a7c; padding-left: 8px; }}
ul {{ margin: 0; padding-left: 4px; list-style: none; }}
li {{ margin: 3.5px 0; break-inside: avoid; }}
table {{ width: 100%; border-collapse: collapse; font-size: 9.6pt; }}
th, td {{ border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; }}
th {{ background: #eef3f8; }}
@media print {{ body {{ background: #fff; }} .sheet {{ margin: 0; box-shadow: none; width: 100%; min-height: auto; padding: 11mm 13mm; }} }}
</style></head>
<body><main class="sheet">
<header class="hdr"><h1>POC 验收决策卡｜{_esc(kit['title'])}</h1><div class="meta">档位：{_esc(kit['tier'])} · 生成日期：{_esc(kit['generated_at'])}</div></header>
<h2>候选组件快照</h2><table><thead><tr><th>组件</th><th>活态</th><th>生态</th><th>风险提醒</th></tr></thead><tbody>{comp_rows}</tbody></table>
<h2>一票否决安全与合规红线</h2><ul>{ul(kit['veto_gates'])}</ul>
<h2>业务效果门槛</h2><ul>{ul(kit['effect_gates'])}</ul>
<h2>工程、压测与无锁定可观测</h2><ul>{ul(kit['engineering_gates'])}</ul>
</main></body></html>"""


# ─────────────────────────── render-adr ───────────────────────────

def render_adr_md(adr_id, title, chosen, alternatives, profile="industry", context="", revisit_triggers=None, snapshot_path=""):
    items = [chosen] + [a for a in alternatives if a and a != chosen]
    cmp_rep = run_compare(items, profile=profile, snapshot_path=snapshot_path)
    triggers = revisit_triggers or [
        "主力模型或同类方案公开单价下降超过 50% 时重新测算成本矩阵",
        "所选开源组件上游主干超过 90 天无提交、归档停维或发布 EOL 公告时启动替代评估",
        "POC 或线上回归命中安全/权限一票否决项，或连续 2 周 P95 延迟超标时触发止损回退",
    ]
    ctx = context.strip() or f"在 `{profile}` 档位下，需从 {', '.join(f'`{i}`' for i in items)} 中确定可长期维护的组件。"
    alt_lines = []
    for r in cmp_rep["rows"]:
        if r["id"] == chosen:
            continue
        reason = "；".join(r["red_flags"][:2]) if r["red_flags"] else "在当前档位权重或生态协同下非最优选择"
        alt_lines.append(f"- **`{r['id']}`（{r['name']}）**：未采纳。理由：{reason}。")

    lines = [
        f"# ADR-{adr_id}: {title}",
        "",
        f"- **状态**：Proposed",
        f"- **日期**：`{_dt.date.today().strftime('%Y-%m-%d')}`",
        f"- **评估档位**：`{profile}`（快照时间 `{cmp_rep.get('snapshot_updated_at') or '未知'}`）",
        "", "## 上下文", "", ctx,
        "", "## 决策", "", f"选用 **`{chosen}`** 作为当前方案核心组件。",
        "", "## 候选对比快照", "", _format_compare_md(cmp_rep).strip(),
        "", "## 放弃的备选方案", "",
    ] + (alt_lines or ["- （未提供备选方案）"]) + [
        "", "## 重评触发条件", "",
    ] + [f"- {t}" for t in triggers]
    return "\n".join(lines) + "\n"


# ─────────────────────────── export-handoff ───────────────────────────

def build_radar_handoff(target_skill, item_ids, summary, profile="industry", daily_calls=0, snapshot_path=""):
    cmp_rep = run_compare(item_ids, profile=profile, snapshot_path=snapshot_path)
    radar_snap = [
        {
            "id": r["id"],
            "slot": r["slot"],
            "activity": r.get("activity"),
            "retrieved_at": r.get("retrieved_at"),
            "pricing_key": r.get("pricing_key"),
            "observable_score": r.get("observable_score"),
        }
        for r in cmp_rep["rows"]
    ]
    open_gaps = []
    for r in cmp_rep["rows"]:
        if r["missing_dimensions"]:
            open_gaps.append(f"{r['id']} 缺少实测维：{'/'.join(DIM_LABELS[m] for m in r['missing_dimensions'])}")
        for fl in r["red_flags"]:
            open_gaps.append(f"{r['id']}：{fl}")

    cost_summary = {}
    if daily_calls > 0:
        cm = run_cost_matrix(model_ids=item_ids, daily_calls=daily_calls, snapshot_path=snapshot_path)
        if cm["models"]:
            top = cm["models"][0]
            cost_summary = {
                "cheapest_model": top["id"],
                "daily_calls": daily_calls,
                "monthly_cny": top["monthly_cny"],
                "annual_cny": top["annual_cny"],
            }
    doc = {
        "schema_version": "handoff-1",
        "source_skill": "radar",
        "target_skill": target_skill,
        "created_at": _dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "customer_tier": profile,
        "summary": summary,
        "atom_ids": [],
        "radar_snapshot": radar_snap,
        "cost_summary": cost_summary,
        "open_gaps": open_gaps,
    }
    if HO is not None:
        errs = HO.validate_handoff(doc)
        if errs:
            return None, errs
    return doc, []


# ─────────────────────────── CLI 子命令 ───────────────────────────

def _cmd_compare(ns):
    items = [x.strip() for x in ns.items.split(",") if x.strip()]
    manual = json.load(io.open(ns.scores, encoding="utf-8")) if ns.scores else None
    rep = run_compare(items, profile=ns.profile, manual_scores=manual, snapshot_path=ns.snapshot)
    out = json.dumps(rep, ensure_ascii=False, indent=2) if ns.format == "json" else _format_compare_md(rep)
    if ns.out:
        _atomic_write(ns.out, out)
    _emit(out.rstrip("\n"))
    return 0


def _cmd_cost_matrix(ns):
    models = [x.strip() for x in ns.models.split(",") if x.strip()]
    rep = run_cost_matrix(
        model_ids=models, daily_calls=ns.daily_calls,
        avg_in_tokens=ns.avg_in_tokens, avg_out_tokens=ns.avg_out_tokens,
        cache_hit_rate=ns.cache_hit_rate, fx_rate=ns.fx_rate,
        fast_model=ns.fast_model, reasoning_model=ns.reasoning_model,
        fast_ratio=ns.fast_ratio, private_monthly_cny=ns.private_monthly_cny,
        snapshot_path=ns.snapshot,
    )
    out = json.dumps(rep, ensure_ascii=False, indent=2) if ns.format == "json" else _format_cost_md(rep)
    if ns.out:
        _atomic_write(ns.out, out)
    _emit(out.rstrip("\n"))
    return 0


def _cmd_poc_kit(ns):
    items = [x.strip() for x in ns.items.split(",") if x.strip()]
    kit = build_poc_kit(ns.title, items, tier=ns.tier, snapshot_path=ns.snapshot)
    md = _format_poc_md(kit)
    if ns.out:
        _atomic_write(ns.out, md)
        _emit(f"✔ 已输出 POC 清单：{ns.out}")
    if ns.out_html:
        _atomic_write(ns.out_html, _render_poc_html(kit))
        _emit(f"✔ 已渲染决策卡 HTML：{ns.out_html}")
        if ns.export_pdf:
            ok, info = _render_pdf(ns.out_html, ns.export_pdf)
            if not ok:
                _emit(f"✘ PDF 导出失败：{info}")
                return 1
            _emit(f"✔ 已导出 PDF：{ns.export_pdf}")
    if not ns.out and not ns.out_html:
        _emit(md.rstrip("\n"))
    return 0


def _cmd_render_adr(ns):
    alts = [x.strip() for x in ns.alternatives.split(",") if x.strip()]
    trigs = [x.strip() for x in ns.revisit_triggers.split(";") if x.strip()] if ns.revisit_triggers else None
    md = render_adr_md(
        ns.id, ns.title, ns.chosen, alts, profile=ns.profile,
        context=ns.context, revisit_triggers=trigs, snapshot_path=ns.snapshot,
    )
    if ns.out:
        _atomic_write(ns.out, md)
        _emit(f"✔ 已生成 ADR：{ns.out}")
    else:
        _emit(md.rstrip("\n"))
    return 0


def _cmd_export_handoff(ns):
    items = [x.strip() for x in ns.items.split(",") if x.strip()]
    doc, errs = build_radar_handoff(ns.to, items, ns.summary, profile=ns.profile, daily_calls=ns.daily_calls, snapshot_path=ns.snapshot)
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    out = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if ns.out:
        _atomic_write(ns.out, out)
        _emit(f"✔ 已导出 handoff-1：{ns.out}")
    else:
        _emit(out.rstrip("\n"))
    return 0


# ─────────────────────────── 自检 ───────────────────────────

def _selfcheck():
    import tempfile

    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    cat, idx = _load_catalog_index()
    ok("catalog expanded to >= 10 slots", len(cat["slots"]) >= 10)
    ok("catalog includes new Agent/Gateway/Eval/RAG items",
       {"langgraph", "claude-agent-sdk", "pydantic-ai", "litellm-proxy", "higress-ai-gateway", "langfuse", "promptfoo", "otel-genai", "lightrag", "pgvector"}.issubset(set(idx)))

    tmp = tempfile.mkdtemp(prefix="lj_rcli_")
    try:
        fake_snap = os.path.join(tmp, "snap.json")
        snap_doc = {
            "schema": "stack-snapshot-1",
            "updated_at": "2026-12-29T00:00:00Z",
            "entries": {
                "langgraph": {"activity": "fresh", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"github": {"days_since_push": 5, "archived": False, "stars": 12000}}},
                "dify": {"activity": "stale_upstream", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"github": {"days_since_push": 200, "archived": True}}},
                "deepseek-api": {"activity": "unverified", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "deepseek/v4", "provider_source": "openrouter", "input_usd_per_m": 0.1, "output_usd_per_m": 0.4, "cache_read_usd_per_m": 0.02, "retrieved_at": "2026-12-29T00:00:00Z"}}},
                "aliyun-bailian-qwen": {"activity": "fresh", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "qwen/max", "provider_source": "openrouter", "input_usd_per_m": 1.0, "output_usd_per_m": 3.0, "cache_read_usd_per_m": 0.1, "retrieved_at": "2026-12-29T00:00:00Z"}}},
                "volcengine-doubao": {"activity": "unverified", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "doubao/seed", "provider_source": "openrouter", "input_usd_per_m": 0.2, "output_usd_per_m": 0.8, "cache_read_usd_per_m": 0.05, "retrieved_at": "2026-12-29T00:00:00Z"}}},
                "zhipu-glm": {"activity": "unverified", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "glm/5", "provider_source": "openrouter", "input_usd_per_m": 0.5, "output_usd_per_m": 1.5, "cache_read_usd_per_m": 0.1, "retrieved_at": "2026-12-29T00:00:00Z"}}},
                "moonshot-kimi": {"activity": "unverified", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "kimi/k3", "provider_source": "openrouter", "input_usd_per_m": 0.3, "output_usd_per_m": 1.0, "cache_read_usd_per_m": 0.05, "retrieved_at": "2026-12-29T00:00:00Z"}}},
                "minimax-api": {"activity": "unverified", "retrieved_at": "2026-12-29T00:00:00Z", "signals": {"pricing": {"pricing_key": "minimax/m4", "provider_source": "openrouter", "input_usd_per_m": 0.25, "output_usd_per_m": 0.9, "cache_read_usd_per_m": 0.05, "retrieved_at": "2026-12-29T00:00:00Z"}}},
            },
        }
        _atomic_write(fake_snap, json.dumps(snap_doc))

        cmp_rep = run_compare(["langgraph", "dify", "unknown-tool"], profile="industry", snapshot_path=fake_snap)
        by_id = {r["id"]: r for r in cmp_rep["rows"]}
        ok("compare leaves unmeasured quality_eco as None", by_id["langgraph"]["dimensions"]["quality_eco"] is None and "quality_eco" in by_id["langgraph"]["missing_dimensions"])
        ok("compare flags archived repo red flag and scores 1.0", by_id["dify"]["dimensions"]["eng_liveness"] == 1.0 and any("归档" in f for f in by_id["dify"]["red_flags"]))
        ok("compare marks unknown item honestly without inventing score", by_id["unknown-tool"]["found_in_catalog"] is False and by_id["unknown-tool"]["observable_score"] is None)

        cmp_man = run_compare(["langgraph"], profile="industry", manual_scores={"langgraph": {"quality_eco": 4.6}}, snapshot_path=fake_snap)
        ok("compare accepts explicit POC manual scores", cmp_man["rows"][0]["dimensions"]["quality_eco"] == 4.6 and not cmp_man["rows"][0]["missing_dimensions"])

        cmp_xc = run_compare(["higress-ai-gateway", "claude-agent-sdk"], profile="xinchuang", snapshot_path=fake_snap)
        xc_map = {r["id"]: r for r in cmp_xc["rows"]}
        ok("xinchuang profile favors domestic open-source over non-self-hostable SDK",
           xc_map["higress-ai-gateway"]["dimensions"]["compliance_deploy"] > xc_map["claude-agent-sdk"]["dimensions"]["compliance_deploy"])

        # cost-matrix: 6 模型、缓存敏感性单调、混合路由降本、私有化盈亏平衡
        cm = run_cost_matrix(
            daily_calls=5000, avg_in_tokens=2000, avg_out_tokens=500, cache_hit_rate=0.5,
            fast_model="deepseek-api", reasoning_model="aliyun-bailian-qwen", fast_ratio=0.8,
            private_monthly_cny=30000, snapshot_path=fake_snap,
        )
        ok("cost-matrix covers all 6 domestic MaaS models sorted asc",
           len(cm["models"]) == 6 and cm["models"][0]["monthly_cny"] <= cm["models"][-1]["monthly_cny"])
        cs0 = cm["models"][0]["cache_sensitivity_cny"]
        ok("cost-matrix cache sensitivity monotonic decreasing", cs0["0%"] >= cs0["50%"] >= cs0["80%"])
        hb = cm["hybrid_routing"]
        ok("cost-matrix hybrid routing reduces cost vs 100% reasoning",
           hb is not None and hb["savings_vs_all_reasoning_pct"] > 50.0 and hb["breakeven_daily_calls"] > 0)
        ok("cost-matrix computes private breakeven daily calls",
           all(m["breakeven_daily_calls"] is not None and m["breakeven_daily_calls"] > 0 for m in cm["models"]))

        # poc-kit + HTML
        kit = build_poc_kit("客服 POC", ["langgraph", "litellm-proxy", "langfuse"], tier="xinchuang", snapshot_path=fake_snap)
        phtml = _render_poc_html(kit)
        ok("poc-kit includes xinchuang & MCP veto gates",
           any("信创" in g for g in kit["veto_gates"]) and any("MCP" in g for g in kit["veto_gates"]))
        ok("poc-kit renders clean A4 HTML", "POC 验收决策卡" in phtml and "langgraph" in phtml)

        # render-adr
        adr_md = render_adr_md("0008", "编排底座选型", "langgraph", ["dify"], profile="industry", snapshot_path=fake_snap)
        ok("render-adr emits decision, alternatives, and revisit triggers",
           "# ADR-0008:" in adr_md and "重评触发条件" in adr_md and "归档" in adr_md)

        # export-handoff
        hdoc, herrs = build_radar_handoff("proposal", ["langgraph", "deepseek-api"], "采用 LangGraph + DeepSeek", daily_calls=1000, snapshot_path=fake_snap)
        ok("export-handoff produces valid handoff-1 with radar_snapshot",
           hdoc is not None and not herrs and hdoc["source_skill"] == "radar" and len(hdoc["radar_snapshot"]) == 2 and hdoc["cost_summary"].get("cheapest_model") == "deepseek-api")
        ok("handoff.py validates radar handoff", HO is not None and HO.validate_handoff(hdoc) == [])

        # 非 OTel 风险提示校验（promptfoo 无 otel，仅 ci-eval）
        ok("cost_matrix markdown formats cleanly", "混合路由测算" in _format_cost_md(cm))
        ok("compare markdown marks 待补实测", "待补实测" in _format_compare_md(cmp_rep))
        ok("poc-kit markdown emits checklist", "- [ ]" in _format_poc_md(kit))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[radar-cli-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-tech-radar 确定性选型与交付工作台 v2.18.0")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_c = sub.add_parser("compare", help="候选技术加权决策矩阵（缺数不造分）")
    p_c.add_argument("--items", required=True, help="逗号分隔的技术 ID")
    p_c.add_argument("--profile", default="industry", choices=tuple(PROFILE_WEIGHTS.keys()))
    p_c.add_argument("--scores", default="", help="可选实测分 JSON")
    p_c.add_argument("--snapshot", default="")
    p_c.add_argument("--format", default="md", choices=("md", "json"))
    p_c.add_argument("--out", default="")
    p_c.set_defaults(func=_cmd_compare)

    p_m = sub.add_parser("cost-matrix", help="国产 MaaS 实时单价与混合路由/私有化拐点")
    p_m.add_argument("--models", default="all")
    p_m.add_argument("--daily-calls", type=int, default=5000)
    p_m.add_argument("--avg-in-tokens", type=int, default=2500)
    p_m.add_argument("--avg-out-tokens", type=int, default=600)
    p_m.add_argument("--cache-hit-rate", type=float, default=0.5)
    p_m.add_argument("--fx-rate", type=float, default=7.2)
    p_m.add_argument("--fast-model", default="")
    p_m.add_argument("--reasoning-model", default="")
    p_m.add_argument("--fast-ratio", type=float, default=0.8)
    p_m.add_argument("--private-monthly-cny", type=float, default=0.0)
    p_m.add_argument("--snapshot", default="")
    p_m.add_argument("--format", default="md", choices=("md", "json"))
    p_m.add_argument("--out", default="")
    p_m.set_defaults(func=_cmd_cost_matrix)

    p_p = sub.add_parser("poc-kit", help="生成 2026 POC 验收与止损清单")
    p_p.add_argument("--title", required=True)
    p_p.add_argument("--items", required=True)
    p_p.add_argument("--tier", default="enterprise", choices=("personal", "enterprise", "xinchuang"))
    p_p.add_argument("--snapshot", default="")
    p_p.add_argument("--out", default="")
    p_p.add_argument("--out-html", default="")
    p_p.add_argument("--export-pdf", default="")
    p_p.set_defaults(func=_cmd_poc_kit)

    p_a = sub.add_parser("render-adr", help="生成 MADR/Nygard ADR 文档")
    p_a.add_argument("--id", required=True)
    p_a.add_argument("--title", required=True)
    p_a.add_argument("--chosen", required=True)
    p_a.add_argument("--alternatives", default="")
    p_a.add_argument("--profile", default="industry", choices=tuple(PROFILE_WEIGHTS.keys()))
    p_a.add_argument("--context", default="")
    p_a.add_argument("--revisit-triggers", default="", help="分号分隔的重评触发条件")
    p_a.add_argument("--snapshot", default="")
    p_a.add_argument("--out", default="")
    p_a.set_defaults(func=_cmd_render_adr)

    p_h = sub.add_parser("export-handoff", help="导出 handoff-1 跨线交接包")
    p_h.add_argument("--to", required=True, choices=("proposal", "product", "industry", "efficiency", "career"))
    p_h.add_argument("--items", required=True)
    p_h.add_argument("--summary", required=True)
    p_h.add_argument("--profile", default="industry", choices=tuple(PROFILE_WEIGHTS.keys()))
    p_h.add_argument("--daily-calls", type=int, default=0)
    p_h.add_argument("--snapshot", default="")
    p_h.add_argument("--out", default="")
    p_h.set_defaults(func=_cmd_export_handoff)

    ns = ap.parse_args(args_in)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())
