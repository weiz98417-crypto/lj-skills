#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stack_sync.py — 动态技术栈同步与查询引擎（国内网络优先、开源自动拉取 + 闭源带出处记录、TTL 感知）。

解决的核心问题：
  静态 Markdown 工具清单半年就过期（写死旧模型名与旧价格）。本脚本把「慢变量架构槽位」与
  「快变量工具活态/版本/价格」分离：
    · 清单在 stack-catalog.json（声明每个能力槽位的开源/国内闭源候选项与核验通道）；
    · 快照在 stack-snapshot.json（每条带 source_url + retrieved_at + 活态状态，受 TTL 约束）；
    · 国内网络优先：PyPI 自动支持清华镜像回退，npm 支持 npmmirror 回退，GitHub 不可达时零报错
      降级为「使用上次快照 + 标 stale + 给出实时检索指令」；
    · 国内闭源生态（钉钉/飞书/企微/扣子/百炼/一体机）是一等公民，支持 `record` 把实时检索结果
      带 URL 与 UTC 时间戳写入快照。

用法:
  python scripts/stack_sync.py status [--as-of YYYY-MM-DD]
  python scripts/stack_sync.py query --slot <slot|all> [--ecosystem open_source|domestic_closed|hybrid] [--json]
  python scripts/stack_sync.py refresh [--slot <slot|all>] [--china-mirror]
  python scripts/stack_sync.py record --id <item_id> --url <https://...> --summary "<核验摘要>" [--status active|watch|risk]
  python scripts/stack_sync.py --selfcheck
"""

import argparse
import io
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(_HERE)
DEFAULT_CATALOG = os.path.join(SKILL_DIR, "stack-catalog.json")
DEFAULT_SNAPSHOT = os.path.join(SKILL_DIR, "stack-snapshot.json")

if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import data_sources as DS

PYPI_MIRRORS = (
    "https://pypi.org/pypi/%s/json",
    "https://pypi.tuna.tsinghua.edu.cn/pypi/%s/json",
)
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


def load_snapshot(path=DEFAULT_SNAPSHOT):
    if not os.path.isfile(path):
        return {"schema": "stack-snapshot-1", "updated_at": None, "entries": {}}
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            doc = json.load(fh)
        if isinstance(doc, dict) and isinstance(doc.get("entries"), dict):
            return doc
    except Exception:
        pass
    return {"schema": "stack-snapshot-1", "updated_at": None, "entries": {}}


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


def _fetch_pypi_with_fallback(pkg, china_mirror=True):
    urls = list(reversed(PYPI_MIRRORS)) if china_mirror else list(PYPI_MIRRORS)
    last_err = ""
    for tmpl in urls:
        api_url = tmpl % pkg
        st, body, hdr, _el, err = DS.http_get(api_url, timeout=15)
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
                last_err = str(exc)
        else:
            last_err = err or ("HTTP %s" % st)
    return None, last_err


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


def _refresh_one_item(item, china_mirror=True):
    """对单条 catalog 项执行网络核验；闭源项不强爬，返回实时检索提示。"""
    iid = item["id"]
    if item.get("ecosystem") == "domestic_closed":
        return iid, None, "闭源国内平台：请用 anysearch/WebSearch 执行 `%s` 后走 `stack_sync.py record`" % item.get("verify_query", "")

    signals = {}
    errors = []
    days_candidates = []
    archived = False
    source_url = item.get("official_url") or ""
    retrieved_at = None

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
        return iid, None, "通道受阻（保留原快照）：%s" % "；".join(errors or ["无可用开源接口"])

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
    return iid, entry, None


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
    ok("catalog loads >= 7 slots", len(slots) >= 7)
    ok("catalog has >= 18 items", len(all_its) >= 18)
    ids = [it["id"] for _, _, it in all_its]
    ok("item ids unique", len(ids) == len(set(ids)))
    ok("includes domestic portals (dingtalk/feishu/wecom)",
       {"dingtalk-ai", "feishu-ai", "wecom-ai"}.issubset(set(ids)))
    ok("includes xinchuang all-in-one & ragflow & fastgpt",
       {"xinchuang-all-in-one", "ragflow", "fastgpt"}.issubset(set(ids)))
    ok("activity classification rules",
       classify_activity(True, 5) == "risk_archived"
       and classify_activity(False, 30) == "active"
       and classify_activity(False, 120) == "slowing"
       and classify_activity(False, 240) == "stale_upstream")
    ok("freshness TTL check",
       entry_freshness({"retrieved_at": "2026-12-20T00:00:00Z"}, 14, "2026-12-27")[0] == "fresh"
       and entry_freshness({"retrieved_at": "2026-11-01T00:00:00Z"}, 14, "2026-12-27")[0] == "stale"
       and entry_freshness(None, 14, "2026-12-27")[0] == "unverified")
    # 反向对照：record 缺 URL 必须被出处守卫拒掉
    bad_rec = False
    try:
        DS.require_provenance({"source_url": "not-a-url", "retrieved_at": DS.stamp_now()})
    except DS.ProvenanceError:
        bad_rec = True
    ok("provenance guard rejects invalid URL", bad_rec)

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
    ap.add_argument("--snapshot", default=DEFAULT_SNAPSHOT)
    sub = ap.add_subparsers(dest="cmd")

    p_st = sub.add_parser("status")
    p_st.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))

    p_q = sub.add_parser("query")
    p_q.add_argument("--slot", default="all")
    p_q.add_argument("--ecosystem", default="")
    p_q.add_argument("--as-of", default=time.strftime("%Y-%m-%d"))
    p_q.add_argument("--json", action="store_true")

    p_ref = sub.add_parser("refresh")
    p_ref.add_argument("--slot", default="all")
    p_ref.add_argument("--no-china-mirror", action="store_true")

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
        for _sl, _sm, it in items:
            f, _age = entry_freshness(snap["entries"].get(it["id"]), ttl, ns.as_of)
            counts[f] += 1
        _emit(json.dumps({
            "as_of": ns.as_of, "ttl_days": ttl, "slots": len(cat["slots"]),
            "total_items": len(items), "freshness": counts,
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
        if ns.json:
            _emit(json.dumps({"as_of": ns.as_of, "count": len(out_rows), "items": out_rows},
                             ensure_ascii=False, indent=2))
            return 0
        for r in out_rows:
            act = (r["snapshot"] or {}).get("activity") or "未核验"
            _emit(f"[{r['slot']}] {r['id']} | {r['name']} | {r['ecosystem']} | freshness={r['freshness']} | activity={act}")
            _emit(f"  适用：{r['fit']}")
            if r["freshness"] != "fresh" and r.get("verify_query"):
                _emit(f"  待实时核验：`{r['verify_query']}`")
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
        _emit(f"✔ 已记录 {ns.id}（{entry['retrieved_at']} · {entry['source_url']}）")
        return 0

    if ns.cmd == "refresh":
        items = [it for _, _, it in _all_items(cat, ns.slot)]
        china_mirror = not ns.no_china_mirror
        updated, skipped, failed = 0, 0, 0
        with ThreadPoolExecutor(max_workers=min(6, max(1, len(items)))) as pool:
            futs = [pool.submit(_refresh_one_item, it, china_mirror) for it in items]
            for fut in futs:
                iid, entry, note = fut.result()
                if entry is not None:
                    snap["entries"][iid] = entry
                    updated += 1
                    _emit(f"✔ {iid}: activity={entry['activity']} ({entry['source_url']})")
                elif note and note.startswith("闭源"):
                    skipped += 1
                    _emit(f"· {iid}: {note}")
                else:
                    failed += 1
                    _emit(f"⚠ {iid}: {note}")
        if updated > 0:
            snap["updated_at"] = DS.stamp_now()
            _atomic_write(ns.snapshot, json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
        _emit(f"REFRESH updated={updated} domestic_closed_manual={skipped} failed={failed}")
        return 0
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DS.ProvenanceError as exc:
        DS.write_utf8(sys.stderr, u"✘ 出处守卫拦截：%s\n" % exc)
        sys.exit(DS.EXIT_GUARD)
