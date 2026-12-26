#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data_sources.py — lj-tech-radar 取数入口（定价口径 / 弃护与生命周期读数）

这是什么：两个外部数据源的**可复查取数通道**。radar.json 里 8 条老条目的 evidence 一个 URL 都没有、
判定无法回访，本脚本修的是「下次判定时去哪查、查回来的东西怎么带出处」，不是「替既有结论回填出处」。

  pricing <名字>   litellm `model_prices_and_context_window.json`（GH-33）→ 成本与上下文窗口读数
  eol <产品名>     endoflife.date 公开 JSON API（GH-28）→ 底座依赖的 EOL / 支持周期读数
  selfcheck        防回归：证明「每条输出都带 URL 与访问日期」这条硬约束真的在咬人

四条硬纪律（写代码前先读，越界就是造假）：

  1. **本脚本只读不写。** 它不打开、不改 `radar.json`，一个字都不写。既有 8 条条目的
     `verified_at` 与环位不在本脚本的可及范围内——回填旧条目的 URL 等于用今天的取数冒充旧检索。
  2. **每次输出都对应本次一次真实 HTTPS 取数。** `retrieved_at` 取本次请求返回那一刻的 UTC 时间，
     不是模板里的固定串，也不可缓存复用（SKILL.md 33 行「缓存命中就照抄原 verified_at，
     不许把日期刷成今天」——本脚本反着跑：每次跑都是新取数，所以每次都是新日期）。
  3. **取不到就非零退出，且一个字都不吐判定。** 未命中 / 404 / 限流 / 断网一律 exit 3|4，
     stderr+stdout 明写「未取到数据，不许据此写结论」。宁可少一条，不可编一条。
  4. **许可与口径照调研结论写死，不许拔高。** 两个源都是第三方汇总（litellm 仓 LICENSE 实文：
     `enterprise/` 之外按 MIT；endoflife.date 为 MIT + 公开 API，核实日期见 CORPUS-RESEARCH.md
     2026-10-05 那轮）。成本口径一律「以该 JSON 为准，官方页另核」，**不得宣称等于厂商定价**。

用法：
  python scripts/data_sources.py pricing "deepseek-chat" [--limit 6] [--exact] [--json]
  python scripts/data_sources.py pricing "qwen" --limit 5
  python scripts/data_sources.py eol kubernetes [--cycle 1.30] [--json]
  python scripts/data_sources.py selfcheck [--offline]

退出码：0 取到并全部带出处 / 2 用法错 / 3 名字未命中（源里没有这条，别写结论）/
        4 通道受阻（非 404 的 HTTP 错误、超时、解析失败）/ 5 出处守卫失败（内部错误，宁停不吐）。

编码纪律（这台机器控制台 cp936，gate.py 同口径）：写 stdout/stderr 一律走 write_utf8()
（先 reconfigure("utf-8") 再按字节写）；本脚本正文是中文，请把输出重定向到文件再读，
或直接 `--json` 交给程序消费。
"""

import io
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

# ─────────────────────────────── 源与口径（照 CORPUS-RESEARCH.md 的许可结论）───────────────────────────────

LITELLM_RAW_URL = ("https://raw.githubusercontent.com/BerriAI/litellm/main/"
                   "model_prices_and_context_window.json")
LITELLM_PAGE_URL = ("https://github.com/BerriAI/litellm/blob/main/"
                    "model_prices_and_context_window.json")
LITELLM_LICENSE_NOTE = ("许可：litellm 仓 LICENSE 实文为「enterprise/ 目录按 enterprise/LICENSE，"
                        "其余按 MIT (Copyright (c) 2023 Berri AI)」——本文件属 MIT 范围。"
                        "（许可核实日期 2026-10-05，见 lj-career-skill-workspace/CORPUS-RESEARCH.md GH-33）")

EOL_API_ROOT = "https://endoflife.date/api/%s.json"
EOL_PAGE_ROOT = "https://endoflife.date/%s"
EOL_REPO_PRODUCTS_URL = "https://github.com/endoflife-date/endoflife.date/tree/main/products"
EOL_LICENSE_NOTE = ("许可：endoflife.date 仓 MIT（3,397★，许可核实日期 2026-10-05，"
                    "见 CORPUS-RESEARCH.md GH-28）；公开 JSON API，免认证、无登录墙。")

USER_AGENT = "lj-tech-radar/data-sources (+https://github.com/BerriAI/litellm; +https://endoflife.date)"
HTTP_TIMEOUT = 45

# 每次判定都必须带的两个键——缺一个就 exit 5，不吐输出。
REQUIRED_PROVENANCE = ("source_url", "retrieved_at")

EXIT_OK, EXIT_USAGE, EXIT_MISS, EXIT_CHANNEL, EXIT_GUARD = 0, 2, 3, 4, 5


class ProvenanceError(Exception):
    """输出一条判定却给不出 URL 或访问日期——内部错误，宁停不吐。"""


# ───────────────────────────────────── 基础工具 ─────────────────────────────────────

def write_utf8(stream, text):
    """cp936 控制台上 print 中文直接 UnicodeEncodeError——先 reconfigure，再按字节写。"""
    try:
        stream.reconfigure(encoding="utf-8")
    except Exception:
        pass
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        try:
            buf.write(text.encode("utf-8"))
            buf.flush()
            return
        except Exception:
            pass
    stream.write(text)
    stream.flush()


def out(text):
    write_utf8(sys.stdout, text + u"\n")


def http_get(url, timeout=HTTP_TIMEOUT):
    """真实取数。返回 (status, raw_bytes, header_provenance, elapsed_s, err)。

    任何异常都吞成 err 字符串交回上层——本脚本是通道，不是重试黑洞；
    打不开就照实写「未取到」，绝不用训练记忆补内容。
    """
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
    })
    started = time.time()
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read()
            hdr = {}
            for key in ("ETag", "Etag", "Last-Modified", "Content-Length", "Content-Type", "Date"):
                val = resp.headers.get(key)
                if val and key not in hdr:
                    hdr[key if key != "Etag" else "ETag"] = val
            return resp.status, body, hdr, time.time() - started, None
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except Exception:
            body = b""
        return exc.code, body, {}, time.time() - started, u"HTTP %s" % exc.code
    except urllib.error.URLError as exc:
        return None, b"", {}, time.time() - started, u"URLError: %s" % getattr(exc, "reason", exc)
    except Exception as exc:          # 超时 / 解码 / TLS / 本地网络栈
        return None, b"", {}, time.time() - started, u"%s: %s" % (type(exc).__name__, exc)


def stamp_now():
    """本次取数完成那一刻的 UTC 时间戳——不是「今天」的模板串。"""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def short_sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()[:16]


# ─────────────────────────────── 出处守卫（防回归的那道咬合）───────────────────────────────

def require_provenance(row):
    """每条输出必须自带 source_url + retrieved_at，缺一个就抛。

    注意作用域：这道闸只管**本脚本吐出的每一行读数**，不管 radar.json 里的老条目，
    也不替代 scripts/gate.py（gate.py 的硬纪律 1 明写「不逼模型编 URL」，8 条无 URL 的
    老条目在闸里合法通过）。两者口径不同是有意的：老条目缺 URL 是历史事实，不许回填；
    新取数缺 URL 是当场就不该吐。
    """
    missing = [k for k in REQUIRED_PROVENANCE if not (isinstance(row, dict) and row.get(k))]
    if missing:
        raise ProvenanceError(u"记录缺出处字段 %s（缺即不输出，exit %d）"
                              % (u"、".join(missing), EXIT_GUARD))
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", str(row["retrieved_at"])):
        raise ProvenanceError(u"retrieved_at 不是 ISO 8601 UTC: %r" % (row["retrieved_at"],))
    if not str(row["source_url"]).startswith(("https://", "http://")):
        raise ProvenanceError(u"source_url 不是 URL: %r" % (row["source_url"],))
    return row


def emit_rows(rows, renderer):
    """所有输出的唯一出口：先逐条过守卫，过不了就整体不吐（宁停，不吐半截无出处结论）。"""
    for row in rows:
        require_provenance(row)
    lines = []
    for row in rows:
        lines.extend(renderer(row))
    return lines


def _unwired_renderers(src):
    """静态查「定义了渲染函数却没挂到 emit_rows 上」——那是绕过出处守卫吐判定的唯一途径。

    返回 (全部 render_* 函数名, 未接线的函数名)。selfcheck 用它做正向与反向两类对照。
    """
    names = re.findall(r"^def (render_\w+)", src, re.M)
    unwired = [n for n in names if not re.search(r"emit_rows\([^)]*\b%s\b" % re.escape(n), src)]
    return names, unwired


# ────────────────────────────────── pricing 模式 ──────────────────────────────────

def _num_per_million(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value) * 1_000_000, 6)


COST_FIELD_ORDER = [
    "input_cost_per_token", "output_cost_per_token",
    "cache_read_input_token_cost", "cache_creation_input_token_cost",
    "input_cost_per_second", "output_cost_per_second",
    "input_cost_per_image", "output_cost_per_image", "cost_per_request",
    "input_cost_per_character", "output_cost_per_character",
]


def _cost_fields(entry):
    """把带 cost 字样的数值字段挑出来，先按已知顺序，再补表里其它同型字段。"""
    keys = [k for k in entry if u"cost" in k.lower() and isinstance(entry[k], (int, float))
            and not isinstance(entry[k], bool)]
    ordered = [k for k in COST_FIELD_ORDER if k in keys]
    ordered += sorted(k for k in keys if k not in ordered)
    return ordered


def _match_keys(model, keys, exact, limit):
    """返回 (要输出的键, 总命中数)。模糊匹配会截断，但总数要照实报，别让人以为「只有这几条」。"""
    low = model.lower()
    exact_hits = [k for k in keys if k.lower() == low]
    if exact_hits or exact:
        return exact_hits, len(exact_hits)
    contains = [k for k in keys if low in k.lower()]
    contains.sort(key=lambda k: (len(k), k.lower()))   # 短的更像「正主」，转售前缀往后放
    return contains[:limit], len(contains)


def render_pricing(row):
    lines = [u"[%s]" % row["model_key"]]
    ent = row["entry"]
    if ent.get("litellm_provider"):
        lines.append(u"    provider / mode：%s / %s"
                     % (ent.get("litellm_provider"), ent.get("mode") or u"—"))
    if not row["cost_lines"]:
        lines.append(u"    成本：该条目里没有数值型 cost 字段（不猜价，见源文件）")
    for label, value in row["cost_lines"]:
        lines.append(u"    %s：%s" % (label, value))
    if row["context"]:
        lines.append(u"    上下文窗口：%s" % row["context"])
    if ent.get("deprecation_date"):
        lines.append(u"    表内 deprecation_date：%s（源里带的弃用日，按上面取数日期回访核对）"
                     % ent.get("deprecation_date"))
    if ent.get("source"):
        lines.append(u"    上游出处（litellm 表里标的官方页，另核时先看这条）：%s" % ent.get("source"))
    lines.append(u"    取数出处：%s" % row["source_url"])
    lines.append(u"    取数访问日期：%s（HTTP %s，%d B，blob ETag/SHA %s）"
                 % (row["retrieved_at"], row["http_status"], row["bytes"], row["pin"]))
    return lines


def mode_pricing(argv):
    model, limit, exact, as_json, only = _parse_common(argv, default_limit=6)
    if not model:
        out(u"✘ pricing 需要一个模型/服务名。%s" % USAGE)
        return EXIT_USAGE

    status, body, hdr, elapsed, err = http_get(LITELLM_RAW_URL)
    fetched_at = stamp_now()
    if err or status != 200 or not body:
        out(u"✘ 未取到数据：litellm 定价表 HTTP %s（%s），耗时 %.2fs" % (status, err or u"空响应", elapsed))
        out(u"    请求：%s" % LITELLM_RAW_URL)
        out(u"    按 SKILL.md「搜索无有效结果」处理：本次不产出成本结论，也不得凭记忆写价格。")
        return EXIT_CHANNEL
    try:
        doc = json.loads(body.decode("utf-8", "replace"))
    except Exception as exc:
        out(u"✘ 定价表取回来了但解析失败：%s" % exc)
        return EXIT_CHANNEL
    if not isinstance(doc, dict):
        out(u"✘ 顶层结构不是对象（当前 %s），源可能已改版——不猜字段，停。" % type(doc).__name__)
        return EXIT_CHANNEL

    keys = [k for k in doc if k != "sample_spec"]
    hits, total_hits = _match_keys(model, keys, exact, limit)
    pin = (hdr.get("ETag") or u"sha256:%s" % short_sha256(body)).strip('"')

    if not hits:
        out(u"✘ 未命中：%r 在该表 %d 个条目里没有匹配键（含转售前缀）。" % (model, len(keys)))
        out(u"    请求：%s → HTTP %s、%d B、访问日期 %s" % (LITELLM_RAW_URL, status, len(body), fetched_at))
        out(u"    这个源只覆盖它收录的模型/服务：未命中 ≠ 该模型不存在，也 ≠ 它免费。")
        out(u"    处理：按 SKILL.md 走官方定价页检索；本次**不产出成本结论**。想放宽匹配就去掉 --exact 或换关键词片段。")
        return EXIT_MISS

    rows = []
    for key in hits:
        ent = doc.get(key) or {}
        cost_lines = []
        for field in _cost_fields(ent)[: (only or 8)]:
            raw = ent[field]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                continue
            per_m = _num_per_million(raw)
            if per_m is None:                       # 非 token 口径（按次/按秒）原值照抄，不折算
                cost_lines.append((field, u"%s（非 per-token 字段，不折百万单位）" % raw))
                continue
            cost_lines.append((field, u"%s USD/token → 折 %s USD/百万（单位换算，价以源为准）"
                               % (raw, per_m)))
        ctx = []
        for f in ("max_input_tokens", "max_output_tokens", "max_tokens"):
            if isinstance(ent.get(f), (int, float)) and not isinstance(ent.get(f), bool):
                ctx.append(u"%s=%d" % (f, ent[f]))
        rows.append({
            "model_key": key,
            "entry": ent,
            "cost_lines": cost_lines,
            "context": u"、".join(ctx) if ctx else u"表内未给",
            "source_url": LITELLM_PAGE_URL,
            "dataset_url": LITELLM_RAW_URL,
            "retrieved_at": fetched_at,
            "http_status": status,
            "bytes": len(body),
            "elapsed_s": round(elapsed, 3),
            "pin": pin[:16],
        })

    trunc = u"（--limit %d 截断，共 %d 条命中，剩下的同口径可复跑）" % (limit, total_hits) \
        if total_hits > len(rows) else u""
    header = [
        u"# 成本与上下文窗口读数 · 查询：%s · 输出 %d 条 / 表内命中 %d 条 / 扫描 %d 个条目键%s"
        % (model, len(rows), total_hits, len(keys), trunc),
        u"# 数据源：litellm model_prices_and_context_window.json（第三方汇总，机器可读）",
        u"# " + LITELLM_LICENSE_NOTE,
        u"# 口径（不得拔高）：以该 JSON 为准，官方页另核。它按 main 分支快照漂、无逐条读数日期，"
        u"可能滞后厂商现价；本读数**不等于厂商定价**，也不构成环位判定。",
        u"# 单位：USD（多为 per token，已折 USD/百万 tokens 便于换算；人民币口径与当日汇率由调用方另计）。",
        u"# 前缀警告：azure_/bedrock_/vertex_ai_/mistral_ai_ 等前缀是**转售价**，不等于厂商直营价。",
        u"# 本次取数：%s → HTTP %s、%d B、blob ETag %s、访问日期 %s（%.2fs）"
        % (LITELLM_RAW_URL, status, len(body), pin[:16], fetched_at, elapsed),
        u"# 提醒：本读数不写 radar.json，也不回填任何既有条目的 verified_at 或环位。",
    ]

    if as_json:
        payload = {
            "mode": "pricing", "query": model, "source": LITELLM_RAW_URL,
            "human_source": LITELLM_PAGE_URL, "retrieved_at": fetched_at,
            "http_status": status, "bytes": len(body), "pin": pin,
            "license_note": LITELLM_LICENSE_NOTE,
            "caveat": u"第三方汇总、可能滞后官方价；以该 JSON 为准、官方页另核；不等于厂商定价。",
            "entries": [{k: v for k, v in r.items() if k != "entry"} for r in rows],
            "prices": {r["model_key"]: {f: r["entry"].get(f) for f in _cost_fields(r["entry"])}
                       for r in rows},
            "context": {r["model_key"]: r["context"] for r in rows},
        }
        require_provenance({"source_url": LITELLM_RAW_URL, "retrieved_at": fetched_at})
        for r in rows:
            require_provenance(r)
        out(json.dumps(payload, ensure_ascii=False, indent=1))
        return EXIT_OK

    out(u"\n".join(header))
    lines = emit_rows(rows, render_pricing)
    out(u"\n".join(lines))
    out(u"→ 回访方式：打开上面「取数出处」URL，比对同一 model key 的字段值；"
        u"访问日期对不上就说明那是另一次取数，别混用。")
    return EXIT_OK


# ─────────────────────────────────── eol 模式 ───────────────────────────────────

def _classify(cycle, as_of_date):
    eol = cycle.get("eol")
    support = cycle.get("support")
    latest = cycle.get("latestReleaseDate")

    def _d(value):
        if isinstance(value, str):
            try:
                return datetime.strptime(value[:10], "%Y-%m-%d").date()
            except ValueError:
                return None
        return None

    eol_d, sup_d = _d(eol), _d(support)
    if eol_d is None:
        status = u"表内未给 EOL 日期（不推断，去看 policy_url/源页）"
    elif eol_d <= as_of_date:
        status = u"已过 EOL（%s）" % eol_d.isoformat()
    elif sup_d is not None and sup_d <= as_of_date:
        status = u"support 已结束、EOL 未到（support %s / eol %s）" % (sup_d.isoformat(), eol_d.isoformat())
    else:
        status = u"仍在支持窗口内（support %s / eol %s）" % (
            sup_d.isoformat() if sup_d else u"—", eol_d.isoformat())
    return status, latest


def render_eol(row):
    lines = [u"[cycle %s]%s" % (row["cycle"], u"（LTS）" if row.get("lts") else u"")]
    lines.append(u"    %s" % row["status"])
    lines.append(u"    release=%s · latest=%s（%s）"
                 % (row.get("releaseDate") or u"—", row.get("latest") or u"—",
                    row.get("latestReleaseDate") or u"—"))
    if row.get("policy_url"):
        lines.append(u"    政策页：%s" % row["policy_url"])
    lines.append(u"    取数出处：%s" % row["source_url"])
    lines.append(u"    取数访问日期：%s（HTTP %s，%d B，ETag %s）"
                 % (row["retrieved_at"], row["http_status"], row["bytes"], row["pin"]))
    return lines


def mode_eol(argv):
    product, limit, exact, as_json, only = _parse_common(argv, default_limit=5)
    if not product:
        out(u"✘ eol 需要产品名（endoflife.date 的 slug，如 kubernetes / postgresql / nodejs）。%s" % USAGE)
        return EXIT_USAGE
    slug = re.sub(r"[^a-z0-9.+-]+", "-", product.strip().lower())
    api_url = EOL_API_ROOT % slug
    status, body, hdr, elapsed, err = http_get(api_url)
    fetched_at = stamp_now()
    page_url = EOL_PAGE_ROOT % slug

    if status == 404:
        out(u"✘ 未命中：%s 不在该源清单里（API %s → HTTP 404、%d B、访问日期 %s）"
            % (product, api_url, len(body), fetched_at))
        out(u"    返回体不是 JSON，是源站的 HTML 404 壳（首行：%s）"
            % (body.decode("utf-8", "replace").strip().splitlines()[:1] or [u"空"])[0][:60])
        out(u"    使用边界（必须写进结论）：该清单收录 ~481 个产品（2026-10-05 那轮实测仓库 products/ 目录数），"
            u"偏「底座依赖」——语言运行时、数据库、OS、K8s 生态。实测 tensorflow / pytorch / cuda "
            u"等 AI 框架不在表内（同样 404）。")
        out(u"    所以：**不在清单 ≠ 已弃维护**。不得据此判 Hold；判 LLM 框架/推理引擎的维护状态"
            u"要走 SKILL.md 的 GitHub release / commit 检索协议。")
        out(u"    人工核对入口：%s ；产品清单：%s" % (page_url, EOL_REPO_PRODUCTS_URL))
        return EXIT_MISS
    if err or status != 200 or not body:
        out(u"✘ 通道受阻：%s → HTTP %s（%s），耗时 %.2fs" % (api_url, status, err or u"空响应", elapsed))
        out(u"    限流或站点故障按 SKILL.md「搜索失败处理」走：本次不产出弃护读数，保留原 verified_at。")
        return EXIT_CHANNEL
    try:
        doc = json.loads(body.decode("utf-8", "replace"))
    except Exception as exc:
        out(u"✘ 返回 200 但不是 JSON（源改版？）：%s" % exc)
        return EXIT_CHANNEL
    if not isinstance(doc, list) or not doc:
        out(u"✘ 返回结构不是周期数组（当前 %s、%d 项）——不猜字段，停。"
            % (type(doc).__name__, len(doc) if isinstance(doc, list) else 0))
        return EXIT_CHANNEL

    pin = (hdr.get("ETag") or u"sha256:%s" % short_sha256(body)).strip('"')
    as_of = datetime.strptime(fetched_at[:10], "%Y-%m-%d").date()
    # --only 0 ＝全给；否则只打最新的 N 个周期（源数组按 cycle 降序排，实测如此）
    want = len(doc) if only == 0 else (only or limit)
    picked = doc if want >= len(doc) else doc[:want]
    rows = []
    for cyc in picked:
        if not isinstance(cyc, dict):
            continue
        status_text, _latest = _classify(cyc, as_of)
        rows.append({
            "cycle": str(cyc.get("cycle")),
            "lts": bool(cyc.get("lts")),
            "releaseDate": cyc.get("releaseDate"),
            "support": cyc.get("support"),
            "eol": cyc.get("eol"),
            "latest": cyc.get("latest"),
            "latestReleaseDate": cyc.get("latestReleaseDate"),
            "url": cyc.get("url"),
            "policy_url": cyc.get("policy_url"),
            "status": status_text,
            "source_url": api_url,
            "page_url": page_url,
            "retrieved_at": fetched_at,
            "http_status": status,
            "bytes": len(body),
            "pin": pin[:16],
        })
    if not rows:
        out(u"✘ 数组里没有可用周期对象——不猜，停。")
        return EXIT_CHANNEL

    eol_count = sum(1 for c in doc if isinstance(c, dict) and _past(c.get("eol"), as_of))
    shown = u"（本次只打最新 %d 个，源里共 %d 个；要看全部加 --only 0）" % (len(rows), len(doc)) \
        if len(rows) < len(doc) else u""
    header = [
        u"# 弃护/生命周期读数 · 产品：%s（slug %s）· 源里共 %d 个周期，其中 %d 个已过 EOL · 输出 %d 个%s"
        % (product, slug, len(doc), eol_count, len(rows), shown),
        u"# 数据源：endoflife.date 公开 JSON API %s" % api_url,
        u"# " + EOL_LICENSE_NOTE,
        u"# 口径：这里给的是**底座依赖的支持/EOL 日历读数**，按取数日 %s 判定；"
        u"它不是环位结论，也不替代 SKILL.md 的搜索验证。" % fetched_at[:10],
        u"# 边界：该源收录 ~481 个产品，偏语言运行时/数据库/OS/K8s 生态；AI 框架多半不在表内，"
        u"未命中一律按「该源覆盖不到」处理，不得当作弃维护证据。",
        u"# 本次取数：%s → HTTP %s、%d B、ETag %s、访问日期 %s（%.2fs）"
        % (api_url, status, len(body), pin[:16], fetched_at, elapsed),
        u"# 人读页面：%s" % page_url,
        u"# 提醒：本读数不写 radar.json，也不回填任何既有条目的 verified_at 或环位。",
    ]

    if as_json:
        payload = {
            "mode": "eol", "product": product, "slug": slug, "api_url": api_url,
            "page_url": page_url, "retrieved_at": fetched_at, "http_status": status,
            "bytes": len(body), "pin": pin, "cycles_total": len(doc),
            "cycles_past_eol": eol_count, "license_note": EOL_LICENSE_NOTE,
            "caveat": u"仅底座依赖日历；不在清单≠弃维护；不构成本身环位判定。",
            "cycles": rows,
        }
        for r in rows:
            require_provenance(r)
        out(json.dumps(payload, ensure_ascii=False, indent=1))
        return EXIT_OK

    out(u"\n".join(header))
    out(u"\n".join(emit_rows(rows, render_eol)))
    out(u"→ 回访方式：同一 URL 再跑一次比对 eol/support 字段；换日期就是换一次取数，"
        u"引用时把访问日期一起带上。")
    return EXIT_OK


def _past(value, as_of):
    if isinstance(value, str):
        try:
            return datetime.strptime(value[:10], "%Y-%m-%d").date() <= as_of
        except ValueError:
            return False
    return False


# ─────────────────────────────── selfcheck：防回归 ───────────────────────────────

def mode_selfcheck(argv):
    """把「每条输出必带 URL + 访问日期」钉成可跑的回归。

    四类断言：
      A 反向对照：人造的缺出处记录必须被守卫拒掉（缺 URL / 缺日期 / 两者都缺 / 日期不是 ISO / URL 不是 URL）。
      B 正向对照：一条完整记录能过。
      C 端到端（非 --offline）：真跑两个源各一次，吐出物逐行验「判定行数 == URL 行数 == 访问日期行数」；
        再拿一个不存在的名字，要求非零退出且不吐任何判定行。
      D 静态审计：本脚本不许出现写 radar.json 的句柄；每个 render_* 都必须挂在 emit_rows 上
        （并用一段绕过守卫的合成渲染器做反向对照，证明这条检查不是空跑）。
    """
    offline = "--offline" in argv
    fails, notes = [], []

    def check(label, ok, detail=u""):
        (notes if ok else fails).append(u"%s %s%s" % (u"✔" if ok else u"✘", label,
                                                      (u"：" + detail) if detail else u""))

    # A 反向对照
    bad_cases = [
        (u"缺 source_url", {"retrieved_at": "2026-10-05T00:00:00Z"}),
        (u"缺 retrieved_at", {"source_url": "https://example.test/x"}),
        (u"两者都缺", {"cycle": "1.0"}),
        (u"日期不是 ISO 8601", {"source_url": "https://example.test/x", "retrieved_at": u"今天"}),
        (u"URL 不是 URL", {"source_url": u"litellm 表", "retrieved_at": "2026-10-05T00:00:00Z"}),
    ]
    for label, rec in bad_cases:
        try:
            require_provenance(rec)
            check(u"守卫拒绝「%s」" % label, False, u"竟然放行了")
        except ProvenanceError:
            check(u"守卫拒绝「%s」" % label, True)
    try:
        emit_rows([{"source_url": u"x", "retrieved_at": stamp_now()}], lambda r: [u"row"])
        check(u"emit_rows 整体拒吐半截无出处输出", False, u"竟然放行了")
    except ProvenanceError:
        check(u"emit_rows 整体拒吐半截无出处输出", True)
    # 正向对照
    try:
        require_provenance({"source_url": LITELLM_RAW_URL, "retrieved_at": stamp_now()})
        check(u"完整记录（URL + ISO 日期）放行", True)
    except ProvenanceError as exc:
        check(u"完整记录（URL + ISO 日期）放行", False, str(exc))

    # 本模块不许碰 radar.json：静态自查——源码里不许出现写 radar.json 的语句
    me = os.path.abspath(__file__)
    src = io.open(me, encoding="utf-8").read()
    writes = [m for m in re.findall(r"(open\(\s*[\"'][^\"']*radar\.json[^)]*\)|"
                                    r"radar\.json[\"']\s*,\s*[\"']w)", src)]
    check(u"本脚本不写 radar.json（静态扫 %d 处写句柄）" % len(writes), not writes,
          u"；".join(writes[:3]))

    # 出口收口：每个 render_* 都必须挂在 emit_rows 上——新加渲染函数却绕过守卫直接 print，
    # 就是「吐出一条没出处的判定」的引入路径，这一条专门拦它。
    renderers, unwired = _unwired_renderers(src)
    check(u"每个渲染函数都走 emit_rows 出口（render_* %d 个，未接线 %d 个）"
          % (len(renderers), len(unwired)),
          bool(renderers) and not unwired, u"；".join(unwired[:3]))
    sneaky, _ = _unwired_renderers(u"def render_foo(row):\n    return [u'[x]']\n")
    check(u"反向对照：绕过 emit_rows 的新渲染函数会被抓到", sneaky == [u"render_foo"],
          u",".join(sneaky))

    if not offline:
        for label, call in (
            (u"pricing 端到端", lambda: mode_pricing([u"deepseek-chat", u"--limit", u"2"])),
            (u"eol 端到端", lambda: mode_eol([u"kubernetes", u"--only", u"2"])),
        ):
            code, text = _capture(call)
            lines = text.splitlines()
            verdicts = [ln for ln in lines if ln.startswith(u"[")]
            urls = [ln for ln in lines if ln.startswith(u"    取数出处：")]
            dates = [ln for ln in lines if ln.startswith(u"    取数访问日期：")]
            check(u"%s：取到判定行（%d 行）" % (label, len(verdicts)),
                  code == EXIT_OK and len(verdicts) >= 1, u"rc=%s" % code)
            check(u"%s：每行判定都带 URL 与访问日期（判定 %d / URL %d / 日期 %d）"
                  % (label, len(verdicts), len(urls), len(dates)),
                  len(verdicts) >= 1
                  and len(urls) == len(dates) == len(verdicts)
                  and all(re.search(r"https?://", ln) for ln in urls)
                  and all(re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", ln) for ln in dates))
        for label, call in (
            (u"pricing 未命中要非零且不吐判定",
             lambda: mode_pricing([u"no-such-model-xyz-9000", u"--exact"])),
            (u"eol 未命中要非零且不吐判定", lambda: mode_eol([u"totally-not-a-product-xyz"])),
        ):
            code, text = _capture(call)
            no_rows = (u"取数出处" not in text) and not any(
                ln.startswith(u"[") for ln in text.splitlines())
            check(label, code in (EXIT_MISS, EXIT_CHANNEL) and no_rows, u"rc=%s" % code)

    for line in notes + fails:
        out(line)
    out(u"selfcheck: %d 项通过 / %d 项失败（%s）" % (len(notes), len(fails),
                                                     u"offline" if offline else u"含真跑"))
    return EXIT_OK if not fails else EXIT_GUARD


def _capture(fn):
    """把模式函数吐的东西接住，逐行验出处——不改运行期行为，只服务回归。"""
    import io as _io
    sink = _io.StringIO()
    real = sys.stdout

    class _Tee(object):
        def write(self, data):
            sink.write(data if isinstance(data, str) else data.decode("utf-8", "replace"))
            return len(data)

        def flush(self):
            pass

        @property
        def buffer(self):
            return None

    try:
        try:
            real.flush()
        except Exception:
            pass
        sys.stdout = _Tee()
        try:
            code = fn()
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        code = EXIT_OK if code is None else code
    finally:
        sys.stdout = real
    return code, sink.getvalue()


# ───────────────────────────────────── 入口 ─────────────────────────────────────

def _parse_common(argv, default_limit):
    """共享参数解析：位置参数是查询名，--limit/--only 控制条数，--json 出机器格式。"""
    pos, limit, exact, as_json, only = [], default_limit, False, False, None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--limit", "--only") and i + 1 < len(argv):
            try:
                value = int(argv[i + 1])
                if a == "--only":
                    only = value
                else:
                    limit = value
            except ValueError:
                pass
            i += 2
            continue
        if a == "--exact":
            exact = True
        elif a == "--json":
            as_json = True
        elif a.startswith("--"):
            pass
        else:
            pos.append(a)
        i += 1
    name = u" ".join(pos).strip()
    return name, limit, exact, as_json, only


USAGE = u"用法: data_sources.py pricing <模型名> [--limit N] [--exact] [--json] | " \
        u"eol <产品名> [--only N] [--json] | selfcheck [--offline]"
MODES = ("pricing", "eol", "selfcheck")


def main():
    argv = sys.argv[1:]
    mode = argv[0] if argv else None
    rest = argv[1:] if argv else []
    if mode in ("--help", "-h"):
        out(USAGE)
        return EXIT_OK
    if mode == "pricing":
        return mode_pricing(rest)
    if mode == "eol":
        return mode_eol(rest)
    if mode == "selfcheck":
        return mode_selfcheck(rest)
    out(USAGE)
    return EXIT_USAGE


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ProvenanceError as exc:
        # 出处守卫失败＝内部错误，绝不吐半截无出处的结论
        write_utf8(sys.stderr, u"✘ 出处守卫拦截：%s\n" % exc)
        sys.exit(EXIT_GUARD)
