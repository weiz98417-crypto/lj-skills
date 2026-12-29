#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""atoms_query.py — 知识原子两段式检索层（零依赖、读 lines.json 驱动、只读不改源 JSONL）。

解决什么问题：
  · 四条线 atoms-*.jsonl 合计 1,118 条 / 2.50 MB（~112 万 token），单文件 488–753 KB，
    直接 Read 会截断丢掉 >94% 条目，裸 grep 会灌入大量离线审计字段（expire_if / material_entry 等）。
  · 本脚本保留 atoms-*.jsonl 作为唯一事实源，提供极简运行时视图：
      1) catalog —— 极简目录（全库压到 ~139 KB）
      2) search  —— 多维过滤 + 关键词打分排序 + 过期自动标记，默认 compact 投影（5 条约 1.7–2.1 KB）
      3) get     —— 按选定 ID 拉取完整 blind_spot / expire_if / source_url（二段式按需披露）
      4) stats   —— 覆盖统计、过期数量、行业分布（proposal 额外给出量化采购金额 P25/P50/P75）

用法:
  python lj-skills/scripts/atoms_query.py search --line proposal --q "医疗 废标" --limit 5
  python lj-skills/scripts/atoms_query.py get --line proposal --id jl-a01,jl-b07 --full
  python lj-skills/scripts/atoms_query.py catalog --line industry --active-only
  python lj-skills/scripts/atoms_query.py stats --line proposal --as-of 2026-12-26
  python lj-skills/scripts/atoms_query.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.dirname(os.path.dirname(_HERE))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    import lines_registry
except Exception as exc:
    sys.stderr.write("[atoms_query] failed to load lines_registry: %s\n" % exc)
    raise

try:
    import auto_refresh as AR
except Exception:
    AR = None

COMPACT_FIELDS_ATOMS2 = (
    "id", "type", "industry", "region", "title", "effect_kind",
    "effect_quote", "caliber", "benchmark_use", "source_url", "status", "review_due",
)
COMPACT_FIELDS_CAREER = (
    "id", "kind", "role_track", "group", "qid", "stem", "point", "scoring_anchor",
    "common_failure", "heading_verbatim",
)

# 从政务采购原文读数中抽取人民币金额并折算为万元（兼容 427.000000(万元) / （万元）等写法）
MONEY_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*[\(（]?\s*(亿元|万元|元)\s*[\)）]?")
PROJ_CODE_RE = re.compile(r"([A-Z]{2,}[0-9]{6,})")


def utf8_out():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _emit(text):
    utf8_out()
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write((text + "\n").encode("utf-8"))
        buf.flush()
    else:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def _registry():
    return lines_registry.load_lines(_HERE)


def _line_files(line_name, include_extra=True):
    reg = _registry()["lines"]
    if line_name not in reg:
        raise ValueError("未知线别 %r（可选：%s）" % (line_name, ", ".join(sorted(reg))))
    entry = reg[line_name]
    sk_dir = os.path.join(SUITE, entry["skill_dir"])
    files = []
    rels = list(entry.get("atoms_rel") or [])
    if include_extra:
        rels.extend(entry.get("extra_atoms_rel") or [])
    for rel in rels:
        p = os.path.join(sk_dir, rel.replace("/", os.sep))
        if os.path.isfile(p) and p not in files:
            files.append(p)
    return entry, files


def load_atoms(line_name, use_overlay=True, overlay_path=None):
    """读取指定线的全部原子记录（默认只读合并 ~/.lj-skills/atoms-overlay.json 运行态叠加层）。返回 list[dict]。"""
    _entry, files = _line_files(line_name)
    ov_doc = None
    if use_overlay and AR is not None and line_name != "career":
        try:
            ov_doc = AR.load_overlay(overlay_path)
        except Exception:
            ov_doc = None
    rows = []
    for fp in files:
        with io.open(fp, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                    if isinstance(obj, dict):
                        if ov_doc is not None:
                            obj = AR.merge_atom_with_overlay(line_name, obj, ov_doc)
                        rows.append(obj)
                except Exception:
                    continue
    return rows


def freshness_of(row, as_of):
    """返回 ('active'|'overdue'|'retired'|'needs_recheck'|'unknown')。"""
    st = str(row.get("status") or "").strip().lower()
    if st == "retired":
        return "retired"
    if st == "needs_recheck":
        return "needs_recheck"
    due = str(row.get("review_due") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", due) and as_of:
        return "overdue" if due < as_of else "active"
    return st or "unknown"


def _searchable_text(row, line_name):
    if line_name == "career":
        keys = ("id", "kind", "role_track", "track", "group", "topic", "stem", "point",
                "scoring_anchor", "common_failure", "heading_verbatim", "source")
    else:
        keys = ("id", "type", "industry", "region", "title", "scenario", "action",
                "effect_quote", "caliber", "publisher", "note")
    parts = []
    for k in keys:
        v = row.get(k)
        if v:
            parts.append(str(v))
    return " ".join(parts).lower()


def _project_compact(row, line_name, as_of):
    if line_name == "career":
        out = {k: row[k] for k in COMPACT_FIELDS_CAREER if row.get(k) not in (None, "", [])}
        if row.get("levels"):
            lv = row["levels"]
            if isinstance(lv, dict):
                out["levels_keys"] = sorted(lv.keys())
        return out
    out = {k: row[k] for k in COMPACT_FIELDS_ATOMS2 if row.get(k) not in (None, "")}
    out["freshness"] = freshness_of(row, as_of)
    return out


def query_atoms(line_name, q="", industry="", region="", atom_type="", kind="",
                track="", effect="", benchmark_only=False, active_only=False,
                include_retired=False, use_overlay=True, overlay_path=None,
                as_of="", limit=8):
    rows = load_atoms(line_name, use_overlay=use_overlay, overlay_path=overlay_path)
    terms = [t.strip().lower() for t in re.split(r"[\s,，]+", q or "") if t.strip()]
    ind_f = (industry or "").strip().lower()
    reg_f = (region or "").strip().lower()
    type_f = (atom_type or "").strip().lower()
    kind_f = (kind or "").strip().lower()
    track_f = (track or "").strip().lower()
    eff_f = (effect or "").strip().lower()

    scored = []
    for r in rows:
        fresh = freshness_of(r, as_of)
        if not include_retired and fresh == "retired":
            continue
        if active_only and fresh != "active":
            continue
        if ind_f and ind_f not in str(r.get("industry") or "").lower():
            continue
        if reg_f and reg_f not in str(r.get("region") or "").lower():
            continue
        if type_f and type_f != str(r.get("type") or "").lower():
            continue
        if kind_f and kind_f != str(r.get("kind") or "").lower():
            continue
        if track_f and track_f != str(r.get("role_track") or r.get("track") or "").lower():
            continue
        if eff_f and eff_f != str(r.get("effect_kind") or "").lower():
            continue
        if benchmark_only and str(r.get("benchmark_use") or "no") == "no":
            continue

        score = 0
        if terms:
            hay = _searchable_text(r, line_name)
            title_low = str(r.get("title") or r.get("stem") or "").lower()
            eff_low = str(r.get("effect_quote") or r.get("point") or "").lower()
            matched_all = True
            for t in terms:
                if t not in hay:
                    matched_all = False
                    break
                score += 1
                if t in title_low:
                    score += 3
                if t in eff_low:
                    score += 2
            if not matched_all:
                continue
        if fresh == "active":
            score += 1
        if str(r.get("effect_kind") or "") == "quantified":
            score += 1
        scored.append((score, str(r.get("id") or ""), r))

    scored.sort(key=lambda x: (-x[0], x[1]))
    total = len(scored)
    picked = [item[2] for item in scored[:max(1, limit)]]
    return total, picked


def _format_catalog_line(row, line_name, as_of):
    aid = str(row.get("id") or "")
    if line_name == "career":
        return "|".join([
            aid,
            str(row.get("kind") or ""),
            str(row.get("role_track") or row.get("track") or ""),
            str(row.get("group") or row.get("topic") or "")[:24],
            str(row.get("stem") or row.get("point") or "").replace("\n", " ")[:48],
        ])
    return "|".join([
        aid,
        str(row.get("industry") or "")[:16],
        str(row.get("region") or "")[:10],
        str(row.get("effect_kind") or ""),
        str(row.get("benchmark_use") or "no"),
        freshness_of(row, as_of),
        str(row.get("title") or "").replace("\n", " ")[:48],
    ])


def _extract_amounts_wan(text):
    vals = []
    for raw_num, unit in MONEY_RE.findall(text or ""):
        try:
            num = float(raw_num.replace(",", ""))
        except ValueError:
            continue
        if num <= 0:
            continue
        if unit == "亿元":
            vals.append(num * 10000.0)
        elif unit == "万元":
            vals.append(num)
        else:
            vals.append(num / 10000.0)
    return vals


def _quantile(sorted_vals, q):
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac, 2)


def _classify_amount_kind(text):
    if re.search(r"中标|成交|合同金额", text or ""):
        return "award"
    if re.search(r"预算|最高限价|招标控制价|采购限价", text or ""):
        return "budget"
    return "other"


def _project_key(row):
    m = PROJ_CODE_RE.search(str(row.get("title") or ""))
    if m:
        return m.group(1)
    url = str(row.get("source_url") or "").strip()
    if url:
        return url
    return str(row.get("id") or "")


def _quantiles_block(sorted_vals, caveat):
    if not sorted_vals:
        return None
    sorted_vals = sorted(sorted_vals)
    return {
        "unique_projects": len(sorted_vals),
        "min": round(sorted_vals[0], 2),
        "p25": _quantile(sorted_vals, 0.25),
        "p50": _quantile(sorted_vals, 0.50),
        "p75": _quantile(sorted_vals, 0.75),
        "max": round(sorted_vals[-1], 2),
        "caveat": caveat,
    }


def compute_stats(line_name, as_of, q="", industry="", region="", use_overlay=True, overlay_path=None):
    rows = load_atoms(line_name, use_overlay=use_overlay, overlay_path=overlay_path)
    if q or industry or region:
        _total, rows = query_atoms(line_name, q=q, industry=industry, region=region,
                                   use_overlay=use_overlay, overlay_path=overlay_path,
                                   as_of=as_of, limit=max(1, len(rows)))
    out = {
        "line": line_name,
        "as_of": as_of,
        "total": len(rows),
    }
    if line_name == "career":
        kinds, tracks = {}, {}
        for r in rows:
            k = str(r.get("kind") or "unknown")
            t = str(r.get("role_track") or r.get("track") or "shared")
            kinds[k] = kinds.get(k, 0) + 1
            tracks[t] = tracks.get(t, 0) + 1
        out["kinds"] = dict(sorted(kinds.items(), key=lambda x: -x[1]))
        out["tracks"] = dict(sorted(tracks.items(), key=lambda x: -x[1]))
        return out

    fresh_map, bench_map, ind_map, types_map = {}, {}, {}, {}
    quant = 0
    budget_by_proj = {}
    award_by_proj = {}
    dup_deduped = 0
    for r in rows:
        f = freshness_of(r, as_of)
        fresh_map[f] = fresh_map.get(f, 0) + 1
        b = str(r.get("benchmark_use") or "no")
        bench_map[b] = bench_map.get(b, 0) + 1
        ind = str(r.get("industry") or "未标注")
        ind_map[ind] = ind_map.get(ind, 0) + 1
        tp = str(r.get("type") or "unknown")
        types_map[tp] = types_map.get(tp, 0) + 1
        if r.get("effect_kind") == "quantified":
            quant += 1
        if line_name == "proposal":
            eq = r.get("effect_quote") or ""
            vals = _extract_amounts_wan(eq)
            if vals:
                pk = _project_key(r)
                kind = _classify_amount_kind(eq)
                bucket = award_by_proj if kind == "award" else budget_by_proj
                if pk in bucket:
                    dup_deduped += 1
                else:
                    bucket[pk] = vals[0]

    out["quantified"] = quant
    out["freshness"] = fresh_map
    out["benchmark_use"] = bench_map
    out["types"] = types_map
    out["top_industries"] = dict(sorted(ind_map.items(), key=lambda x: -x[1])[:12])
    if line_name == "proposal":
        out["duplicate_mentions_deduped"] = dup_deduped
        bq = _quantiles_block(
            list(budget_by_proj.values()),
            "按项目号/URL 去重后的预算或限价（单位：万元），仅作数量级锚点，须回查具体条目。",
        )
        aq = _quantiles_block(
            list(award_by_proj.values()),
            "按项目号/URL 去重后的中标/成交/合同金额（单位：万元），仅作数量级锚点，须回查具体条目。",
        )
        if bq:
            out["budget_wan_quantiles"] = bq
        if aq:
            out["award_wan_quantiles"] = aq
    return out


def _selfcheck():
    as_of = "2026-12-26"
    checks = []

    def ok(label, cond):
        checks.append((label, bool(cond)))

    for ln in ("proposal", "industry", "efficiency", "career"):
        _entry, files = _line_files(ln)
        raw_bytes = sum(os.path.getsize(f) for f in files)
        rows = load_atoms(ln)
        cat = "\n".join(_format_catalog_line(r, ln, as_of) for r in rows)
        cat_bytes = len(cat.encode("utf-8"))
        total_def, picked = query_atoms(ln, limit=5, as_of=as_of)
        total_all, _picked_all = query_atoms(ln, limit=5, as_of=as_of, include_retired=True)
        comp = json.dumps([_project_compact(r, ln, as_of) for r in picked], ensure_ascii=False)
        comp_bytes = len(comp.encode("utf-8"))
        ok(f"{ln} loaded > 200", len(rows) > 200)
        ok(f"{ln} catalog >= 10x smaller", raw_bytes / max(1, cat_bytes) >= 10.0)
        ok(f"{ln} 5-compact >= 100x smaller than full", raw_bytes / max(1, comp_bytes) >= 100.0)
        ok(f"{ln} query returns <= 5", len(picked) <= 5 and total_all == len(rows) and total_def <= total_all)

    # Freshness rules: active overdue vs retired exclusion
    ok("active past review_due classified overdue",
       freshness_of({"status": "active", "review_due": "2026-10-14"}, "2026-12-26") == "overdue")
    ok("retired past review_due stays retired",
       freshness_of({"status": "retired", "review_due": "2026-10-14"}, "2026-12-26") == "retired")
    # Efficiency fast/slow separation: retired fast-moving price atoms hidden by default, 0 overdue
    eff_st = compute_stats("efficiency", "2026-12-28", use_overlay=False)
    _eff_tot, eff_picked = query_atoms("efficiency", as_of="2026-12-28", limit=50, use_overlay=False)
    ok("efficiency retired >= 180 and overdue == 0 and default excludes retired",
       (eff_st["freshness"].get("retired") or 0) >= 180
       and (eff_st["freshness"].get("overdue") or 0) == 0
       and all(freshness_of(r, "2026-12-28") != "retired" for r in eff_picked))
    # Overlay merge sanity: virtual overlay recovers a needs_recheck row without touching static JSONL
    if AR is not None:
        import shutil, tempfile
        _otmp = tempfile.mkdtemp(prefix="lj_aq_ov_")
        try:
            _prop_rows = load_atoms("proposal", use_overlay=False)
            _target = next((r for r in _prop_rows if r.get("status") == "needs_recheck"), None)
            _ret_target = next((r for r in load_atoms("efficiency", use_overlay=False) if r.get("status") == "retired"), None)
            if _target and _ret_target:
                _ov_fp = os.path.join(_otmp, "ov.json")
                AR.save_overlay({
                    "schema": AR.OVERLAY_SCHEMA,
                    "lines": {
                        "proposal": {_target["id"]: {"status": "active", "accessed_on": "2026-12-28",
                                                     "review_days": 365, "review_due": "2027-12-28", "checked_at": "2026-12-28"}},
                        "efficiency": {_ret_target["id"]: {"status": "active", "accessed_on": "2026-12-28",
                                                           "review_days": 365, "review_due": "2027-12-28", "checked_at": "2026-12-28"}},
                    },
                }, path=_ov_fp)
                _mp = {r["id"]: r for r in load_atoms("proposal", use_overlay=True, overlay_path=_ov_fp)}
                _me = {r["id"]: r for r in load_atoms("efficiency", use_overlay=True, overlay_path=_ov_fp)}
                ok("overlay merges active status and preserves retired immutability",
                   _mp[_target["id"]]["status"] == "active" and _me[_ret_target["id"]]["status"] == "retired")
            else:
                ok("overlay merges active status and preserves retired immutability", True)
        finally:
            shutil.rmtree(_otmp, ignore_errors=True)
    # Budget quantiles sanity on proposal (deduped by project code, budget vs award split)
    prop_st = compute_stats("proposal", as_of)
    bq = prop_st.get("budget_wan_quantiles") or {}
    aq = prop_st.get("award_wan_quantiles") or {}
    ok("proposal budget quantiles monotonic",
       bq.get("unique_projects", 0) >= 20 and bq["p25"] <= bq["p50"] <= bq["p75"])
    ok("proposal award quantiles separated",
       aq.get("unique_projects", 0) >= 50 and aq["p25"] <= aq["p50"] <= aq["p75"])
    ok("proposal duplicates deduped", prop_st.get("duplicate_mentions_deduped", 0) > 0)
    # Industry includes extra_atoms_rel (private atoms.jsonl)
    _ind_entry, ind_files = _line_files("industry")
    ok("industry includes private atoms.jsonl",
       any(f.replace("\\", "/").endswith("user-knowledge-base/atoms.jsonl") for f in ind_files))
    # Career track filter sanity（v2.16.0 追加 Q31–Q32 后 ai-application bank_question 至少 32 条）
    ctot, cp = query_atoms("career", track="ai-application", kind="bank_question", limit=5)
    ok("career track+kind filter", ctot >= 32 and len(cp) == 5)
    # Money parser handles parenthesized units like 427.000000(万元)
    ok("money parser unit conversion and parens",
       _extract_amounts_wan("1.5亿元，200万元，50000元，427.000000(万元)") == [15000.0, 200.0, 5.0, 427.0])

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[atoms-query-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for lbl in misses:
        _emit("  FAIL %s" % lbl)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="知识原子两段式检索层（零依赖）")
    sub = ap.add_subparsers(dest="cmd")

    def add_common(p):
        p.add_argument("--line", required=True, help="proposal|industry|efficiency|career|all")
        p.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))
        p.add_argument("--no-overlay", action="store_true", help="忽略运行态 atoms-overlay.json")
        p.add_argument("--no-auto-refresh", action="store_true", help="不触发后台 SWR 刷新")

    p_cat = sub.add_parser("catalog")
    add_common(p_cat)
    p_cat.add_argument("--active-only", action="store_true")
    p_cat.add_argument("--include-retired", action="store_true")
    p_cat.add_argument("--limit", type=int, default=400)

    p_s = sub.add_parser("search")
    add_common(p_s)
    p_s.add_argument("--q", default="")
    p_s.add_argument("--industry", default="")
    p_s.add_argument("--region", default="")
    p_s.add_argument("--type", dest="atom_type", default="")
    p_s.add_argument("--kind", default="")
    p_s.add_argument("--track", default="")
    p_s.add_argument("--effect", default="")
    p_s.add_argument("--benchmark-only", action="store_true")
    p_s.add_argument("--active-only", action="store_true")
    p_s.add_argument("--include-retired", action="store_true")
    p_s.add_argument("--limit", type=int, default=8)
    p_s.add_argument("--format", choices=("compact", "full", "json"), default="compact")

    p_g = sub.add_parser("get")
    add_common(p_g)
    p_g.add_argument("--id", required=True, help="逗号分隔的原子 ID")
    p_g.add_argument("--full", action="store_true")

    p_st = sub.add_parser("stats")
    add_common(p_st)
    p_st.add_argument("--q", default="")
    p_st.add_argument("--industry", default="")
    p_st.add_argument("--region", default="")

    ns = ap.parse_args(args_in)
    if not ns.cmd:
        ap.print_help()
        return 2

    def _maybe_swr_atoms():
        if ns.no_auto_refresh or ns.no_overlay or AR is None:
            return
        try:
            need, _cnt = AR.needs_atoms_refresh(SUITE, as_of=ns.as_of, due_within=14)
            if need:
                ref_cli = os.path.join(_HERE, "atoms_refresh.py")
                if os.path.isfile(ref_cli):
                    AR.maybe_spawn_refresh(
                        "atoms",
                        [sys.executable, ref_cli, "--line", "all", "--due-within", "14",
                         "--include-needs-recheck", "--overlay", "--release-lock-task", "atoms"],
                    )
        except Exception:
            pass

    lines = ["proposal", "industry", "efficiency", "career"] if ns.line == "all" else [ns.line]
    use_ov = not ns.no_overlay
    try:
        if ns.cmd == "catalog":
            for ln in lines:
                _tot, picked = query_atoms(
                    ln, active_only=ns.active_only,
                    include_retired=ns.include_retired,
                    use_overlay=use_ov,
                    as_of=ns.as_of, limit=ns.limit,
                )
                _emit(f"# catalog line={ln} shown={len(picked)}/{_tot} as_of={ns.as_of}")
                for r in picked:
                    _emit(_format_catalog_line(r, ln, ns.as_of))
            _maybe_swr_atoms()
            return 0

        if ns.cmd == "search":
            results = []
            for ln in lines:
                tot, picked = query_atoms(
                    ln, q=ns.q, industry=ns.industry, region=ns.region,
                    atom_type=ns.atom_type, kind=ns.kind, track=ns.track,
                    effect=ns.effect, benchmark_only=ns.benchmark_only,
                    active_only=ns.active_only,
                    include_retired=ns.include_retired,
                    use_overlay=use_ov,
                    as_of=ns.as_of, limit=ns.limit,
                )
                proj = (picked if ns.format == "full"
                        else [_project_compact(r, ln, ns.as_of) for r in picked])
                results.append({"line": ln, "matched": tot, "returned": len(proj), "items": proj})
            if ns.format in ("json", "full"):
                payload = results[0] if len(results) == 1 else {"results": results}
                _emit(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                for res in results:
                    _emit(f"# search line={res['line']} matched={res['matched']} returned={res['returned']} as_of={ns.as_of}")
                    for item in res["items"]:
                        _emit(json.dumps(item, ensure_ascii=False))
            _maybe_swr_atoms()
            return 0

        if ns.cmd == "get":
            want = [x.strip() for x in ns.id.split(",") if x.strip()]
            want_set = set(want)
            found = []
            for ln in lines:
                for r in load_atoms(ln, use_overlay=use_ov):
                    if str(r.get("id") or "") in want_set:
                        found.append(r if ns.full else _project_compact(r, ln, ns.as_of))
            found_ids = {str(x.get("id") or "") for x in found}
            missing = [x for x in want if x not in found_ids]
            _emit(json.dumps({"found": found, "missing": missing}, ensure_ascii=False, indent=2))
            return 1 if missing else 0

        if ns.cmd == "stats":
            out = [compute_stats(ln, ns.as_of, q=ns.q, industry=ns.industry, region=ns.region, use_overlay=use_ov) for ln in lines]
            _emit(json.dumps(out[0] if len(out) == 1 else {"stats": out}, ensure_ascii=False, indent=2))
            _maybe_swr_atoms()
            return 0
    except ValueError as exc:
        _emit(f"[atoms_query] ERROR: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
