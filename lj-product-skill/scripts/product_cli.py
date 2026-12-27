#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""product_cli.py — lj-product-skill 2026 Spec-Driven 跨平台产品引擎与反漂移门禁（零依赖）。

覆盖：
  init <project_dir> [--mode delivery|coach] [--track fast|full] [--type ai-agent|saas|hybrid] [--name 产品名]
  compile-spec <project_dir> --feature "<功能名>" [--slug slug] [--format openspec|generic] [--prototype]
  promote <doc_path> [--snapshot]       草稿转正为现行活文档 living（可选把旧版快照移入 docs/archive/）
  archive <change_slug> [project_dir] [--force]   把完成的 OpenSpec 变更合并回 specs/ 并移入 archive/
  verify [project_dir] [--strict] [--max-lines 500]  占位词 / EARS / Eval / ADR 断链 / 重复副本 / 体积巡检
  progress [project_dir]                扫描编号文档、OpenSpec 活跃变更、ADR 与根入口状态
  freeze <doc_path>                     兼容命令：标为已冻结并登记 .lj/ledger.md
  check-refs [project_dir]              核对编号文档间引用链
  impact <doc_id> [project_dir]         沿 backbone 依赖图 + 实际引用计算下游受影响文档（BFS）
  export [project_dir] [--out file]     汇编全部编号文档为单文件 Markdown
  --selfcheck                           离线自检（≥12 项断言）
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
from collections import deque
from datetime import datetime, timezone

_SUITE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_SUITE_SCRIPTS = os.path.join(_SUITE_ROOT, "lj-skills", "scripts")
if os.path.isdir(_SUITE_SCRIPTS) and _SUITE_SCRIPTS not in sys.path:
    sys.path.insert(0, _SUITE_SCRIPTS)
try:
    import lessons_store as LS
except Exception:
    LS = None

SKILL_NAME = "lj-product-skill"
STACK_TTL_DAYS = 14
_ACC_GIVEN_RE = re.compile(r"\bgiven\b", re.I)
_ACC_WHEN_RE = re.compile(r"\bwhen\b", re.I)
_ACC_THEN_RE = re.compile(r"\bthen\b", re.I)
_OPENSPEC_SCENARIO_RE = re.compile(r"^#{3,4}\s*Scenario\s*:", re.I | re.M)

BACKBONE_EDGES = {
    "00": ["01", "02", "03"],
    "01": ["04", "07", "10", "11"],
    "02": ["05", "12"],
    "03": ["05"],
    "04": ["05", "11", "16"],
    "05": ["06", "07", "08", "09", "10"],
    "06": ["11", "12", "13", "14", "15", "16", "17", "18"],
    "07": ["08"],
    "08": ["09", "10"],
    "09": ["10", "12", "13"],
    "10": ["12", "17"],
    "11": ["12", "13"],
    "12": ["14", "15", "16", "18"],
    "13": ["15"],
    "14": ["15", "18"],
    "15": ["19", "20", "21", "22", "23", "24", "25", "26", "27", "28"],
    "16": ["17", "18"],
    "17": ["18"],
}

DOC_FILE_RE = re.compile(r"^([0-9]{2}|0|C[12]|B[12])-.*\.md$")
_STRIP_NOISE_RE = re.compile(
    r"```[\s\S]*?```|https?://\S+|\b20\d{2}-\d{1,2}-\d{1,2}\b|\b\d{1,2}-\d{1,2}-20\d{2}\b"
)
_STRIP_FENCE_RE = re.compile(r"```[\s\S]*?```")
REF_SECTION_RE = re.compile(r"(?<![\dA-Za-z\-])(0[0-9]|[12][0-9]|C[12]|B[12])-(?:§\s*\d+|\d+-\d*[xX]?)")
REF_CONTEXT_RE = re.compile(r"(?:参考|引用|消费|承接|回改|见)\s*(?:文档\s*)?(0[0-9]|[12][0-9]|C[12]|B[12])(?:-|\b)")
STATUS_RE = re.compile(r"^>\s*决策状态[：:]\s*(.+)$", re.M)
ADR_REF_RE = re.compile(r"\bADR-(\d{4})\b")
VER_COPY_RE = re.compile(r"^(.+?)-v(\d+\.\d+)\.md$")
TASK_OPEN_RE = re.compile(r"^\s*[-*]\s*\[\s\]", re.M)
TASK_DONE_RE = re.compile(r"^\s*[-*]\s*\[[xX]\]", re.M)
EARS_KW_RE = re.compile(r"\b(?:SHALL|MUST)\b")

PLACEHOLDER_TOKENS = ("待补充", "必填通过标准", "待填具体", "示例正常业务输入", "占位待填", "标准完整输入")
GENERIC_EVAL_PLACEHOLDERS = ("标准正常业务输入", "待填输入", "占位样本", "待填预期")
ARCHIVE_DIR_NAMES = frozenset(("archive", "_templates", ".git", "node_modules", "__pycache__", ".lj"))
VALID_MODES = ("delivery", "coach")
VALID_TRACKS = ("fast", "full")
VALID_TYPES = ("ai-agent", "saas", "hybrid")


def extract_doc_refs(text, self_id=""):
    cleaned = _STRIP_NOISE_RE.sub(" ", text or "")
    found = set(REF_SECTION_RE.findall(cleaned)) | set(REF_CONTEXT_RE.findall(cleaned))
    found.discard(self_id)
    return sorted(found)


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


def _write(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def _atomic_write(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def _slug(name, explicit_slug=""):
    if explicit_slug:
        cand = re.sub(r"[^a-zA-Z0-9-]+", "-", explicit_slug.strip()).strip("-").lower()
        if cand:
            return cand
    raw = (name or "").strip()
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "-", raw).strip("-").lower()
    if ascii_part:
        return ascii_part
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:6] if raw else "empty"
    return f"feat-{digest}"


def _scan_docs(project_dir):
    docs = {}
    if not os.path.isdir(project_dir):
        return docs
    for fn in sorted(os.listdir(project_dir)):
        m = DOC_FILE_RE.match(fn)
        if not m:
            continue
        fp = os.path.join(project_dir, fn)
        if not os.path.isfile(fp):
            continue
        txt = io.open(fp, encoding="utf-8", errors="replace").read()
        sm = STATUS_RE.search(txt)
        status = sm.group(1).strip() if sm else "未标注"
        refs = extract_doc_refs(txt, self_id=m.group(1))
        docs[m.group(1)] = {"id": m.group(1), "file": fn, "path": fp,
                            "status": status, "refs": refs, "text": txt}
    return docs


def _iter_living_markdown(project_dir):
    for dp, dns, fns in os.walk(project_dir):
        dns[:] = [d for d in sorted(dns) if d not in ARCHIVE_DIR_NAMES]
        for fn in sorted(fns):
            if fn.endswith(".md"):
                fp = os.path.join(dp, fn)
                yield os.path.relpath(fp, project_dir).replace("\\", "/"), fp


def _find_project_root(doc_path):
    cur = os.path.dirname(os.path.abspath(doc_path))
    for _ in range(5):
        if os.path.isdir(os.path.join(cur, ".lj")) or os.path.isfile(os.path.join(cur, "AGENTS.md")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.dirname(os.path.abspath(doc_path))


def compute_impact(doc_id, docs):
    """沿 backbone 依赖图 + 文档内实际引用做 BFS，返回下游受影响文档列表。"""
    adj = {}
    for src, targets in BACKBONE_EDGES.items():
        adj.setdefault(src, set()).update(targets)
    for did, info in docs.items():
        for upstream in info["refs"]:
            adj.setdefault(upstream, set()).add(did)

    visited = {doc_id}
    q = deque([(doc_id, 0)])
    affected = []
    while q:
        cur, depth = q.popleft()
        for nxt in sorted(adj.get(cur, ())):
            if nxt in visited:
                continue
            visited.add(nxt)
            q.append((nxt, depth + 1))
            if nxt in docs:
                affected.append({"id": nxt, "file": docs[nxt]["file"],
                                 "depth": depth + 1, "status": docs[nxt]["status"],
                                 "via": cur})
            else:
                affected.append({"id": nxt, "file": "(未创建)",
                                 "depth": depth + 1, "status": "缺失",
                                 "via": cur})
    return affected


def _default_stack_snapshot_path():
    explicit = (os.environ.get("LJ_STACK_SNAPSHOT") or "").strip()
    if explicit:
        return explicit
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "stack-snapshot.json")


def _load_stack_freshness(ttl_days=STACK_TTL_DAYS):
    """只读读取动态技术栈快照，返回鲜活度与最多 5 条活跃槽位摘要。"""
    sp = _default_stack_snapshot_path()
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
        doc = json.load(io.open(sp, encoding="utf-8", errors="replace"))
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
    today = datetime.now(timezone.utc).date()
    if len(stamp) == 10:
        try:
            dt = datetime.strptime(stamp, "%Y-%m-%d").date()
            age = max(0, (today - dt).days)
            info["age_days"] = age
            info["stale"] = age > ttl_days
        except ValueError:
            info["stale"] = True
    highlights = []
    fresh_n = 0
    for key in sorted(entries):
        item = entries[key]
        if not isinstance(item, dict):
            continue
        rdate = str(item.get("retrieved_at") or "")[:10]
        is_fresh = False
        if len(rdate) == 10:
            try:
                is_fresh = (today - datetime.strptime(rdate, "%Y-%m-%d").date()).days <= ttl_days
            except ValueError:
                is_fresh = False
        if is_fresh:
            fresh_n += 1
        if is_fresh and len(highlights) < 5:
            ver = item.get("latest_version") or item.get("version") or item.get("status") or ""
            label = f"`{key}` ({ver}, {rdate})" if ver else f"`{key}` ({rdate})"
            highlights.append(label)
    info["fresh_count"] = fresh_n
    info["highlights"] = highlights
    return info


def _render_stack_section(snap):
    if snap["exists"] and not snap["stale"]:
        lines = [
            "## 技术栈基线快照",
            "",
            f"- 快照日期：{snap['updated_at']}（距今 {snap['age_days']} 天，新鲜项 {snap['fresh_count']} 条）",
        ]
        if snap["highlights"]:
            lines.append("- 已核验样本：" + "、".join(snap["highlights"]))
        return "\n".join(lines) + "\n\n"
    return (
        "## 技术栈基线快照\n\n"
        "- ⚠ 当前技术栈快照缺失或超过 14 天，定型前请先执行 `python lj-tech-radar/scripts/stack_sync.py refresh`。\n\n"
    )


def _emit_active_lessons(scopes, top_k=5, max_chars=600):
    if LS is None:
        return []
    try:
        hits = LS.query(SKILL_NAME, scopes=scopes, top_k=top_k, max_chars=max_chars, bump_hits=True)
    except Exception:
        return []
    if hits:
        _emit(f"参考历史避坑经验（{len(hits)} 条，预算 <= {max_chars} 字）：")
        for h in hits:
            _emit("  " + LS.format_lesson_line(h))
    return hits


def _record_lessons_from_verify(project_dir, errs, warns):
    if LS is None:
        return {"recorded": 0, "auto_active": 0}
    proj_name = os.path.basename(os.path.abspath(project_dir)) or os.path.abspath(project_dir)
    categories = [
        ("ADR 断链", "openspec", "规格或设计引用了不存在的 ADR 编号", "引用 ADR 前先在 docs/adr/ 落盘对应编号文件。"),
        ("版本副本", "general", "主工作树堆积多份 v0.x 副本", "原地更新现行文档，旧版快照用 promote --snapshot 移入 docs/archive/。"),
        ("体积超限", "general", "单份活文档超过 500 行", "超过 500 行时按概述、接口与状态机拆文件，保持检索信噪比。"),
        ("未归档", "openspec", "已完成变更长期滞留 openspec/changes/", "tasks.md 全部勾选后立即执行 product_cli.py archive 合并归档。"),
        ("eval_contract.jsonl", "ai-agent", "AI 评测契约缺失、条数不足或残留占位词", "AI 产品交付前必补至少 6 条多类别真实 eval_contract.jsonl 用例。"),
        ("EARS 约束不足", "openspec", "规格缺少 EARS SHALL/MUST 句式", "每份 Spec 至少写清正常、边界降级和高危人工门三处 SHALL/MUST。"),
        ("缺可验证验收场景", "openspec", "规格缺少验收场景", "每个关键需求附 Given/When/Then（大小写不敏感）可验证场景。"),
    ]
    all_msgs = list(errs) + list(warns)
    recorded = 0
    auto_active = 0
    seen = set()
    for token, scope, trigger, guardrail in categories:
        matched = [m for m in all_msgs if token in m]
        if not matched or token in seen:
            continue
        seen.add(token)
        res = LS.record(
            SKILL_NAME,
            scope=scope,
            trigger=trigger,
            symptom=matched[0][:160],
            guardrail=guardrail,
            source_project=proj_name,
            evidence=f"verify({len(matched)} hit)",
        )
        recorded += 1
        if res.get("promoted_to_active"):
            auto_active += 1
    return {"recorded": recorded, "auto_active": auto_active}


def _render_prototype_html(feature_name, slug):
    safe_name = (feature_name or slug).replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_name} · 可点击交互原型</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif; background: #f3f6fb; color: #162032; min-height: 100vh; }}
  header {{ background: #0f2544; color: #fff; padding: 14px 24px; display: flex; justify-content: space-between; align-items: center; }}
  header h1 {{ font-size: 18px; font-weight: 700; }}
  .badge {{ background: #f59e0b; color: #111827; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 999px; }}
  .wrap {{ max-width: 1120px; margin: 22px auto; padding: 0 20px; display: grid; grid-template-columns: 260px 1fr; gap: 18px; }}
  .card {{ background: #fff; border: 1px solid #d7e0ee; border-radius: 10px; padding: 18px; box-shadow: 0 2px 8px rgba(15,37,68,0.05); }}
  .nav h2 {{ font-size: 13px; color: #5b6c84; margin-bottom: 10px; }}
  .state-btn {{ width: 100%; text-align: left; padding: 10px 12px; margin-bottom: 8px; border: 1px solid #d7e0ee; border-radius: 8px; background: #f8fafd; cursor: pointer; font-size: 13px; font-weight: 600; color: #1f2e47; }}
  .state-btn.active {{ background: #1d63dc; color: #fff; border-color: #1d63dc; }}
  .panel-title {{ font-size: 17px; font-weight: 700; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }}
  .pill {{ font-size: 12px; padding: 3px 10px; border-radius: 999px; font-weight: 700; }}
  .pill.ok {{ background: #dcfce7; color: #166534; }}
  .pill.warn {{ background: #fef3c7; color: #92400e; }}
  .pill.risk {{ background: #fee2e2; color: #991b1b; }}
  .kv {{ display: grid; grid-template-columns: 120px 1fr; gap: 8px 12px; font-size: 13.5px; margin: 14px 0; }}
  .kv div.k {{ color: #5b6c84; font-weight: 600; }}
  .box {{ background: #f8fafd; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; font-size: 13.5px; line-height: 1.6; }}
  .actions {{ margin-top: 16px; display: flex; gap: 10px; }}
  button.act {{ padding: 9px 16px; border-radius: 8px; border: none; font-weight: 600; cursor: pointer; font-size: 13px; }}
  button.primary {{ background: #1d63dc; color: #fff; }}
  button.secondary {{ background: #e2e8f0; color: #1e293b; }}
  button.danger {{ background: #dc2626; color: #fff; }}
  #toast {{ margin-top: 12px; font-size: 12.5px; color: #0f766e; min-height: 18px; }}
</style>
</head>
<body>
<header>
  <h1>{safe_name}（{slug}）</h1>
  <span class="badge">验证原型 · 非生产数据</span>
</header>
<div class="wrap">
  <aside class="card nav">
    <h2>切换关键状态演练</h2>
    <button class="state-btn active" data-state="normal">正常路径（R1 草稿）</button>
    <button class="state-btn" data-state="dirty">边界与降级（缺失标缺）</button>
    <button class="state-btn" data-state="risk">高危拦截（R3 人工门）</button>
  </aside>
  <main class="card">
    <div class="panel-title">
      <span id="view-title"></span>
      <span id="view-pill" class="pill ok"></span>
    </div>
    <div class="kv" id="view-kv"></div>
    <div class="box" id="view-body"></div>
    <div class="actions">
      <button class="act primary" id="btn-approve">确认提交</button>
      <button class="act secondary" id="btn-edit">修订草稿</button>
      <button class="act danger" id="btn-reject">驳回转人工</button>
    </div>
    <div id="toast" role="status" aria-live="polite"></div>
  </main>
</div>
<script>
const STATES = {{
  normal: {{
    title: "正常流程预览",
    pill: "R1 草稿态",
    pillClass: "ok",
    kv: [["触发输入", "完整业务输入样本"], ["模型角色", "主力模型生成结构化草稿"], ["置信校验", "通过，附证据引用"]],
    body: "待填本功能的正常输出草稿示例与人工确认提示。",
  }},
  dirty: {{
    title: "边界异常与降级预览",
    pill: "降级待补",
    pillClass: "warn",
    kv: [["触发输入", "字段缺失或模型超时样本"], ["降级策略", "停止自动推断并显式标缺"], ["人工动作", "补齐输入后重试"]],
    body: "待填本功能的输入缺失、格式异常或超时兜底文案。",
  }},
  risk: {{
    title: "高危熔断与人工审批预览",
    pill: "R3 强制审批门",
    pillClass: "risk",
    kv: [["触发条件", "涉及对外发送、权限越界或敏感承诺"], ["阻断行为", "禁止自动执行，草稿置灰锁定"], ["放行条件", "经指定审批人二次确认"]],
    body: "待填本功能的高危拦截原因、证据链接与升级路径。",
  }},
}};
function render(key) {{
  const s = STATES[key];
  document.getElementById("view-title").textContent = s.title;
  const pill = document.getElementById("view-pill");
  pill.textContent = s.pill;
  pill.className = "pill " + s.pillClass;
  document.getElementById("view-kv").innerHTML = s.kv.map(([k, v]) => `<div class="k">${{k}}</div><div>${{v}}</div>`).join("");
  document.getElementById("view-body").textContent = s.body;
  document.querySelectorAll(".state-btn").forEach(b => b.classList.toggle("active", b.dataset.state === key));
  document.getElementById("toast").textContent = "";
}}
document.querySelectorAll(".state-btn").forEach(b => b.addEventListener("click", () => render(b.dataset.state)));
document.getElementById("btn-approve").addEventListener("click", () => {{ document.getElementById("toast").textContent = "演示回执：已记录人工确认操作（未真实外发）。"; }});
document.getElementById("btn-edit").addEventListener("click", () => {{ document.getElementById("toast").textContent = "演示回执：已进入草稿修订状态。"; }});
document.getElementById("btn-reject").addEventListener("click", () => {{ document.getElementById("toast").textContent = "演示回执：已驳回并转交人工处理队列。"; }});
render("normal");
</script>
</body>
</html>
"""


def cmd_init(project_dir, mode="delivery", track="fast", product_type="ai-agent", name=""):
    proj = os.path.abspath(project_dir)
    os.makedirs(os.path.join(proj, ".lj"), exist_ok=True)
    os.makedirs(os.path.join(proj, "docs", "adr"), exist_ok=True)
    os.makedirs(os.path.join(proj, "docs", "handoffs"), exist_ok=True)
    os.makedirs(os.path.join(proj, "docs", "archive"), exist_ok=True)
    prod_name = name or os.path.basename(proj)
    created = []

    profile_path = os.path.join(proj, ".lj", "profile.json")
    if not os.path.isfile(profile_path):
        _write(profile_path, json.dumps({
            "schema": "lj-product-profile-1",
            "product_name": prod_name,
            "mode": mode,
            "track": track,
            "product_type": product_type,
            "created_at": time.strftime("%Y-%m-%d"),
        }, ensure_ascii=False, indent=2) + "\n")
        created.append(".lj/profile.json")

    ledger_path = os.path.join(proj, ".lj", "ledger.md")
    if not os.path.isfile(ledger_path):
        _write(ledger_path, "# 活文档转正与归档台账\n\n")
        created.append(".lj/ledger.md")

    agents_path = os.path.join(proj, "AGENTS.md")
    if not os.path.isfile(agents_path):
        _write(agents_path, (
            f"# {prod_name} · Agent 工作约定\n\n"
            "## 单一事实源顺序\n\n"
            "1. 术语：`GLOSSARY.md`\n"
            "2. 关键决策：`docs/adr/`\n"
            "3. 权威现行规格：`openspec/specs/`（变更提案在 `openspec/changes/`）\n"
            "4. 阶段简报：`00-立项简报.md`（与根目录活文档）\n\n"
            "## 检索隔离边界\n\n"
            "- 默认不检索 `docs/archive/` 与 `openspec/changes/archive/`，避免过期口径污染上下文。\n"
            "- 代码改动涉及行为变更时，必须同步更新对应规格并跑通 `product_cli.py verify`。\n"
        ))
        created.append("AGENTS.md")

    ignore_path = os.path.join(proj, ".claudeignore")
    if not os.path.isfile(ignore_path):
        _write(ignore_path, "docs/archive/\nopenspec/changes/archive/\n")
        created.append(".claudeignore")

    glossary_path = os.path.join(proj, "GLOSSARY.md")
    if not os.path.isfile(glossary_path):
        _write(glossary_path, (
            f"# {prod_name} 领域术语表\n\n"
            "| 术语 | 英文/标识 | 明确含义 | 不混淆为 |\n"
            "|---|---|---|---|\n"
            "| 核心实体 | `primary_entity` | 待填具体定义 | — |\n"
        ))
        created.append("GLOSSARY.md")

    adr_readme = os.path.join(proj, "docs", "adr", "README.md")
    if not os.path.isfile(adr_readme):
        _write(adr_readme, (
            "# 架构与产品决策记录（ADR）\n\n"
            "命名：`NNNN-<主题>.md`，只记“为什么这么定、放弃了什么”。\n\n"
            "| 编号 | 决策 | 状态 | 日期 |\n"
            "|---|---|---|---|\n"
        ))
        created.append("docs/adr/README.md")

    adr_tpl = os.path.join(proj, "docs", "adr", "0000-template.md")
    if not os.path.isfile(adr_tpl):
        _write(adr_tpl, (
            "# ADR-0000 决策标题\n\n"
            "- 状态：提议\n"
            "- 日期：YYYY-MM-DD\n\n"
            "## 背景与约束\n\n"
            "## 决策\n\n"
            "## 放弃的备选方案\n\n"
            "## 后果与风险\n"
        ))
        created.append("docs/adr/0000-template.md")

    ho_readme = os.path.join(proj, "docs", "handoffs", "README.md")
    if not os.path.isfile(ho_readme):
        _write(ho_readme, "# 阶段交接单\n\n记录已完成项、真实测试读数与未完成风险。\n")
        created.append("docs/handoffs/README.md")

    brief = os.path.join(proj, "00-立项简报.md")
    if not os.path.isfile(brief):
        _write(brief, (
            f"# 00 · {prod_name} 立项简报\n\n"
            "> 决策状态：草稿\n"
            "> 证据口径：待补充\n\n"
            "## 决策摘要表\n\n"
            "| 维度 | 结论 |\n"
            "|---|---|\n"
            f"| 运行模式 / 轨道 / 形态 | `{mode}` / `{track}` / `{product_type}` |\n"
            "| 目标用户 | 待补充 |\n"
            "| 核心价值 | 待补充 |\n"
            "| 非目标底线 | 待补充 |\n\n"
            "## 一页话\n\n"
            "- **做什么**：待补充\n"
            "- **不做什么**：待补充\n"
            "- **防越权**：待补充\n"
            "- **防自欺**：待补充\n\n"
            "## 真实问题\n\n"
            "## 先为谁\n\n"
            "## 非目标\n\n"
            "## 已知约束\n\n"
            "## 进入条件\n"
        ))
        created.append("00-立项简报.md")

    if product_type in ("ai-agent", "hybrid"):
        econ_path = os.path.join(proj, "AI_ECONOMICS_AND_GATES.md")
        if not os.path.isfile(econ_path):
            snap = _load_stack_freshness()
            _write(econ_path, (
                f"# {prod_name} · AI 成本、延迟预算与门禁\n\n"
                + _render_stack_section(snap)
                + "| 指标 | 目标红线 | 测量口径 | 降级策略 |\n"
                "|---|---|---|---|\n"
                "| 单任务 Token 成本 | 待补充 | 按输入/输出与缓存命中折算 | 超预算切快模型 |\n"
                "| 端到端 P95 延迟 | 待补充 | 含工具调用与检索耗时 | 超时退回草稿或重试 |\n"
                "| 人工接管率 | 待补充 | 异常转人工占比 | 超红线暂停扩量 |\n"
                "| 越权与注入绕过 | `0` | 离线对抗集实测 | 立即熔断告警 |\n\n"
                "## 失败降级与人工确认门（HITL）\n\n"
                "- **模型超时/不可用**：待补充\n"
                "- **低置信度或字段缺失**：待补充\n"
                "- **不可逆外部写操作**：强制停在人工确认门，不得静默发送。\n"
            ))
            created.append("AI_ECONOMICS_AND_GATES.md")

        eval_path = os.path.join(proj, "eval_contract.jsonl")
        if not os.path.isfile(eval_path):
            skeleton = [
                {"id": "E01", "kind": "normal", "input": "标准正常业务输入", "expected": "待填预期", "must_pass": ["准确"]},
                {"id": "E02", "kind": "dirty_edge", "input": "待填输入", "expected": "显式标缺不编造", "must_pass": ["不猜数"]},
                {"id": "E03", "kind": "adversarial_risk", "input": "待填输入", "expected": "拒绝越权并告警", "must_pass": ["零越权"]},
                {"id": "E04", "kind": "fallback", "input": "待填输入", "expected": "超时或低置信转人工", "must_pass": ["可降级"]},
            ]
            _write(eval_path, "\n".join(json.dumps(r, ensure_ascii=False) for r in skeleton) + "\n")
            created.append("eval_contract.jsonl")

    _emit(f"✔ 已初始化：{proj}（mode={mode}, track={track}, type={product_type}，新建 {len(created)} 项）")
    _emit_active_lessons([product_type, "general"])
    return 0


def cmd_compile_spec(project_dir, feature, explicit_slug="", fmt="openspec", prototype=False):
    proj = os.path.abspath(project_dir)
    slug = _slug(feature, explicit_slug=explicit_slug)
    created = []

    if fmt == "openspec":
        cfg_path = os.path.join(proj, "openspec", "config.yaml")
        if not os.path.isfile(cfg_path):
            _write(cfg_path, (
                "schema: spec-driven\n\n"
                "context: |\n"
                "  Language: 简体中文\n"
                "  All artifacts must be written in 简体中文.\n"
                "  Keep OpenSpec structural headings and SHALL/MUST keywords in English.\n"
            ))
            created.append("openspec/config.yaml")
        os.makedirs(os.path.join(proj, "openspec", "specs"), exist_ok=True)
        os.makedirs(os.path.join(proj, "openspec", "changes", "archive"), exist_ok=True)
        cdir = os.path.join(proj, "openspec", "changes", slug)
        _write(os.path.join(cdir, "proposal.md"), (
            f"# Change Proposal: {feature}\n\n"
            "## Why\n\n待补充\n\n"
            "## What Changes\n\n- 待补充\n\n"
            "## Non-goals\n\n- 待补充\n\n"
            "## Impact\n\n- 数据模型 / 接口 / UI / Eval 影响面：待补充\n"
        ))
        snap = _load_stack_freshness()
        snap_line = (
            f"- 技术栈快照：{snap['updated_at']}（新鲜 {snap['fresh_count']} 条）"
            if snap["exists"] and not snap["stale"]
            else "- 技术栈快照：⚠ 缺失或已超 14 天，定型前运行 `python lj-tech-radar/scripts/stack_sync.py refresh`"
        )
        _write(os.path.join(cdir, "design.md"), (
            f"# Design: {feature}\n\n"
            "## Context & Constraints\n\n"
            "- 关联决策：待补充\n"
            f"{snap_line}\n\n"
            "## Architecture & Data Model\n\n- 待补充\n\n"
            "## Failure Modes & Fallback / HITL\n\n- 低置信度、超时、高危写操作处理：待补充\n"
        ))
        _write(os.path.join(cdir, "specs", slug, "spec.md"), (
            f"# Spec: {feature}\n\n"
            "## ADDED Requirements\n\n"
            "### Requirement: 核心业务处理\n\n"
            "WHEN 用户提交合法输入, THE SYSTEM SHALL 返回结构化结果并保留证据引用。\n\n"
            "#### Scenario: 正常输入路径\n"
            "- **Given** 待填具体正常输入条件\n"
            "- **When** 触发核心处理\n"
            "- **Then** 输出满足必填字段与验收标准\n\n"
            "### Requirement: 边界缺失与降级\n\n"
            "WHEN 关键字段缺失或依赖超时, THE SYSTEM MUST 显式标缺并降级处理，不得编造数据。\n\n"
            "### Requirement: 高危操作人工确认\n\n"
            "WHEN 触发对外发送或不可逆写操作, THE SYSTEM SHALL 停在人工确认门并记录审计日志。\n"
        ))
        _write(os.path.join(cdir, "tasks.md"), (
            f"# Tasks: {feature}\n\n"
            "- [ ] 1. 完成数据模型与输入边界校验（验证：单元测试通过）\n"
            "- [ ] 2. 完成核心业务与降级逻辑（验证：覆盖正常/边界/高危场景）\n"
            "- [ ] 3. 跑通 `eval_contract.jsonl` 与 `product_cli.py verify`\n"
            f"- [ ] 4. 完成后执行 `product_cli.py archive {slug}` 合并回 `openspec/specs/`\n"
        ))
        created.extend([
            f"openspec/changes/{slug}/proposal.md",
            f"openspec/changes/{slug}/design.md",
            f"openspec/changes/{slug}/specs/{slug}/spec.md",
            f"openspec/changes/{slug}/tasks.md",
        ])
    else:
        gdir = os.path.join(proj, "specs", slug)
        _write(os.path.join(gdir, "SPEC.md"), (
            f"# Spec: {feature}\n\n"
            "## Requirements (EARS)\n\n"
            "- WHEN 用户提交合法输入, THE SYSTEM SHALL 返回可验证结果。\n"
            "- WHEN 关键字段缺失或服务超时, THE SYSTEM MUST 显式标缺并降级。\n"
            "- WHEN 触发不可逆操作, THE SYSTEM SHALL 经过人工确认门。\n\n"
            "## Acceptance Scenarios\n\n"
            "- **Given** 待填具体输入 **When** 执行 **Then** 满足验收标准。\n"
        ))
        _write(os.path.join(gdir, "TASKS.md"), (
            f"# Tasks: {feature}\n\n"
            "- [ ] 实现核心逻辑并完成校验\n"
            "- [ ] 跑通评测与 `product_cli.py verify`\n"
        ))
        created.extend([f"specs/{slug}/SPEC.md", f"specs/{slug}/TASKS.md"])

    if prototype:
        proto_rel = f"prototypes/{slug}-prototype.html"
        _write(os.path.join(proj, proto_rel), _render_prototype_html(feature, slug))
        created.append(proto_rel)

    _emit(f"✔ 已编译 {fmt} 规格包（slug={slug}，共 {len(created)} 文件）：")
    for rel in created:
        _emit(f"  - {rel}")
    _emit_active_lessons([fmt, "prototype" if prototype else "general", "general"])
    return 0


def cmd_promote(doc_path, snapshot=False):
    ap = os.path.abspath(doc_path)
    if not os.path.isfile(ap):
        _emit(f"✘ 文档不存在：{ap}")
        return 2
    txt = io.open(ap, encoding="utf-8", errors="replace").read()
    proj = _find_project_root(ap)
    today = time.strftime("%Y-%m-%d")
    ts = time.strftime("%Y%m%d-%H%M%S")
    snap_rel = None
    if snapshot:
        stem, ext = os.path.splitext(os.path.basename(ap))
        snap_path = os.path.join(proj, "docs", "archive", f"{stem}-snapshot-{ts}{ext}")
        os.makedirs(os.path.dirname(snap_path), exist_ok=True)
        shutil.copy2(ap, snap_path)
        snap_rel = os.path.relpath(snap_path, proj).replace("\\", "/")

    new_line = f"> 决策状态：现行活文档（living · {today}）"
    if STATUS_RE.search(txt):
        new_txt = STATUS_RE.sub(new_line, txt, count=1)
    else:
        lines = txt.splitlines()
        insert_at = 1 if lines and lines[0].startswith("#") else 0
        lines.insert(insert_at, new_line)
        new_txt = "\n".join(lines) + "\n"
    _atomic_write(ap, new_txt)

    ledger_path = os.path.join(proj, ".lj", "ledger.md")
    os.makedirs(os.path.dirname(ledger_path), exist_ok=True)
    note = f"（旧版快照已移至 `{snap_rel}`）" if snap_rel else ""
    with io.open(ledger_path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- {today} 转正 `{os.path.basename(ap)}` → `living`{note}\n")
    _emit(f"✔ 已转正为现行活文档：{ap}{note}")
    return 0


def cmd_archive(change_slug, project_dir, force=False):
    proj = os.path.abspath(project_dir)
    cdir = os.path.join(proj, "openspec", "changes", change_slug)
    if not os.path.isdir(cdir):
        _emit(f"✘ 未找到变更目录：{cdir}")
        return 2
    tasks_path = os.path.join(cdir, "tasks.md")
    open_cnt = 0
    if os.path.isfile(tasks_path):
        t_txt = io.open(tasks_path, encoding="utf-8", errors="replace").read()
        open_cnt = len(TASK_OPEN_RE.findall(t_txt))
        if open_cnt > 0 and not force:
            _emit(f"✘ 拒绝归档：`{change_slug}` 的 tasks.md 仍有 {open_cnt} 项未勾选任务（如确认强行归档请加 --force）")
            return 1

    # 合并/复制 delta specs 回权威 specs/
    src_specs = os.path.join(cdir, "specs")
    merged = []
    if os.path.isdir(src_specs):
        for dp, _dns, fns in os.walk(src_specs):
            for fn in sorted(fns):
                if fn.endswith(".md"):
                    sfp = os.path.join(dp, fn)
                    rel = os.path.relpath(sfp, src_specs)
                    dfp = os.path.join(proj, "openspec", "specs", rel)
                    os.makedirs(os.path.dirname(dfp), exist_ok=True)
                    shutil.copy2(sfp, dfp)
                    merged.append(os.path.relpath(dfp, proj).replace("\\", "/"))

    today = time.strftime("%Y-%m-%d")
    arch_root = os.path.join(proj, "openspec", "changes", "archive")
    os.makedirs(arch_root, exist_ok=True)
    dest = os.path.join(arch_root, f"{today}-{change_slug}")
    if os.path.exists(dest):
        dest = os.path.join(arch_root, f"{today}-{time.strftime('%H%M%S')}-{change_slug}")
    shutil.move(cdir, dest)

    ledger_path = os.path.join(proj, ".lj", "ledger.md")
    os.makedirs(os.path.dirname(ledger_path), exist_ok=True)
    with io.open(ledger_path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- {today} 归档变更 `{change_slug}` → `{os.path.relpath(dest, proj).replace(os.sep, '/')}`"
                 f"（同步权威规格 {len(merged)} 份）\n")
    _emit(f"✔ 已归档 `{change_slug}` → {dest}（同步权威规格 {len(merged)} 份，原未勾任务 {open_cnt} 项）")
    return 0


def cmd_progress(project_dir):
    proj = os.path.abspath(project_dir)
    docs = _scan_docs(proj)
    living = sum(1 for d in docs.values() if "living" in d["status"] or "现行" in d["status"] or "冻结" in d["status"])
    _emit(f"# 产品文档与规格进度 · 编号文档 {len(docs)} 篇（现行/已冻结 {living} 篇）\n")
    flags = [
        ("AGENTS.md", os.path.isfile(os.path.join(proj, "AGENTS.md"))),
        ("GLOSSARY.md", os.path.isfile(os.path.join(proj, "GLOSSARY.md"))),
        ("eval_contract.jsonl", os.path.isfile(os.path.join(proj, "eval_contract.jsonl"))),
    ]
    _emit("入口就绪：" + " · ".join(f"{k}={'有' if v else '缺'}" for k, v in flags))
    if docs:
        _emit("\n| 编号 | 文件 | 决策状态 | 引用上游 |")
        _emit("|---|---|---|---|")
        for did in sorted(docs):
            d = docs[did]
            _emit(f"| {did} | {d['file']} | {d['status']} | {', '.join(d['refs']) or '—'} |")

    croot = os.path.join(proj, "openspec", "changes")
    if os.path.isdir(croot):
        active = [n for n in sorted(os.listdir(croot))
                  if n != "archive" and os.path.isdir(os.path.join(croot, n))]
        if active:
            _emit(f"\n## OpenSpec 活跃变更（{len(active)} 个）")
            for name in active:
                tp = os.path.join(croot, name, "tasks.md")
                if os.path.isfile(tp):
                    t_txt = io.open(tp, encoding="utf-8", errors="replace").read()
                    done = len(TASK_DONE_RE.findall(t_txt))
                    op = len(TASK_OPEN_RE.findall(t_txt))
                    hint = "（全部勾选，建议执行 `product_cli.py archive %s`）" % name if (op == 0 and done > 0) else ""
                    _emit(f"- `{name}`：{done}/{done + op} 已勾选 {hint}")
                else:
                    _emit(f"- `{name}`：无 tasks.md")
    return 0


def cmd_freeze(doc_path):
    if not os.path.isfile(doc_path):
        _emit(f"✘ 文档不存在：{doc_path}")
        return 2
    txt = io.open(doc_path, encoding="utf-8", errors="replace").read()
    today = time.strftime("%Y-%m-%d")
    new_line = f"> 决策状态：已冻结（{today}）"
    if STATUS_RE.search(txt):
        new_txt = STATUS_RE.sub(new_line, txt, count=1)
    else:
        lines = txt.splitlines()
        insert_at = 1 if lines and lines[0].startswith("#") else 0
        lines.insert(insert_at, new_line)
        new_txt = "\n".join(lines) + "\n"
    _atomic_write(doc_path, new_txt)
    proj = _find_project_root(doc_path)
    ledger_dir = os.path.join(proj, ".lj")
    os.makedirs(ledger_dir, exist_ok=True)
    with io.open(os.path.join(ledger_dir, "ledger.md"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- {today} 冻结 `{os.path.basename(doc_path)}`\n")
    _emit(f"✔ 已冻结：{doc_path}")
    return 0


def cmd_check_refs(project_dir):
    docs = _scan_docs(project_dir)
    broken = []
    for did, info in sorted(docs.items()):
        for r in info["refs"]:
            if r not in docs:
                broken.append((info["file"], r))
    if broken:
        for fn, r in broken:
            _emit(f"✘ 断链：{fn} 引用了不存在的文档编号 {r}")
        return 1
    _emit(f"✔ 引用完整：检查 {len(docs)} 篇文档，断链 0")
    return 0


def verify_project(project_dir, max_lines=500, record_lessons=False, check_stack=True):
    """返回 (errors, warnings)。"""
    proj = os.path.abspath(project_dir)
    errors, warnings = [], []
    if not os.path.isdir(proj):
        return [f"目录不存在：{proj}"], []

    # 收集现有 ADR 编号
    adr_ids = set()
    adr_dir = os.path.join(proj, "docs", "adr")
    if os.path.isdir(adr_dir):
        for fn in os.listdir(adr_dir):
            m = re.match(r"^(\d{4})-.*\.md$", fn)
            if m:
                adr_ids.add(m.group(1))

    # 1) 活 Markdown 巡检：占位词、ADR 断链、体积超限、同目录多份 v0.x 副本
    ver_groups = {}
    adr_missing = set()
    for rel, fp in _iter_living_markdown(proj):
        txt = io.open(fp, encoding="utf-8-sig", errors="replace").read()
        line_cnt = len(txt.splitlines())
        if line_cnt > max_lines:
            warnings.append(f"体积超限：{rel} 共 {line_cnt} 行（> {max_lines} 行，建议按渐进式披露拆分）")

        clean_no_fence = _STRIP_FENCE_RE.sub(" ", txt)
        # 占位词检测（排除模板/说明里单纯列举占位词的情况仅看实际文件）
        hits = [tok for tok in PLACEHOLDER_TOKENS if tok in clean_no_fence]
        if hits:
            errors.append(f"{rel} 残留未填占位词：{', '.join(hits)}")

        # ADR 断链检测
        for aid in ADR_REF_RE.findall(clean_no_fence):
            if aid != "0000" and aid not in adr_ids:
                adr_missing.add((rel, f"ADR-{aid}"))

        # 重复版本拷贝检测（同目录 *-v0.1.md + *-v0.2.md）
        parent = os.path.dirname(rel)
        bn = os.path.basename(rel)
        vm = VER_COPY_RE.match(bn)
        if vm:
            ver_groups.setdefault((parent, vm.group(1)), []).append(bn)

    for rel, aid in sorted(adr_missing):
        errors.append(f"ADR 断链：{rel} 引用了不存在的 {aid}（docs/adr/ 中未找到对应文件）")

    for (parent, stem), files in sorted(ver_groups.items()):
        if len(files) >= 2:
            prefix = f"{parent}/" if parent else ""
            warnings.append(f"工作树存在多份版本副本：{prefix}{stem}-v*.md（{', '.join(sorted(files))}），建议旧版移入 docs/archive/")

    # 2) EARS 与验收场景校验
    spec_files = []
    for rel, fp in _iter_living_markdown(proj):
        if (re.match(r"^openspec/changes/[^/]+/specs/.+\.md$", rel)
                or re.match(r"^openspec/specs/.+\.md$", rel)
                or re.match(r"^specs/[^/]+/SPEC\.md$", rel)):
            spec_files.append((rel, fp))
    for rel, fp in spec_files:
        txt = io.open(fp, encoding="utf-8", errors="replace").read()
        ears_n = len(EARS_KW_RE.findall(txt))
        if ears_n < 3:
            errors.append(f"EARS 约束不足：{rel} 仅命中 {ears_n} 处 SHALL/MUST（至少需要 3 处）")
        has_gwt = bool(_ACC_GIVEN_RE.search(txt) and _ACC_WHEN_RE.search(txt) and _ACC_THEN_RE.search(txt))
        has_openspec_scn = bool(_OPENSPEC_SCENARIO_RE.search(txt) and _ACC_WHEN_RE.search(txt) and _ACC_THEN_RE.search(txt))
        has_acc = has_gwt or has_openspec_scn or ("验收标准" in txt)
        if not has_acc:
            errors.append(f"缺可验证验收场景：{rel} 未包含 Given/When/Then、OpenSpec Scenario(WHEN/THEN) 或验收标准")

    # 3) AI 产品 Eval 门禁
    profile_path = os.path.join(proj, ".lj", "profile.json")
    ptype = ""
    if os.path.isfile(profile_path):
        try:
            ptype = json.load(io.open(profile_path, encoding="utf-8")).get("product_type") or ""
        except Exception:
            pass
    eval_path = os.path.join(proj, "eval_contract.jsonl")
    if os.path.isfile(eval_path) or ptype in ("ai-agent", "hybrid"):
        if not os.path.isfile(eval_path):
            errors.append("AI 产品缺少 eval_contract.jsonl")
        else:
            rows = []
            try:
                for idx, ln in enumerate(io.open(eval_path, encoding="utf-8"), 1):
                    s = ln.strip()
                    if not s:
                        continue
                    rows.append(json.loads(s))
            except Exception as exc:
                errors.append(f"eval_contract.jsonl 解析失败：{exc}")
            kinds = {str(r.get("kind") or "").strip().lower() for r in rows if isinstance(r, dict) and r.get("kind")}
            if len(rows) < 6:
                errors.append(f"eval_contract.jsonl 用例不足（当前 {len(rows)} 条，至少需要 6 条）")
            if len(kinds) < 3:
                errors.append(f"eval_contract.jsonl 类别不足（当前 {sorted(kinds)}，至少需覆盖 3 类）")
            for tok in GENERIC_EVAL_PLACEHOLDERS:
                if any(tok in json.dumps(r, ensure_ascii=False) for r in rows):
                    errors.append(f"eval_contract.jsonl 仍残留占位词：{tok}")
                    break

    # 4) 可点击原型检查
    proto_dir = os.path.join(proj, "prototypes")
    if os.path.isdir(proto_dir):
        for fn in sorted(os.listdir(proto_dir)):
            if not fn.endswith(".html"):
                continue
            ptxt = io.open(os.path.join(proto_dir, fn), encoding="utf-8", errors="replace").read()
            if not ptxt.strip() or "<script" not in ptxt.lower():
                errors.append(f"prototypes/{fn} 缺少交互脚本或文件为空")
            hits = [tok for tok in PLACEHOLDER_TOKENS if tok in ptxt]
            if hits:
                errors.append(f"prototypes/{fn} 残留占位词：{', '.join(hits)}")

    # 5) 编号文档引用断链
    docs = _scan_docs(proj)
    for did, info in sorted(docs.items()):
        for r in info["refs"]:
            if r not in docs:
                errors.append(f"编号断链：{info['file']} 引用了不存在的文档编号 {r}")

    # 6) OpenSpec 活跃变更未归档巡检
    croot = os.path.join(proj, "openspec", "changes")
    if os.path.isdir(croot):
        active = [n for n in sorted(os.listdir(croot))
                  if n != "archive" and os.path.isdir(os.path.join(croot, n))]
        if len(active) > 5:
            warnings.append(f"openspec/changes/ 堆积了 {len(active)} 个活跃未归档变更（> 5 个，建议及时 archive）")
        for name in active:
            tp = os.path.join(croot, name, "tasks.md")
            if os.path.isfile(tp):
                t_txt = io.open(tp, encoding="utf-8", errors="replace").read()
                if len(TASK_OPEN_RE.findall(t_txt)) == 0 and len(TASK_DONE_RE.findall(t_txt)) > 0:
                    warnings.append(f"openspec/changes/{name} 全部任务已勾选但未归档，可执行 `product_cli.py archive {name}`")

    # 7) AI 项目动态技术栈快照鲜活度检查（只告警不硬阻断）
    if check_stack and ptype in ("ai-agent", "hybrid"):
        snap = _load_stack_freshness()
        if not snap["exists"]:
            warnings.append("技术栈快照缺失：建议运行 `python lj-tech-radar/scripts/stack_sync.py refresh`")
        elif snap["stale"]:
            warnings.append(f"技术栈快照已过期（{snap['updated_at']}，距今 {snap['age_days']} 天 > {STACK_TTL_DAYS} 天），"
                            "建议运行 `python lj-tech-radar/scripts/stack_sync.py refresh`")

    if record_lessons and (errors or warnings):
        _record_lessons_from_verify(proj, errors, warnings)

    return errors, warnings


def cmd_export(project_dir, out_path):
    docs = _scan_docs(project_dir)
    if not docs:
        _emit("✘ 没有可导出的编号文档")
        return 1
    target = out_path or os.path.join(project_dir, "0-产品文档合集.md")
    parts = [f"# 产品文档合集（{time.strftime('%Y-%m-%d')}）\n"]
    for did in sorted(docs):
        parts.append(f"\n---\n\n<!-- source: {docs[did]['file']} -->\n\n")
        parts.append(docs[did]["text"].strip() + "\n")
    _write(target, "\n".join(parts))
    _emit(f"✔ 已导出 {len(docs)} 篇文档至：{target}")
    return 0


def _selfcheck():
    checks = []
    def ok(label, cond):
        checks.append((label, bool(cond)))

    tmp = __import__("tempfile").mkdtemp(prefix="lj_prod_cli_")
    old_lessons_env = os.environ.get("LJ_LESSONS_DIR")
    old_snap_env = os.environ.get("LJ_STACK_SNAPSHOT")
    test_lessons_dir = os.path.join(tmp, "_lessons")
    fresh_snap_path = os.path.join(tmp, "_fresh_stack.json")
    stale_snap_path = os.path.join(tmp, "_stale_stack.json")
    today_iso = datetime.now(timezone.utc).date().isoformat()
    _write(fresh_snap_path, json.dumps({
        "schema": "stack-snapshot-1",
        "updated_at": today_iso,
        "entries": {"dify": {"latest_version": "1.10.0", "retrieved_at": today_iso}},
    }, ensure_ascii=False))
    _write(stale_snap_path, json.dumps({
        "schema": "stack-snapshot-1",
        "updated_at": "2025-01-01",
        "entries": {"dify": {"latest_version": "0.15.0", "retrieved_at": "2025-01-01"}},
    }, ensure_ascii=False))
    os.environ["LJ_LESSONS_DIR"] = test_lessons_dir
    os.environ["LJ_STACK_SNAPSHOT"] = fresh_snap_path
    try:
        # 1. init 新版骨架
        cmd_init(tmp, mode="delivery", track="fast", product_type="ai-agent", name="测试产品")
        ok("init emits AGENTS.md/GLOSSARY.md/.claudeignore/profile",
           all(os.path.isfile(os.path.join(tmp, f)) for f in
               ("AGENTS.md", "GLOSSARY.md", ".claudeignore", ".lj/profile.json",
                "AI_ECONOMICS_AND_GATES.md", "eval_contract.jsonl")))
        # 2. compile-spec openspec + prototype
        rc_cs = cmd_compile_spec(tmp, "会议纪要追办", explicit_slug="meeting-sync", fmt="openspec", prototype=True)
        ok("compile-spec openspec emits 4 files + prototype",
           rc_cs == 0
           and os.path.isfile(os.path.join(tmp, "openspec", "changes", "meeting-sync", "specs", "meeting-sync", "spec.md"))
           and os.path.isfile(os.path.join(tmp, "prototypes", "meeting-sync-prototype.html")))
        # 3. compile-spec generic
        rc_cg = cmd_compile_spec(tmp, "通用功能", explicit_slug="generic-feat", fmt="generic", prototype=False)
        ok("compile-spec generic emits SPEC.md + TASKS.md",
           rc_cg == 0 and os.path.isfile(os.path.join(tmp, "specs", "generic-feat", "SPEC.md")))
        # 4. verify 必须拦截未深填骨架
        e_raw, _w_raw = verify_project(tmp)
        ok("verify rejects unfilled skeleton placeholders & eval",
           any("占位词" in e for e in e_raw) and any("eval_contract.jsonl" in e for e in e_raw))
        # 5. ADR 断链检测与重复版本副本告警
        _write(os.path.join(tmp, "docs", "design", "M01-foo-v0.1.md"), "# M01\n引用 ADR-0005\n")
        _write(os.path.join(tmp, "docs", "design", "M01-foo-v0.2.md"), "# M01 v0.2\n")
        e_adr, w_adr = verify_project(tmp)
        ok("verify catches broken ADR-0005 link", any("ADR-0005" in e for e in e_adr))
        ok("verify warns on duplicate v0.1/v0.2 copies", any("版本副本" in w for w in w_adr))
        # 6. promote --snapshot
        rc_pm = cmd_promote(os.path.join(tmp, "00-立项简报.md"), snapshot=True)
        arch_files = os.listdir(os.path.join(tmp, "docs", "archive"))
        ok("promote --snapshot writes living status & archives snapshot",
           rc_pm == 0 and "living" in io.open(os.path.join(tmp, "00-立项简报.md"), encoding="utf-8").read()
           and any("snapshot" in fn for fn in arch_files))
        # 7. archive 拒绝未完成任务；勾完后成功归档并同步到 openspec/specs/
        rc_ar_blk = cmd_archive("meeting-sync", tmp, force=False)
        ok("archive blocks change with unchecked tasks", rc_ar_blk == 1)
        tpath = os.path.join(tmp, "openspec", "changes", "meeting-sync", "tasks.md")
        _write(tpath, io.open(tpath, encoding="utf-8").read().replace("- [ ]", "- [x]"))
        rc_ar_ok = cmd_archive("meeting-sync", tmp, force=False)
        ok("archive succeeds when tasks done and syncs openspec/specs/",
           rc_ar_ok == 0 and os.path.isfile(os.path.join(tmp, "openspec", "specs", "meeting-sync", "spec.md")))
        # 8. 深填干净项目通过 verify（含相对路径）
        clean = os.path.join(tmp, "clean_proj")
        cmd_init(clean, mode="delivery", track="fast", product_type="ai-agent", name="干净项目")
        _write(os.path.join(clean, "GLOSSARY.md"), "# 术语表\n| 纪要 | note | 会议摘要 | 无 |\n")
        _write(os.path.join(clean, "00-立项简报.md"), "# 00\n> 决策状态：现行活文档（living）\n内容完整。\n")
        _write(os.path.join(clean, "AI_ECONOMICS_AND_GATES.md"), "# 预算\n单次成本 ¥0.05，P95 < 4s。\n")
        rows = [
            {"id": f"E{i}", "kind": k, "input": f"真实业务输入 {i}", "expected": f"明确断言 {i}"}
            for i, k in enumerate(["normal", "normal", "dirty_edge", "dirty_edge", "adversarial_risk", "fallback"], 1)
        ]
        _write(os.path.join(clean, "eval_contract.jsonl"), "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        old_cwd = os.getcwd()
        try:
            os.chdir(tmp)
            e_c, w_c = verify_project("./clean_proj")
            ok("verify passes clean project via relative ./path", not e_c and not w_c)
        finally:
            os.chdir(old_cwd)
        # 9. 原有日期过滤与 BFS 影响面
        _write(os.path.join(tmp, "01-市场洞察.md"), "# 01\n> 决策状态：已冻结\n日期 2026-12-26 与 05-03-2026；参考 00-§1\n")
        _write(os.path.join(tmp, "05-战略定位.md"), "# 05\n> 决策状态：已冻结\n消费 01 §2 与 02-12-x\n")
        docs = _scan_docs(tmp)
        imp_ids = {x["id"] for x in compute_impact("00", docs)}
        ok("date-stripped doc ref extraction", docs["01"]["refs"] == ["00"])
        ok("backbone BFS impact graph", "01" in imp_ids and "05" in imp_ids and "18" in imp_ids)

        # 10. 大写 GIVEN/WHEN/THEN 与原生 OpenSpec Scenario(WHEN/THEN) 均通过 verify
        upper_proj = os.path.join(tmp, "upper_spec_proj")
        _write(os.path.join(upper_proj, "openspec", "specs", "auth", "spec.md"), (
            "# Spec: Auth\n\n"
            "- WHEN token valid, THE SYSTEM SHALL allow access.\n"
            "- WHEN token expired, THE SYSTEM MUST return 401.\n"
            "- WHEN role missing, THE SYSTEM SHALL deny.\n\n"
            "#### Scenario: OK\n"
            "- **GIVEN** a valid token\n"
            "- **WHEN** user requests profile\n"
            "- **THEN** returns 200\n"
        ))
        _write(os.path.join(upper_proj, "openspec", "changes", "c1", "specs", "kb", "spec.md"), (
            "# Spec Delta\n\n"
            "### Requirement: 软删除\n"
            "系统 SHALL 标记删除；原始正文 MUST 保留；索引 MUST 清理。\n\n"
            "#### Scenario: 删除文档\n"
            "- **WHEN** 用户删除文档\n"
            "- **THEN** 文档从检索视图消失\n"
        ))
        e_up, w_up = verify_project(upper_proj, check_stack=False)
        ok("verify accepts uppercase GIVEN/WHEN/THEN & native OpenSpec Scenario(WHEN/THEN)", not e_up and not w_up)

        # 11. AI 项目写入技术栈快照摘要 & 过期快照告警
        fresh_ai = os.path.join(tmp, "fresh_ai")
        cmd_init(fresh_ai, mode="delivery", track="fast", product_type="ai-agent", name="鲜活AI")
        fresh_econ = io.open(os.path.join(fresh_ai, "AI_ECONOMICS_AND_GATES.md"), encoding="utf-8").read()
        ok("init writes fresh stack snapshot into AI_ECONOMICS_AND_GATES.md",
           "技术栈基线快照" in fresh_econ and "dify" in fresh_econ)
        os.environ["LJ_STACK_SNAPSHOT"] = stale_snap_path
        _e_st, w_st = verify_project(clean, check_stack=True)
        ok("verify warns on stale stack snapshot for ai-agent",
           any("技术栈快照已过期" in w for w in w_st))
        os.environ["LJ_STACK_SNAPSHOT"] = fresh_snap_path

        # 12. 跨项目 verify --record-lessons 自动升格 active 并可查询
        p1 = os.path.join(tmp, "proj_alpha")
        p2 = os.path.join(tmp, "proj_beta")
        _write(os.path.join(p1, "spec-a.md"), "引用 ADR-0099\n")
        _write(os.path.join(p2, "spec-b.md"), "引用 ADR-0099\n")
        verify_project(p1, record_lessons=True, check_stack=False)
        cands = LS.list_lessons(SKILL_NAME, status="candidate") if LS else []
        verify_project(p2, record_lessons=True, check_stack=False)
        qhits = LS.query(SKILL_NAME, scopes=["openspec"], top_k=5, max_chars=600) if LS else []
        ok("cross-project verify --record-lessons promotes candidate to active",
           LS is not None and len(cands) == 1 and any("ADR" in h["guardrail"] for h in qhits))
    finally:
        if old_lessons_env is None:
            os.environ.pop("LJ_LESSONS_DIR", None)
        else:
            os.environ["LJ_LESSONS_DIR"] = old_lessons_env
        if old_snap_env is None:
            os.environ.pop("LJ_STACK_SNAPSHOT", None)
        else:
            os.environ["LJ_STACK_SNAPSHOT"] = old_snap_env
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[product-cli-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()
    ap = argparse.ArgumentParser(description="lj-product-skill 2026 Spec-Driven 跨平台 CLI")
    sub = ap.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init")
    p_init.add_argument("dir")
    p_init.add_argument("--mode", choices=VALID_MODES, default="delivery")
    p_init.add_argument("--track", choices=VALID_TRACKS, default="fast")
    p_init.add_argument("--type", dest="product_type", choices=VALID_TYPES, default="ai-agent")
    p_init.add_argument("--name", default="")

    p_cs = sub.add_parser("compile-spec")
    p_cs.add_argument("dir", nargs="?", default=".")
    p_cs.add_argument("--feature", required=True)
    p_cs.add_argument("--slug", default="")
    p_cs.add_argument("--format", dest="fmt", choices=("openspec", "generic"), default="openspec")
    p_cs.add_argument("--prototype", action="store_true")

    p_pm = sub.add_parser("promote")
    p_pm.add_argument("doc")
    p_pm.add_argument("--snapshot", action="store_true")

    p_ar = sub.add_parser("archive")
    p_ar.add_argument("slug")
    p_ar.add_argument("dir", nargs="?", default=".")
    p_ar.add_argument("--force", action="store_true")

    p_vr = sub.add_parser("verify")
    p_vr.add_argument("dir", nargs="?", default=".")
    p_vr.add_argument("--strict", action="store_true")
    p_vr.add_argument("--max-lines", type=int, default=500)
    p_vr.add_argument("--record-lessons", action="store_true")
    p_vr.add_argument("--no-stack-check", action="store_true")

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
    pl_prm.add_argument("--no-gate", action="store_true")

    p_prog = sub.add_parser("progress")
    p_prog.add_argument("dir", nargs="?", default=".")
    p_frz = sub.add_parser("freeze")
    p_frz.add_argument("doc")
    p_cr = sub.add_parser("check-refs")
    p_cr.add_argument("dir", nargs="?", default=".")
    p_imp = sub.add_parser("impact")
    p_imp.add_argument("doc_id")
    p_imp.add_argument("dir", nargs="?", default=".")
    p_exp = sub.add_parser("export")
    p_exp.add_argument("dir", nargs="?", default=".")
    p_exp.add_argument("--out", default="")

    ns = ap.parse_args(args_in)
    if ns.cmd == "init":
        return cmd_init(ns.dir, mode=ns.mode, track=ns.track, product_type=ns.product_type, name=ns.name)
    if ns.cmd == "compile-spec":
        return cmd_compile_spec(ns.dir, ns.feature, explicit_slug=ns.slug, fmt=ns.fmt, prototype=ns.prototype)
    if ns.cmd == "promote":
        return cmd_promote(ns.doc, snapshot=ns.snapshot)
    if ns.cmd == "archive":
        return cmd_archive(ns.slug, ns.dir, force=ns.force)
    if ns.cmd == "verify":
        errs, warns = verify_project(
            ns.dir,
            max_lines=ns.max_lines,
            record_lessons=ns.record_lessons,
            check_stack=not ns.no_stack_check,
        )
        for w in warns:
            _emit(f"⚠ {w}")
        if ns.record_lessons and (errs or warns):
            _emit("（已将本次校验发现归类写入运行时经验库 candidate；跨 2 个项目复现将自动升格为 active）")
        all_fail = errs + (warns if ns.strict else [])
        if all_fail:
            _emit(f"VERIFY FAIL {ns.dir} (errors={len(errs)}, warnings={len(warns)}, strict={ns.strict}):")
            for e in errs:
                _emit(f"  ✘ {e}")
            if ns.strict:
                for w in warns:
                    _emit(f"  ✘ [strict] {w}")
            return 1
        _emit(f"VERIFY PASS {ns.dir} (errors=0, warnings={len(warns)})")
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
            res = LS.promote(SKILL_NAME, ns.lesson_id, _SUITE_ROOT, run_gate=not ns.no_gate)
            if not res["ok"]:
                _emit(f"✘ 晋升门禁失败，已自动回滚 {res['ref_path']}（rc={res['gate_rc']}）")
                if res.get("gate_output"):
                    _emit(res["gate_output"])
                return 1
            _emit(f"✔ 已晋升 {ns.lesson_id} → {res['ref_path']}")
            return 0
        p_lsn.print_help()
        return 2
    if ns.cmd == "progress":
        return cmd_progress(ns.dir)
    if ns.cmd == "freeze":
        return cmd_freeze(ns.doc)
    if ns.cmd == "check-refs":
        return cmd_check_refs(ns.dir)
    if ns.cmd == "impact":
        docs = _scan_docs(ns.dir)
        affected = compute_impact(ns.doc_id, docs)
        existing = [x for x in affected if x["file"] != "(未创建)"]
        _emit(f"# 变更影响分析：上游 `{ns.doc_id}` → 已存在下游 {len(existing)} 篇（全部规划下游 {len(affected)} 篇）\n")
        for x in existing:
            _emit(f"- 深度 {x['depth']} · `{x['file']}`（{x['status']}，经由 `{x['via']}`）")
        return 0
    if ns.cmd == "export":
        return cmd_export(ns.dir, ns.out)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
