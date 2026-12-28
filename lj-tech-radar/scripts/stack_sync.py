#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stack_sync.py — 动态技术栈同步与查询引擎（运行态快照与源码分离、国内镜像兼容 PEP 691、自动消费 pricing_key）。

解决的核心问题：
  静态 Markdown 工具清单半年就过期（写死旧模型名与旧价格）。本脚本把「慢变量架构槽位」与
  「快变量工具活态/版本/价格」分离：
    · 清单在 stack-catalog.json（声明每个能力槽位的开源/国内闭源候选项与核验通道）；
    · 快照默认落在用户级共享缓存 LJ_STACK_SNAPSHOT / ~/.lj-skills/stack-snapshot.json（不随 LJ_STATE_DIR 漂移，也不污染技能源码目录）；
    · 国内网络优先：PyPI 国内镜像走标准 PEP 691 JSON Simple API，npm 走 npmmirror；
      GitHub 不可达时零报错降级为「保留上次快照 + 标 stale + 给出实时检索指令」；
    · 凡未配置 github/pypi/npm/pricing_key 任一自动化源键的条目（含国内闭源平台、zhipu-glm、openclaw），
      统一归入 verify_query 人工核验提示，不误报通道受阻失败；
    · 支持 `record` 把实时检索结果带 URL 与 UTC 时间戳写入快照。

用法:
  python scripts/stack_sync.py status [--as-of YYYY-MM-DD]
  python scripts/stack_sync.py query --slot <slot|all> [--ecosystem open_source|domestic_closed|hybrid] [--json]
  python scripts/stack_sync.py refresh [--slot <slot|all>] [--no-china-mirror]
  python scripts/stack_sync.py record --id <item_id> --url <https://...> --summary "<核验摘要>" [--status active|watch|risk]
  python scripts/stack_sync.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(_HERE)
DEFAULT_CATALOG = os.path.join(SKILL_DIR, "stack-catalog.json")


def default_snapshot_path(env=None):
    environ = os.environ if env is None else env
    explicit = (environ.get("LJ_STACK_SNAPSHOT") or "").strip()
    if explicit:
        return explicit
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json")


DEFAULT_SNAPSHOT = default_snapshot_path()

if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import data_sources as DS

AUTOMATED_KEYS = ("github", "pypi", "npm", "pricing_key", "openrouter_key", "llms_txt_url")
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
OPENROUTER_PAGE_URL = "https://openrouter.ai/models"
PYPI_OFFICIAL_JSON = "https://pypi.org/pypi/%s/json"
PYPI_TUNA_SIMPLE = "https://pypi.tuna.tsinghua.edu.cn/simple/%s/"
NPM_MIRRORS = (
    "https://registry.npmmirror.com/%s",
    "https://registry.npmjs.org/%s",
)


def _emit(text):
    DS.out(text)


def _atomic_write(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def load_catalog(path=DEFAULT_CATALOG):
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict) or doc.get("schema") != "stack-catalog-1":
        raise ValueError("stack-catalog.json schema 不合法")
    return doc


def load_snapshot(path=None):
    sp = path or default_snapshot_path()
    if not os.path.isfile(sp):
        return {"schema": "stack-snapshot-1", "updated_at": None, "entries": {}}
    try:
        with io.open(sp, encoding="utf-8", errors="replace") as fh:
            doc = json.load(fh)
        if isinstance(doc, dict) and isinstance(doc.get("entries"), dict):
            return doc
    except Exception:
        pass
    return {"schema": "stack-snapshot-1", "updated_at": None, "entries": {}}


def has_automated_source(item):
    return any(bool(item.get(k)) for k in AUTOMATED_KEYS)


def _parse_date(s):
    if not isinstance(s, str) or len(s) < 10:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def classify_activity(archived=False, days_since_update=None):
    """按客观发版/推送天数给活态分类，不拍脑袋。"""
    if archived:
        return "risk_archived"
    if days_since_update is None:
        return "unverified"
    if days_since_update <= 90:
        return "active"
    if days_since_update <= 180:
        return "slowing"
    return "stale_upstream"


def entry_freshness(snap_entry, ttl_days, as_of_str):
    if not isinstance(snap_entry, dict) or not snap_entry.get("retrieved_at"):
        return "unverified", None
    as_of = _parse_date(as_of_str) or datetime.now(timezone.utc).date()
    dt = _parse_date(snap_entry["retrieved_at"])
    if not dt:
        return "unverified", None
    age = max(0, (as_of - dt).days)
    return ("fresh" if age <= ttl_days else "stale"), age


def _format_entry_badge(entry):
    """按 stack-snapshot-1 真实结构提取权威版本/价格/活态标签。"""
    if not isinstance(entry, dict):
        return ""
    bits = []
    sigs = entry.get("signals") if isinstance(entry.get("signals"), dict) else {}
    gh = sigs.get("github") if isinstance(sigs.get("github"), dict) else {}
    py = sigs.get("pypi") if isinstance(sigs.get("pypi"), dict) else {}
    npm = sigs.get("npm") if isinstance(sigs.get("npm"), dict) else {}
    prc = sigs.get("pricing") if isinstance(sigs.get("pricing"), dict) else {}

    if gh.get("latest_release"):
        bits.append(str(gh["latest_release"]))
    elif py.get("version"):
        bits.append("pypi " + str(py["version"]))
    elif npm.get("version"):
        bits.append("npm " + str(npm["version"]))

    if prc.get("input_usd_per_m") is not None and prc.get("output_usd_per_m") is not None:
        bits.append(f"${prc['input_usd_per_m']}/${prc['output_usd_per_m']} per M")

    act = str(entry.get("activity") or "").strip()
    if act and act != "unverified":
        bits.append(act)

    if not bits:
        # 兼容极简历史测试夹具
        legacy = entry.get("latest_version") or entry.get("version") or entry.get("status")
        if legacy:
            bits.append(str(legacy))
    return " · ".join(bits)


def summarize_snapshot(path=None, ttl_days=14, max_highlights=5, as_of=None):
    """权威只读快照摘要函数（供 product_cli / proposal_cli 等全套件复用）。"""
    sp = path or default_snapshot_path()
    info = {
        "path": sp,
        "exists": False,
        "stale": True,
        "age_days": None,
        "updated_at": "",
        "fresh_count": 0,
        "highlights": [],
    }
    if not os.path.isfile(sp):
        return info
    try:
        with io.open(sp, encoding="utf-8-sig", errors="replace") as fh:
            doc = json.load(fh)
    except Exception:
        return info
    if not isinstance(doc, dict):
        return info
    info["exists"] = True
    entries = doc.get("entries") if isinstance(doc.get("entries"), dict) else {}
    dates = [
        str(v.get("retrieved_at") or "")[:10]
        for v in entries.values()
        if isinstance(v, dict) and v.get("retrieved_at")
    ]
    stamp = str(doc.get("updated_at") or "")[:10] or (max(dates) if dates else "")
    info["updated_at"] = stamp
    ref_day = _parse_date(as_of) if as_of else datetime.now(timezone.utc).date()
    if ref_day is None:
        ref_day = datetime.now(timezone.utc).date()
    if len(stamp) == 10:
        dt = _parse_date(stamp)
        if dt is not None:
            age = max(0, (ref_day - dt).days)
            info["age_days"] = age
            info["stale"] = age > int(ttl_days)
    fresh_n = 0
    highlights = []
    for key in sorted(entries):
        item = entries[key]
        if not isinstance(item, dict):
            continue
        rdate = str(item.get("retrieved_at") or "")[:10]
        dt_item = _parse_date(rdate)
        is_fresh = dt_item is not None and (ref_day - dt_item).days <= int(ttl_days)
        if is_fresh:
            fresh_n += 1
            if len(highlights) < int(max_highlights):
                badge = _format_entry_badge(item)
                label = f"`{key}` ({badge}, {rdate})" if badge else f"`{key}` ({rdate})"
                highlights.append(label)
    info["fresh_count"] = fresh_n
    info["highlights"] = highlights
    return info


def render_snapshot_markdown(snap, ttl_days=14):
    """生成统一格式的「技术栈基线快照」Markdown 区块。"""
    if snap.get("exists") and not snap.get("stale"):
        lines = [
            "## 技术栈基线快照",
            "",
            f"- 快照日期：{snap['updated_at']}（距今 {snap['age_days']} 天，新鲜项 {snap['fresh_count']} 条）",
        ]
        if snap.get("highlights"):
            lines.append("- 已核验样本：" + "、".join(snap["highlights"]))
        return "\n".join(lines) + "\n\n"
    return (
        "## 技术栈基线快照\n\n"
        f"- ⚠ 当前技术栈快照缺失或超过 {ttl_days} 天，定型前请先执行 `python lj-tech-radar/scripts/stack_sync.py refresh`。\n\n"
    )


def _extract_pep691_latest(doc):
    """从 PEP 691 JSON Simple API 响应中提取最新版本号（排除明显 yanked 文件）。"""
    versions = doc.get("versions")
    if isinstance(versions, list) and versions:
        return str(versions[-1])
    files = doc.get("files") or []
    best = None
    for f in files:
        if not isinstance(f, dict) or f.get("yanked"):
            continue
        fn = str(f.get("filename") or "")
        m = re.search(r"-(\d+\.\d+(?:\.\d+)?)(?:[-+.]|\.(?:tar\.gz|whl))", fn)
        if m:
            best = m.group(1)
    return best


def _fetch_pypi_tuna_simple(pkg):
    url = PYPI_TUNA_SIMPLE % pkg
    req = urllib.request.Request(url, headers={
        "User-Agent": DS.USER_AGENT,
        "Accept": "application/vnd.pypi.simple.v1+json",
    })
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            if resp.status != 200:
                return None, "HTTP %s" % resp.status
            body = resp.read()
            fetched_at = DS.stamp_now()
            doc = json.loads(body.decode("utf-8", "replace"))
            ver = _extract_pep691_latest(doc)
            if not ver:
                return None, "PEP 691 响应无版本信息"
            return {
                "version": ver, "upload_time": None, "days_since_release": None,
                "source_url": "https://pypi.org/project/%s/" % pkg,
                "retrieved_at": fetched_at, "mirror_used": url,
            }, None
    except Exception as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)


def _fetch_pypi_official(pkg):
    api_url = PYPI_OFFICIAL_JSON % pkg
    st, body, _hdr, _el, err = DS.http_get(api_url, timeout=15)
    fetched_at = DS.stamp_now()
    if st == 200 and body:
        try:
            doc = json.loads(body.decode("utf-8", "replace"))
            info = doc.get("info") or {}
            ver = info.get("version") or ""
            releases = doc.get("releases") or {}
            files = releases.get(ver) or []
            times = [f.get("upload_time_iso_8601") or f.get("upload_time")
                     for f in files if isinstance(f, dict) and (f.get("upload_time_iso_8601") or f.get("upload_time"))]
            up = max(times) if times else None
            days = DS._days_since(up, datetime.strptime(fetched_at, "%Y-%m-%dT%H:%M:%SZ"))
            return {
                "version": ver, "upload_time": up, "days_since_release": days,
                "source_url": info.get("package_url") or api_url,
                "retrieved_at": fetched_at, "mirror_used": api_url,
            }, None
        except Exception as exc:
            return None, str(exc)
    return None, err or ("HTTP %s" % st)


def _fetch_pypi_with_fallback(pkg, china_mirror=True):
    if china_mirror:
        res, err1 = _fetch_pypi_tuna_simple(pkg)
        if res:
            return res, None
        res2, err2 = _fetch_pypi_official(pkg)
        return res2, None if res2 else ("tuna:%s | pypi:%s" % (err1, err2))
    res, err1 = _fetch_pypi_official(pkg)
    if res:
        return res, None
    res2, err2 = _fetch_pypi_tuna_simple(pkg)
    return res2, None if res2 else ("pypi:%s | tuna:%s" % (err1, err2))


def _fetch_npm_with_fallback(pkg, china_mirror=True):
    from urllib.parse import quote
    enc = quote(pkg, safe="")
    urls = list(NPM_MIRRORS) if china_mirror else list(reversed(NPM_MIRRORS))
    last_err = ""
    for tmpl in urls:
        api_url = tmpl % enc
        st, body, _hdr, _el, err = DS.http_get(api_url, timeout=15)
        fetched_at = DS.stamp_now()
        if st == 200 and body:
            try:
                doc = json.loads(body.decode("utf-8", "replace"))
                ver = (doc.get("dist-tags") or {}).get("latest") or doc.get("version") or ""
                times = doc.get("time") or {}
                pub = times.get(ver) if isinstance(times, dict) else None
                days = DS._days_since(pub, datetime.strptime(fetched_at, "%Y-%m-%dT%H:%M:%SZ"))
                return {
                    "version": ver, "published_at": pub, "days_since_release": days,
                    "source_url": "https://www.npmjs.com/package/%s" % pkg,
                    "retrieved_at": fetched_at, "mirror_used": api_url,
                }, None
            except Exception as exc:
                last_err = str(exc)
        else:
            last_err = err or ("HTTP %s" % st)
    return None, last_err


def _usd_str_per_million(value):
    """把 OpenRouter 返回的单 token 美元字符串安全换算为每百万 token 美元价。"""
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num < 0:
        return None
    return round(num * 1_000_000, 6)


def _match_openrouter_signal(openrouter_key, models_list, retrieved_at):
    """在 OpenRouter /api/v1/models 列表中匹配 openrouter_key，优先 canonical（排除 :batch/:tee/:free）。"""
    if not openrouter_key or not isinstance(models_list, list):
        return None
    want = openrouter_key.strip().lower()
    exact = [m for m in models_list if isinstance(m, dict) and str(m.get("id") or "").lower() == want]
    if exact:
        ranked = exact
    else:
        cands = [
            m for m in models_list
            if isinstance(m, dict) and want in str(m.get("id") or "").lower()
        ]
        if not cands:
            return None

        def _sort_key(m):
            mid = str(m.get("id") or "").lower()
            is_variant = 1 if any(s in mid for s in (":batch", ":tee", ":free")) else 0
            is_prefix = 0 if mid.startswith(want) else 1
            return (is_variant, is_prefix, len(mid), mid)

        ranked = sorted(cands, key=_sort_key)

    first = ranked[0]
    pricing = first.get("pricing") if isinstance(first.get("pricing"), dict) else {}
    return {
        "pricing_key": openrouter_key,
        "provider_source": "openrouter",
        "matched_count": len(ranked),
        "top_keys": [str(m.get("id") or "") for m in ranked[:3]],
        "input_usd_per_m": _usd_str_per_million(pricing.get("prompt")),
        "output_usd_per_m": _usd_str_per_million(pricing.get("completion")),
        "cache_read_usd_per_m": _usd_str_per_million(pricing.get("input_cache_read")),
        "cache_write_usd_per_m": _usd_str_per_million(pricing.get("input_cache_write")),
        "context_length": first.get("context_length"),
        "has_tiered_or_time_overrides": bool(pricing.get("overrides")),
        "source_url": OPENROUTER_PAGE_URL,
        "retrieved_at": retrieved_at,
        "caveat": "OpenRouter 实时 USD 汇总口径，仅供参考，国内人民币阶梯价/资源包须以官方定价页为准。",
    }


def _load_openrouter_cache():
    st, body, _hdr, _el, err = DS.http_get(OPENROUTER_MODELS_URL, timeout=20)
    fetched_at = DS.stamp_now()
    if err or st != 200 or not body:
        return None, None, (err or ("HTTP %s" % st))
    try:
        doc = json.loads(body.decode("utf-8", "replace"))
        models = doc.get("data") if isinstance(doc, dict) else None
        if not isinstance(models, list):
            return None, None, "顶层 data 非数组"
        return models, fetched_at, None
    except Exception as exc:
        return None, None, str(exc)


def _probe_llms_txt(url):
    st, body, _hdr, _el, err = DS.http_get(url, timeout=12)
    fetched_at = DS.stamp_now()
    if err or st != 200 or not body:
        return None, (err or ("HTTP %s" % st))
    return {
        "url": url,
        "status": st,
        "bytes": len(body),
        "sha256_short": DS.short_sha256(body),
        "retrieved_at": fetched_at,
    }, None


def _match_pricing_signal(pricing_key, pricing_table, retrieved_at):
    """在 litellm 定价字典中匹配 pricing_key，返回精简带出处信号或 None。"""
    if not pricing_key or not isinstance(pricing_table, dict):
        return None
    keys = [k for k in pricing_table if k != "sample_spec"]
    hits, total = DS._match_keys(pricing_key, keys, exact=False, limit=3)
    if not hits:
        return None
    first = pricing_table.get(hits[0]) or {}
    return {
        "pricing_key": pricing_key,
        "provider_source": "litellm",
        "matched_count": total,
        "top_keys": hits,
        "input_usd_per_m": DS._num_per_million(first.get("input_cost_per_token")),
        "output_usd_per_m": DS._num_per_million(first.get("output_cost_per_token")),
        "cache_read_usd_per_m": DS._num_per_million(first.get("cache_read_input_token_cost")),
        "max_input_tokens": first.get("max_input_tokens"),
        "source_url": DS.LITELLM_PAGE_URL,
        "retrieved_at": retrieved_at,
        "caveat": "第三方 USD 汇总口径，仅供参考，须与官方人民币定价页核对。",
    }


def _load_pricing_cache():
    st, body, _hdr, _el, err = DS.http_get(DS.LITELLM_RAW_URL, timeout=20)
    fetched_at = DS.stamp_now()
    if err or st != 200 or not body:
        return None, None, (err or ("HTTP %s" % st))
    try:
        doc = json.loads(body.decode("utf-8", "replace"))
        if not isinstance(doc, dict):
            return None, None, "顶层结构非对象"
        return doc, fetched_at, None
    except Exception as exc:
        return None, None, str(exc)


def _refresh_one_item(item, china_mirror=True, pricing_cache=None, openrouter_cache=None):
    """按是否存在自动化源键分流；无源键项统一提示人工核验（不再误报失败）。"""
    iid = item["id"]
    if not has_automated_source(item):
        vq = item.get("verify_query") or item.get("official_url") or iid
        return iid, None, "manual", "无公开自动化源：请用 anysearch/WebSearch 执行 `%s` 后走 `stack_sync.py record`" % vq

    signals = {}
    errors = []
    days_candidates = []
    archived = False
    source_url = item.get("official_url") or ""
    retrieved_at = None

    # 价格信号：优先 OpenRouter 实时 JSON API，失败或未命中自动降级 LiteLLM 定价表
    if item.get("openrouter_key") or item.get("pricing_key"):
        price_sig = None
        price_errs = []
        if item.get("openrouter_key"):
            mlist, oret, oerr = openrouter_cache if openrouter_cache else (None, None, "未预载 OpenRouter 表")
            if mlist and oret:
                price_sig = _match_openrouter_signal(item["openrouter_key"], mlist, oret)
                if price_sig:
                    source_url = source_url or price_sig["source_url"]
                    retrieved_at = retrieved_at or oret
                else:
                    price_errs.append("openrouter:未命中 %s" % item["openrouter_key"])
            else:
                price_errs.append("openrouter:%s" % oerr)
        if price_sig is None and item.get("pricing_key"):
            ptable, pret, perr = pricing_cache if pricing_cache else (None, None, "未预载定价表")
            if ptable and pret:
                price_sig = _match_pricing_signal(item["pricing_key"], ptable, pret)
                if price_sig:
                    source_url = source_url or price_sig["source_url"]
                    retrieved_at = retrieved_at or pret
                else:
                    price_errs.append("pricing:未命中 %s" % item["pricing_key"])
            else:
                price_errs.append("pricing:%s" % perr)
        if price_sig is not None:
            signals["pricing"] = price_sig
        elif price_errs:
            errors.extend(price_errs)

    if item.get("llms_txt_url"):
        lres, lerr = _probe_llms_txt(item["llms_txt_url"])
        if lres:
            signals["llms_txt"] = lres
            source_url = source_url or lres["url"]
            retrieved_at = retrieved_at or lres["retrieved_at"]
        else:
            errors.append("llms_txt:%s" % lerr)

    if item.get("pypi"):
        res, err = _fetch_pypi_with_fallback(item["pypi"], china_mirror=china_mirror)
        if res:
            signals["pypi"] = res
            source_url = res["source_url"]
            retrieved_at = res["retrieved_at"]
            if res.get("days_since_release") is not None:
                days_candidates.append(res["days_since_release"])
        else:
            errors.append("pypi:%s" % err)

    if item.get("npm"):
        res, err = _fetch_npm_with_fallback(item["npm"], china_mirror=china_mirror)
        if res:
            signals["npm"] = res
            source_url = res["source_url"]
            retrieved_at = res["retrieved_at"]
            if res.get("days_since_release") is not None:
                days_candidates.append(res["days_since_release"])
        else:
            errors.append("npm:%s" % err)

    if item.get("github"):
        row, code, err = DS._fetch_github_data(item["github"])
        if code == DS.EXIT_OK and row:
            signals["github"] = {
                "latest_release": row.get("latest_release"),
                "pushed_at": row.get("pushed_at"),
                "days_since_push": row.get("days_since_push"),
                "days_since_release": row.get("days_since_release"),
                "stars": row.get("stars"),
                "archived": row.get("archived"),
            }
            archived = archived or bool(row.get("archived"))
            source_url = row["source_url"]
            retrieved_at = row["retrieved_at"]
            for dk in ("days_since_release", "days_since_push"):
                if row.get(dk) is not None:
                    days_candidates.append(row[dk])
        else:
            errors.append("github:%s" % err)

    if not signals or not retrieved_at:
        return iid, None, "failed", "通道受阻（保留原快照）：%s" % "；".join(errors or ["无可用开源接口"])

    min_days = min(days_candidates) if days_candidates else None
    activity = classify_activity(archived=archived, days_since_update=min_days)
    entry = {
        "id": iid,
        "name": item["name"],
        "activity": activity,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
        "signals": signals,
        "partial_errors": errors,
    }
    DS.require_provenance(entry)
    return iid, entry, "updated", None


def _all_items(catalog, slot_filter="all"):
    slots = catalog.get("slots") or {}
    if slot_filter != "all" and slot_filter not in slots:
        raise ValueError("未知槽位 %r（可选：%s）" % (slot_filter, ", ".join(sorted(slots))))
    picked = sorted(slots) if slot_filter == "all" else [slot_filter]
    out = []
    for sl in picked:
        smeta = slots[sl]
        for it in smeta.get("items") or []:
            out.append((sl, smeta, it))
    return out


def _selfcheck():
    checks = []
    def ok(name, cond):
        checks.append((name, bool(cond)))

    cat = load_catalog()
    slots = cat["slots"]
    all_its = _all_items(cat, "all")
    item_map = {it["id"]: it for _, _, it in all_its}
    ok("catalog loads >= 7 slots", len(slots) >= 7)
    ok("catalog has >= 18 items", len(all_its) >= 18)
    ok("item ids unique", len(item_map) == len(all_its))
    ok("includes domestic portals (dingtalk/feishu/wecom)",
       {"dingtalk-ai", "feishu-ai", "wecom-ai"}.issubset(set(item_map)))
    ok("includes xinchuang all-in-one & ragflow & fastgpt",
       {"xinchuang-all-in-one", "ragflow", "fastgpt"}.issubset(set(item_map)))
    ok("default snapshot outside SKILL_DIR",
       not os.path.normcase(os.path.abspath(default_snapshot_path())).startswith(
           os.path.normcase(os.path.abspath(SKILL_DIR))))
    # coze-cn 与 openclaw 无开源自动化源键 → 必须归入 manual 提示而非报错
    _i1, _e1, kind_c, _n1 = _refresh_one_item(item_map["coze-cn"])
    _i2, _e2, kind_o, _n2 = _refresh_one_item(item_map["openclaw"])
    ok("items without automated keys route to manual verify", kind_c == "manual" and kind_o == "manual")
    # 国产 MaaS 槽位覆盖与 llms.txt 文档探测覆盖
    maas_items = [it for sl, _sm, it in all_its if sl == "domestic_maas_models"]
    auto_price_items = [it for _, _, it in all_its if it.get("openrouter_key") or it.get("pricing_key")]
    llms_items = [it for _, _, it in all_its if it.get("llms_txt_url")]
    ok("domestic_maas_models has >= 6 items all with automated pricing",
       len(maas_items) >= 6 and all(it.get("openrouter_key") or it.get("pricing_key") for it in maas_items))
    ok("automated pricing coverage >= 6 items", len(auto_price_items) >= 6)
    ok("llms_txt_url coverage >= 4 items", len(llms_items) >= 4)
    # OpenRouter 价格匹配（canonical 优先于 :batch/:tee/:free）
    fake_or = [
        {"id": "z-ai/glm-5.4:batch", "context_length": 1000000,
         "pricing": {"prompt": "0.000001", "completion": "0.000003"}},
        {"id": "z-ai/glm-5.4:tee", "context_length": 1000000,
         "pricing": {"prompt": "0.000002", "completion": "0.000005"}},
        {"id": "z-ai/glm-5.4", "context_length": 1048576,
         "pricing": {"prompt": "0.0000014", "completion": "0.0000044",
                     "input_cache_read": "0.00000026",
                     "overrides": [{"min_prompt_tokens": 128000, "prompt": "0.000002"}]}},
    ]
    osig = _match_openrouter_signal("z-ai/glm-5", fake_or, DS.stamp_now())
    ok("openrouter matcher prefers canonical and parses cache/overrides",
       osig is not None and osig["top_keys"][0] == "z-ai/glm-5.4"
       and osig["input_usd_per_m"] == 1.4 and osig["output_usd_per_m"] == 4.4
       and osig["cache_read_usd_per_m"] == 0.26 and osig["context_length"] == 1048576
       and osig["has_tiered_or_time_overrides"] is True)
    # OpenRouter 离线时自动降级到 LiteLLM pricing_key
    fake_table = {"deepseek-chat": {"input_cost_per_token": 0.000001, "output_cost_per_token": 0.000002,
                                    "cache_read_input_token_cost": 0.0000001, "max_input_tokens": 128000}}
    _fi, fe, fkind, _fnote = _refresh_one_item(
        item_map["deepseek-api"],
        pricing_cache=(fake_table, DS.stamp_now(), None),
        openrouter_cache=(None, None, "offline"),
    )
    ok("refresh falls back to litellm when openrouter offline",
       fkind == "updated" and fe is not None
       and fe["signals"]["pricing"]["provider_source"] == "litellm"
       and fe["signals"]["pricing"]["cache_read_usd_per_m"] == 0.1)
    # pricing_key 匹配逻辑
    sig = _match_pricing_signal("deepseek-chat", fake_table, DS.stamp_now())
    ok("pricing_key signal matcher works",
       sig is not None and sig["input_usd_per_m"] == 1.0 and sig["provider_source"] == "litellm")
    ok("PEP 691 version extraction works", _extract_pep691_latest({"versions": ["1.0.0", "1.2.3"]}) == "1.2.3")
    ok("activity classification rules",
       classify_activity(True, 5) == "risk_archived"
       and classify_activity(False, 30) == "active"
       and classify_activity(False, 120) == "slowing"
       and classify_activity(False, 240) == "stale_upstream")
    ok("freshness TTL check",
       entry_freshness({"retrieved_at": "2026-12-20T00:00:00Z"}, 14, "2026-12-27")[0] == "fresh"
       and entry_freshness({"retrieved_at": "2026-11-01T00:00:00Z"}, 14, "2026-12-27")[0] == "stale"
       and entry_freshness(None, 14, "2026-12-27")[0] == "unverified")
    bad_rec = False
    try:
        DS.require_provenance({"source_url": "not-a-url", "retrieved_at": DS.stamp_now()})
    except DS.ProvenanceError:
        bad_rec = True
    ok("provenance guard rejects invalid URL", bad_rec)
    gh_h = DS._build_headers("https://api.github.com/repos/n8n-io/n8n", {"GH_TOKEN": "t123"})
    ok("data_sources injects GH_TOKEN only for GitHub API",
       gh_h.get("Authorization") == "Bearer t123"
       and "Authorization" not in DS._build_headers("https://example.com/", {"GH_TOKEN": "t123"}))
    ok("skip-fresh helper identifies fresh vs stale",
       entry_freshness({"retrieved_at": "2026-12-26T00:00:00Z"}, 14, "2026-12-27")[0] == "fresh"
       and entry_freshness({"retrieved_at": "2026-11-01T00:00:00Z"}, 14, "2026-12-27")[0] == "stale")
    ok("LJ_STATE_DIR does not hijack global stack snapshot path",
       default_snapshot_path({"LJ_STATE_DIR": "/tmp/isolated_state"})
       == os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json"))
    ok("LJ_STACK_SNAPSHOT overrides default snapshot path",
       default_snapshot_path({"LJ_STACK_SNAPSHOT": "/tmp/custom-stack.json"})
       == "/tmp/custom-stack.json")
    import tempfile, shutil
    _tmp = tempfile.mkdtemp(prefix="lj_ss_sum_")
    try:
        _fp = os.path.join(_tmp, "snap.json")
        _atomic_write(_fp, json.dumps({
            "schema": "stack-snapshot-1",
            "updated_at": "2026-12-27T10:00:00Z",
            "entries": {
                "dify": {"activity": "active", "retrieved_at": "2026-12-27T10:00:00Z",
                         "signals": {"github": {"latest_release": "v1.21.1"}}},
                "deepseek-api": {"activity": "unverified", "retrieved_at": "2026-12-27T10:00:00Z",
                                 "signals": {"pricing": {"input_usd_per_m": 0.28, "output_usd_per_m": 0.42}}},
            },
        }, ensure_ascii=False))
        _sum = summarize_snapshot(_fp, ttl_days=14, as_of="2026-12-28")
        ok("summarize_snapshot extracts nested release, pricing and activity",
           (not _sum["stale"]) and _sum["fresh_count"] == 2
           and any("v1.21.1" in h and "active" in h for h in _sum["highlights"])
           and any("$0.28/$0.42 per M" in h for h in _sum["highlights"]))
        _stale = summarize_snapshot(_fp, ttl_days=14, as_of="2027-02-01")
        ok("summarize_snapshot flags snapshot past TTL as stale", _stale["stale"] is True)
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)

    misses = [n for n, passed in checks if not passed]
    _emit("[stack-sync-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 1 if misses else 0


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-tech-radar 动态技术栈同步与查询引擎")
    ap.add_argument("--catalog", default=DEFAULT_CATALOG)
    ap.add_argument("--snapshot", default=default_snapshot_path())
    sub = ap.add_subparsers(dest="cmd")

    p_st = sub.add_parser("status")
    p_st.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))

    p_q = sub.add_parser("query")
    p_q.add_argument("--slot", default="all")
    p_q.add_argument("--ecosystem", default="")
    p_q.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))
    p_q.add_argument("--no-auto-refresh", action="store_true")
    p_q.add_argument("--json", action="store_true")

    p_ref = sub.add_parser("refresh")
    p_ref.add_argument("--slot", default="all")
    p_ref.add_argument("--no-china-mirror", action="store_true")
    p_ref.add_argument("--workers", type=int, default=8, help="并发线程数（默认 8，上限 16）")
    p_ref.add_argument("--skip-fresh", action="store_true", help="跳过快照内未过期的 fresh 条目")
    p_ref.add_argument("--release-lock-task", default="", help="后台刷新结束时释放 auto_refresh 锁")
    p_ref.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))

    p_rec = sub.add_parser("record")
    p_rec.add_argument("--id", required=True)
    p_rec.add_argument("--url", required=True)
    p_rec.add_argument("--summary", required=True)
    p_rec.add_argument("--status", choices=("active", "watch", "risk"), default="active")

    ns = ap.parse_args(args_in)
    if not ns.cmd:
        ap.print_help()
        return 2

    cat = load_catalog(ns.catalog)
    snap = load_snapshot(ns.snapshot)
    ttl = int(cat.get("ttl_days_default") or 14)

    if ns.cmd == "status":
        items = _all_items(cat, "all")
        counts = {"fresh": 0, "stale": 0, "unverified": 0}
        auto_price_n = 0
        llms_n = 0
        for _sl, _sm, it in items:
            f, _age = entry_freshness(snap["entries"].get(it["id"]), ttl, ns.as_of)
            counts[f] += 1
            if it.get("openrouter_key") or it.get("pricing_key"):
                auto_price_n += 1
            if it.get("llms_txt_url"):
                llms_n += 1
        _emit(json.dumps({
            "as_of": ns.as_of, "ttl_days": ttl, "slots": len(cat["slots"]),
            "total_items": len(items),
            "automated_pricing_items": auto_price_n,
            "llms_txt_items": llms_n,
            "freshness": counts,
            "snapshot_path": ns.snapshot,
            "snapshot_updated_at": snap.get("updated_at"),
        }, ensure_ascii=False, indent=2))
        return 0

    if ns.cmd == "query":
        items = _all_items(cat, ns.slot)
        out_rows = []
        for sl, smeta, it in items:
            if ns.ecosystem and it.get("ecosystem") != ns.ecosystem:
                continue
            se = snap["entries"].get(it["id"])
            fresh, age = entry_freshness(se, ttl, ns.as_of)
            row = {
                "slot": sl, "slot_label": smeta["label"], "layer": smeta["layer"],
                "id": it["id"], "name": it["name"], "ecosystem": it["ecosystem"],
                "fit": it["fit"], "official_url": it.get("official_url"),
                "verify_query": it.get("verify_query"),
                "freshness": fresh, "age_days": age,
                "snapshot": se,
            }
            out_rows.append(row)
        def _maybe_swr_stack():
            if getattr(ns, "no_auto_refresh", False):
                return
            try:
                ar_dir = os.path.join(os.path.dirname(SKILL_DIR), "lj-skills", "scripts")
                if os.path.isfile(os.path.join(ar_dir, "auto_refresh.py")):
                    if ar_dir not in sys.path:
                        sys.path.insert(0, ar_dir)
                    import auto_refresh as AR
                    need, _info = AR.needs_stack_refresh(ttl_days=ttl, as_of=ns.as_of)
                    if need:
                        AR.maybe_spawn_refresh(
                            "stack",
                            [sys.executable, "-S", os.path.abspath(__file__), "refresh",
                             "--skip-fresh", "--release-lock-task", "stack"],
                        )
            except Exception:
                pass

        if ns.json:
            _emit(json.dumps({"as_of": ns.as_of, "count": len(out_rows), "items": out_rows},
                             ensure_ascii=False, indent=2))
            _maybe_swr_stack()
            return 0
        for r in out_rows:
            act = (r["snapshot"] or {}).get("activity") or "未核验"
            _emit(f"[{r['slot']}] {r['id']} | {r['name']} | {r['ecosystem']} | freshness={r['freshness']} | activity={act}")
            _emit(f"  适用：{r['fit']}")
            if r["freshness"] != "fresh" and r.get("verify_query"):
                _emit(f"  待实时核验：`{r['verify_query']}`")
        _maybe_swr_stack()
        return 0

    if ns.cmd == "record":
        all_ids = {it["id"]: it for _, _, it in _all_items(cat, "all")}
        if ns.id not in all_ids:
            _emit(f"✘ stack-catalog.json 中找不到 id={ns.id!r}")
            return 2
        entry = {
            "id": ns.id,
            "name": all_ids[ns.id]["name"],
            "activity": ns.status,
            "summary": ns.summary.strip(),
            "source_url": ns.url.strip(),
            "retrieved_at": DS.stamp_now(),
            "recorded_by": "verified_search",
        }
        DS.require_provenance(entry)
        snap["entries"][ns.id] = entry
        snap["updated_at"] = entry["retrieved_at"]
        _atomic_write(ns.snapshot, json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
        _emit(f"✔ 已记录 {ns.id}（{entry['retrieved_at']} · {entry['source_url']}）→ {ns.snapshot}")
        return 0

    if ns.cmd == "refresh":
        rc_ref = 0
        try:
            items = [it for _, _, it in _all_items(cat, ns.slot)]
            china_mirror = not ns.no_china_mirror
            skipped_fresh = 0
            if ns.skip_fresh:
                pending = []
                for it in items:
                    f, _age = entry_freshness(snap["entries"].get(it["id"]), ttl, ns.as_of)
                    if f == "fresh":
                        skipped_fresh += 1
                        _emit(f"· {it['id']}: fresh（已跳过）")
                    else:
                        pending.append(it)
                items = pending
            openrouter_cache = None
            if any(it.get("openrouter_key") for it in items):
                openrouter_cache = _load_openrouter_cache()
            pricing_cache = None
            if any(it.get("pricing_key") for it in items):
                pricing_cache = _load_pricing_cache()
            updated, manual, failed = 0, 0, 0
            if items:
                max_w = max(1, min(16, int(ns.workers or 8), len(items)))
                with ThreadPoolExecutor(max_workers=max_w) as pool:
                    futs = [pool.submit(_refresh_one_item, it, china_mirror, pricing_cache, openrouter_cache) for it in items]
                    for fut in futs:
                        iid, entry, kind, note = fut.result()
                        if kind == "updated" and entry is not None:
                            snap["entries"][iid] = entry
                            updated += 1
                            _emit(f"✔ {iid}: activity={entry['activity']} ({entry['source_url']})")
                        elif kind == "manual":
                            manual += 1
                            _emit(f"· {iid}: {note}")
                        else:
                            failed += 1
                            _emit(f"⚠ {iid}: {note}")
            if updated > 0:
                snap["updated_at"] = DS.stamp_now()
                _atomic_write(ns.snapshot, json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
            _emit(f"REFRESH updated={updated} skipped_fresh={skipped_fresh} manual_verify={manual} failed={failed} snapshot={ns.snapshot}")
        except Exception:
            rc_ref = 1
            raise
        finally:
            if getattr(ns, "release_lock_task", ""):
                try:
                    ar_dir = os.path.join(os.path.dirname(SKILL_DIR), "lj-skills", "scripts")
                    if os.path.isfile(os.path.join(ar_dir, "auto_refresh.py")):
                        if ar_dir not in sys.path:
                            sys.path.insert(0, ar_dir)
                        import auto_refresh as AR
                        AR.release_lock(ns.release_lock_task, rc=rc_ref)
                except Exception:
                    pass
        return rc_ref
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DS.ProvenanceError as exc:
        DS.write_utf8(sys.stderr, u"✘ 出处守卫拦截：%s\n" % exc)
        sys.exit(DS.EXIT_GUARD)
