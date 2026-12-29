#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""career_cli.py — lj-career-skill 确定性工作台（v2.17.0）。

零外部依赖（仅 Python 标准库；按需复用同目录 print_clean.py、resume_qa.py、retry_scheduler.py
及套件脚本 atoms_query.py / handoff.py）。stdout 强制 UTF-8，跨平台同一条命令。

子命令:
  jd-audit          JD × 简历匹配、强主张落账、时间线与必考破绽扫描
  render-resume     账本门禁驱动的模板 HTML/PDF/Markdown 渲染（支持 compact-1p / deep-2p 嵌套与 --redact 脱敏）
  tailor-resume     单一主档案按目标 JD 自动打分裁剪多视图（JSON / HTML / PDF / Markdown）
  import-handoff    无损导入上游 handoff.json 为待确认主张
  scan-project      Python AST + .gitignore + 测试报告 + git shortlog 工程实证扫描
  benchmark-numbers 2026 面试官数字核查引擎 + 本地真实样本基准参照 + 实时模型成本反算 + 逐数确认单
  render-portfolio  生成 A4 单页作品集卡（--mode card）或深度代表作说明书（--mode dossier）
  render-battlecard 生成考前战前作战卡
  --selfcheck       运行离线自检
"""

import argparse
import ast
import datetime as _dt
import fnmatch
import glob
import hashlib
import html as _html
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILL_DIR = os.path.dirname(_HERE)
_SUITE_DIR = os.path.dirname(_SKILL_DIR)
_SUITE_SCRIPTS = os.path.join(_SUITE_DIR, "lj-skills", "scripts")
for _p in (_HERE, _SUITE_SCRIPTS):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import print_clean

try:
    import resume_qa as _RQA
except Exception:
    _RQA = None

try:
    import retry_scheduler as _RS
except Exception:
    _RS = None

SCHEMA_VERSION_CLAIMS = "2.1"
SKILL_NAME = "lj-career-skill"
VALID_TRACKS = ("ai-product", "ai-solution", "ai-application", "ai-algorithm", "data")
SIDEBAR_TEMPLATES = frozenset(("05-gray-sidebar.html", "13-black-compact-sidebar.html"))
TWOCOL_TEMPLATES = frozenset((
    "08-band-2col-2page.html",
    "14-blue-line-compact-2col-2page.html",
    "16-dense-2col-2page.html",
))

STRONG_VERBS = (
    "主导", "架构", "负责人", "Owner", "0→1", "0到1", "0-1",
    "核心作者", "显著提升", "大幅优化", "搭建了", "第一",
)
QUANT_CLAIM_RE = re.compile(r"(?:提升|降低|缩短|增长|节省|减少|优化|提高)\s*\d+(?:\.\d+)?\s*(?:%|％|倍|ms|s|秒|分钟|小时|万|元)")

DEMO_RESIDUE_TOKENS = (
    "示例科技公司",
    "sample@example.com",
    "188-0000-0000",
    "sample-id",
    "fictional-resume-photo.png",
    "示例证件照",
)

SKILL_LEXICON = [
    ("RAG", ["rag", "检索增强", "知识库问答", "知识增强", "graphrag"], ("ai-application", "ai-solution", "ai-product")),
    ("Rerank", ["rerank", "重排", "精排"], ("ai-application", "ai-algorithm")),
    ("Agent", ["agent", "智能体", "multi-agent", "多智能体", "agentic"], ("ai-application", "ai-product", "ai-solution")),
    ("MCP", ["mcp", "model context protocol", "模型上下文协议"], ("ai-application", "ai-solution")),
    ("A2A", ["a2a", "agent-to-agent"], ("ai-application", "ai-solution")),
    ("Skills", ["skills", "skill渐进式披露", "技能封装"], ("ai-application", "ai-product")),
    ("Agent Harness", ["harness", "runtime", "运行时", "durable execution", "断点续跑", "checkpoint"], ("ai-application", "ai-algorithm")),
    ("Context Engineering", ["context engineering", "上下文工程", "上下文压缩", "记忆分层", "prompt caching", "语义缓存", "前缀缓存"], ("ai-application", "ai-product")),
    ("Prompt Engineering", ["prompt engineering", "prompt调优", "提示词工程", "提示词"], ("ai-application", "ai-product", "ai-solution")),
    ("Function Calling", ["function calling", "工具调用", "tool use", "tool calling"], ("ai-application",)),
    ("LangGraph", ["langgraph", "langchain", "llamaindex", "编排框架", "litellm"], ("ai-application",)),
    ("Dify/Coze", ["dify", "coze", "扣子", "n8n", "工作流编排"], ("ai-application", "ai-product", "ai-solution")),
    ("AI Eval", ["eval", "评测", "评测集", "回归测试", "trajectory", "轨迹评测", "ragas", "badcase"], ("ai-application", "ai-product", "data")),
    ("LLM-as-Judge", ["llm-as-judge", "llm as judge", "模型打分", "裁判模型", "rubric", "判官"], ("ai-product", "data", "ai-application")),
    ("HITL", ["hitl", "human-in-the-loop", "人机协同", "确认门", "人工复核", "人工接管"], ("ai-product", "ai-solution", "ai-application")),
    ("Spec-Driven/Prototype", ["openspec", "spec-driven", "spec driven", "可点击原型", "prd", "原型评审", "sdd"], ("ai-product",)),
    ("Guardrails/安全", ["guardrail", "护栏", "prompt injection", "注入防护", "权限隔离", "acl", "脱敏", "pii", "合规"], ("ai-solution", "ai-application", "ai-product")),
    ("ROI/TCO", ["roi", "tco", "npv", "irr", "成本核算", "token成本", "毛利", "降本增效", "一利五率"], ("ai-product", "ai-solution")),
    ("信创/私有化", ["信创", "私有化", "本地部署", "国密", "昇腾", "算力部署", "poc", "招投标", "标书", "售前"], ("ai-solution",)),
    ("多模型路由", ["模型路由", "routing", "混合路由", "思考档位", "大小模型", "延迟预算", "ttft"], ("ai-application", "ai-product", "ai-solution")),
    ("AIGC/图像生成", ["aigc", "stable diffusion", "comfyui", "controlnet", "文生图", "图文素材"], ("ai-product", "ai-application")),
    ("SFT/微调", ["sft", "lora", "qlora", "微调", "指令微调", "post-training", "后训练"], ("ai-algorithm",)),
    ("RLHF/RLVR", ["rlhf", "dpo", "grpo", "rlvr", "偏好对齐", "强化学习"], ("ai-algorithm",)),
    ("vLLM/推理优化", ["vllm", "tensorrt", "sglang", "量化", "fp8", "awq", "gptq", "kv cache", "推理加速"], ("ai-algorithm", "ai-application")),
    ("A/B Test/归因", ["a/b", "abtest", "实验设计", "因果推断", "漏斗", "留存", "指标体系", "归因"], ("ai-product", "data")),
    ("向量数据库", ["milvus", "pgvector", "qdrant", "faiss", "es", "elasticsearch", "bm25", "混合检索", "hnsw"], ("ai-application", "data", "ai-solution")),
    ("多模态/语音", ["多模态", "vlm", "ocr", "表格解析", "pdf解析", "asr", "tts", "语音agent"], ("ai-application", "ai-algorithm", "ai-product")),
    ("Python", ["python"], ("ai-application", "ai-algorithm", "data")),
    ("SQL", ["sql", "postgresql", "mysql", "clickhouse", "hive", "spark", "sqlite"], ("data", "ai-application")),
    ("FastAPI/后端", ["fastapi", "redis", "docker", "k8s", "kubernetes", "ci/cd", "微服务"], ("ai-application", "ai-solution")),
    ("PyTorch", ["pytorch", "transformers", "deepspeed"], ("ai-algorithm",)),
    ("产品需求与规划", ["需求分析", "需求池", "优先级", "路线图", "roadmap", "商业化", "用户访谈", "prd"], ("ai-product",)),
    ("企业解决方案", ["方案设计", "架构图", "客户调研", "需求挖掘", "交付验收", "标杆案例", "解决方案"], ("ai-solution",)),
]

_TRACK_LABEL = {
    "ai-product": "AI 产品",
    "ai-solution": "AI 方案（企业落地·售前）",
    "ai-application": "AI 应用（LLM·RAG·Agent）",
    "ai-algorithm": "AI 算法",
    "data": "数据",
}

_DATE_RANGE_RE = re.compile(
    r"(20\d{2})\s*[./年\-]\s*(1[0-2]|0?[1-9])\s*(?:月)?\s*[–—~\-至到]+\s*"
    r"(至今|现在|present|(20\d{2})\s*[./年\-]\s*(1[0-2]|0?[1-9]))",
    re.I,
)
_SHELL_ONLY_RE = re.compile(r"/\*\s*@@SHELL-ONLY-START@@[\s\S]*?@@SHELL-ONLY-END@@\s*\*/")
_MAIN_RE = re.compile(r"<main\b[^>]*>[\s\S]*?</main>", re.I)
_BODY_RE = re.compile(r"(<body\b[^>]*class=\")([^\"]*)(\")", re.I)
_TITLE_RE = re.compile(r"<title>[\s\S]*?</title>", re.I)
_ATOM_SPLIT_RE = re.compile(r"[、，,；;。/|\s]+")
_EMAIL_RE = re.compile(r"([A-Za-z0-9._%+\-]{1,3})[A-Za-z0-9._%+\-]*(@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
_PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)[\s\-]?(\d{4})[\s\-]?(\d{4})(?!\d)")

_DEEP_CSS = """
/* deep-2p nested subproject print styles */
.subproject { margin: 8px 0 11px; padding-left: 10px; border-left: 2.5px solid #cbd5e1; break-inside: auto; }
.subproject-title { margin: 0 0 4px; font-size: 13.5px; font-weight: 700; color: var(--blue); }
.sub-block { margin: 4px 0; }
.sub-label { font-weight: 700; color: #1d2630; }
.core-work-list { margin: 3px 0 4px; padding-left: 20px; }
.core-work-list li { margin: 2px 0; break-inside: avoid; }
.strength-list { margin: 4px 0 0; padding-left: 20px; }
.strength-list li { margin: 3px 0; break-inside: avoid; }
@media print {
  .subproject { margin: 6px 0 9px; padding-left: 9px; break-inside: auto; }
  .subproject-title { font-size: 10.2pt; }
  .core-work-list li, .strength-list li { margin: 1.5px 0; break-inside: avoid; }
}
"""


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


def _read_doc_text(path):
    p = pathlib.Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"文件不存在：{path}")
    if p.suffix.lower() in (".pdf", ".html", ".htm"):
        txt, _mode = print_clean.extract_text(p)
        if txt is not None:
            return txt
    return p.read_text(encoding="utf-8", errors="replace")


def _safe_url(url):
    s = str(url or "").strip()
    if not s:
        return ""
    parsed = urllib.parse.urlparse(s)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return s
    return None


def _templates_dir():
    return os.path.join(_SKILL_DIR, "references", "templates")


def _atoms_path():
    return os.path.join(_SKILL_DIR, "references", "atoms-interview.jsonl")


def _default_state_dir():
    return os.environ.get("LJ_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".lj-skills")


def _esc(val):
    return _html.escape(str(val or ""), quote=True)


def _mask_name(name):
    s = str(name or "").strip()
    if len(s) <= 1:
        return s
    return s[0] + "**"


def _mask_pii(text):
    out = _PHONE_RE.sub(r"\1****\3", str(text or ""))
    out = _EMAIL_RE.sub(r"\1****\2", out)
    return out


# ─────────────────────────── JD 词典与匹配 ───────────────────────────

def _alias_hit(text_lower, alias):
    a = alias.lower()
    if re.fullmatch(r"[a-z0-9/+\-\. ]+", a):
        pat = r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
        return len(re.findall(pat, text_lower))
    return text_lower.count(a)


def extract_jd_skills(jd_text):
    low = (jd_text or "").lower()
    found = []
    for canon, aliases, tracks in SKILL_LEXICON:
        hits = sum(_alias_hit(low, al) for al in aliases)
        if hits > 0:
            found.append({"skill": canon, "freq": hits, "tracks": list(tracks), "_aliases": aliases})
    found.sort(key=lambda x: (-x["freq"], x["skill"]))
    return found


def match_jd_keywords(jd_text, target_text):
    skills = extract_jd_skills(jd_text)
    tlow = (target_text or "").lower()
    matched, missing = [], []
    for item in skills:
        cnt = sum(_alias_hit(tlow, al) for al in item["_aliases"])
        row = {"skill": item["skill"], "jd_freq": item["freq"], "hits": cnt}
        if cnt > 0:
            matched.append(row)
        else:
            missing.append(row)
    total = len(skills)
    ratio = round(len(matched) / float(total), 3) if total else 0.0
    return {
        "total_skills": total,
        "matched_count": len(matched),
        "missing_count": len(missing),
        "coverage_ratio": ratio,
        "matched": matched,
        "missing": missing,
    }


def detect_track(jd_text, skills=None):
    skills = skills if skills is not None else extract_jd_skills(jd_text)
    scores = {t: 0.0 for t in VALID_TRACKS}
    for s in skills:
        for t in s["tracks"]:
            if t in scores:
                scores[t] += s["freq"]
    low = (jd_text or "").lower()
    action_hints = {
        "ai-product": ["prd", "路线图", "商业化", "留存", "用户痛点", "体验设计", "原型"],
        "ai-solution": ["售前", "标书", "投标", "客户现场", "poc", "验收", "信创", "私有化", "交付"],
        "ai-application": ["langgraph", "mcp", "rag", "agent", "fastapi", "工作流", "接口"],
        "ai-algorithm": ["训练", "微调", "lora", "sft", "rlhf", "rlvr", "论文", "量化", "vllm"],
        "data": ["数仓", "etl", "sql", "bi", "指标体系", "a/b", "评测集", "标注"],
    }
    for t, words in action_hints.items():
        for w in words:
            scores[t] += _alias_hit(low, w) * 1.5
    title_line = "\n".join((jd_text or "").splitlines()[:5])
    if any(k in title_line for k in ("产品经理", "AI 产品", "AI产品", "PM")):
        scores["ai-product"] += 4.5
    if any(k in title_line for k in ("解决方案", "售前")):
        scores["ai-solution"] += 4.5
    if any(k in title_line for k in ("数据分析", "数据科学", "评测专家")):
        scores["data"] += 4.0
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best_track = ranked[0][0] if ranked and ranked[0][1] > 0 else "ai-application"

    title_mismatch = None
    if ("算法工程师" in title_line or "大模型算法" in title_line) and best_track in ("ai-application", "ai-solution"):
        if scores.get("ai-algorithm", 0) < 2.0 and scores.get(best_track, 0) >= 3.0:
            title_mismatch = f"岗位标题含「算法」，但正文动作集中在 {_TRACK_LABEL[best_track]}，建议按实际内容备题"
    elif ("架构师" in title_line) and best_track == "ai-solution" and scores.get("ai-solution", 0) >= 3.0:
        title_mismatch = "岗位标题含「架构师」，但正文偏售前/客户交付，建议补方案算账与验收故事"
    return {
        "track": best_track,
        "label": _TRACK_LABEL[best_track],
        "scores": {k: round(v, 1) for k, v in ranked},
        "title_mismatch": title_mismatch,
    }


def _scan_timeline(text, as_of=None):
    as_of_dt = as_of or _dt.date.today()
    now_idx = as_of_dt.year * 12 + as_of_dt.month
    ranges = []
    for m in _DATE_RANGE_RE.finditer(text or ""):
        sy, sm = int(m.group(1)), int(m.group(2))
        s_idx = sy * 12 + sm
        if m.group(4):
            ey, em = int(m.group(4)), int(m.group(5))
            e_idx = ey * 12 + em
        else:
            e_idx = now_idx
        if 1990 * 12 <= s_idx <= e_idx <= now_idx + 12:
            dur = max(1, e_idx - s_idx + 1)
            ranges.append((s_idx, e_idx, dur, m.group(0)))
    uniq = sorted(set(ranges), key=lambda x: (x[0], x[1]))
    gaps = []
    if len(uniq) >= 2:
        merged = [list(uniq[0][:2])]
        for s_idx, e_idx, _, _ in uniq[1:]:
            if s_idx <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], e_idx)
            else:
                merged.append([s_idx, e_idx])
        for i in range(len(merged) - 1):
            gap_m = merged[i + 1][0] - merged[i][1] - 1
            if gap_m > 3:
                gaps.append({
                    "months": gap_m,
                    "from": f"{merged[i][1]//12}.{(merged[i][1]%12 or 12):02d}",
                    "to": f"{merged[i+1][0]//12}.{(merged[i+1][0]%12 or 12):02d}",
                })
    durs = [r[2] for r in uniq]
    avg_tenure = round(sum(durs) / float(len(durs)), 1) if durs else None
    return {"segments": len(uniq), "avg_tenure_months": avg_tenure, "gaps": gaps}


def _scan_strong_verbs(resume_text, claims_doc=None):
    hits = []
    for line in (resume_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        matched_verbs = [v for v in STRONG_VERBS if (v.lower() in s.lower() if v.isascii() else v in s)]
        if QUANT_CLAIM_RE.search(s):
            matched_verbs.append("量化结果")
        if matched_verbs:
            backed = None
            if claims_doc and isinstance(claims_doc.get("claims"), list):
                backed = False
                for c in claims_doc["claims"]:
                    if not isinstance(c, dict):
                        continue
                    cw = str(c.get("candidate_wording") or "")
                    sf = str(c.get("source_fact") or "")
                    if c.get("verification_status") == "已确认" and (
                        (cw and cw[:12] in s) or (sf and sf[:12] in s) or (s[:14] and s[:14] in cw)
                    ):
                        backed = True
                        break
            hits.append({"line": s[:120], "signals": matched_verbs, "backed_in_claims": backed})
    return hits


def _scan_flaws(resume_text, match_res, timeline, strong_hits):
    flaws = []
    if match_res["missing"]:
        top_miss = "、".join(x["skill"] for x in match_res["missing"][:6])
        flaws.append({"type": "技能断层", "priority": "P0", "detail": f"JD 提及但简历未命中：{top_miss}"})
    unbacked = [h for h in strong_hits if h["backed_in_claims"] is False]
    if unbacked:
        flaws.append({"type": "强主张未落账", "priority": "P0", "detail": f"{len(unbacked)} 处强动词/量化句未在账本找到「已确认」条目"})
    proj_lines = [l.strip() for l in (resume_text or "").splitlines() if re.search(r"项目|负责|搭建|开发|设计|实现|优化", l)]
    quant_lines = [l for l in proj_lines if re.search(r"\d+\s*(?:%|％|倍|ms|s|秒|分钟|小时|万|亿|元|人|条|篇|个|次)", l)]
    if proj_lines and len(quant_lines) == 0:
        flaws.append({"type": "项目无数字", "priority": "P1", "detail": "核心项目/经历语句均未包含可核验量化结果"})
    we_cnt = (resume_text or "").count("我们")
    if we_cnt >= 3:
        flaws.append({"type": "单薄个体", "priority": "P1", "detail": f"出现 {we_cnt} 次「我们」，需切分个人贡献与团队成果"})
    if timeline["gaps"]:
        g = timeline["gaps"][0]
        flaws.append({"type": "时间线断档", "priority": "P1", "detail": f"存在 {g['months']} 个月间隔（{g['from']} → {g['to']}）"})
    if timeline["avg_tenure_months"] is not None and timeline["avg_tenure_months"] < 12.0 and timeline["segments"] >= 3:
        flaws.append({"type": "跳槽频率", "priority": "P1", "detail": f"识别到 {timeline['segments']} 段经历，平均时长 {timeline['avg_tenure_months']} 个月（<12 个月）"})
    return flaws


def run_jd_audit(jd_text, resume_text, claims_doc=None, track="auto", as_of=None):
    skills = extract_jd_skills(jd_text)
    track_info = detect_track(jd_text, skills=skills)
    if track and track != "auto" and track in VALID_TRACKS:
        track_info["track"] = track
        track_info["label"] = _TRACK_LABEL[track]
    match_res = match_jd_keywords(jd_text, resume_text)
    timeline = _scan_timeline(resume_text, as_of=as_of)
    strong_hits = _scan_strong_verbs(resume_text, claims_doc=claims_doc)
    flaws = _scan_flaws(resume_text, match_res, timeline, strong_hits)
    return {
        "track": track_info,
        "skills_match": match_res,
        "timeline": timeline,
        "strong_claims": strong_hits,
        "flaws": flaws,
    }


def _format_audit_md(rep):
    tr = rep["track"]
    sm = rep["skills_match"]
    lines = [
        f"# JD × 简历审计报告（{tr['label']}）",
        "",
        f"- **推荐岗位类**：`{tr['track']}`（{tr['label']}）",
        f"- **JD 关键词覆盖**：{sm['matched_count']}/{sm['total_skills']}（{sm['coverage_ratio']*100:.1f}%）",
    ]
    if tr.get("title_mismatch"):
        lines.append(f"- **标题/内容背离**：{tr['title_mismatch']}")
    tl = rep["timeline"]
    lines.append(f"- **时间线**：{tl['segments']} 段，平均时长 {tl['avg_tenure_months'] or '—'} 个月，断档 {len(tl['gaps'])} 处")
    lines += ["", "## 技能命中明细", "", "| 技能 | JD 频次 | 简历命中 | 状态 |", "|---|---:|---:|---|"]
    for row in sm["matched"]:
        lines.append(f"| {row['skill']} | {row['jd_freq']} | {row['hits']} | 命中 |")
    for row in sm["missing"]:
        lines.append(f"| {row['skill']} | {row['jd_freq']} | 0 | 缺失 |")
    lines += ["", "## 必考破绽点清单", ""]
    if not rep["flaws"]:
        lines.append("- 未检出明显结构性破绽。")
    else:
        for fl in rep["flaws"]:
            lines.append(f"- **[{fl['priority']}] {fl['type']}**：{fl['detail']}")
    if rep["strong_claims"]:
        lines += ["", "## 强动词与量化主张扫描", ""]
        for sc in rep["strong_claims"][:12]:
            btag = "（已落账）" if sc["backed_in_claims"] is True else ("（未在账本确认）" if sc["backed_in_claims"] is False else "")
            lines.append(f"- `{'/'.join(sc['signals'])}` {sc['line']}{btag}")
    return "\n".join(lines) + "\n"


# ─────────────────────────── 账本校验 ───────────────────────────

def _load_claims(claims_path):
    if not claims_path:
        return None
    if not os.path.isfile(claims_path):
        raise FileNotFoundError(f"账本文件不存在：{claims_path}")
    with io.open(claims_path, encoding="utf-8") as fh:
        return json.load(fh)


def _check_claim_ids(claim_ids, claims_doc):
    if not claim_ids:
        return []
    if not claims_doc or not isinstance(claims_doc.get("claims"), list):
        return [f"引用了 claim_id {claim_ids}，但未提供有效账本"]
    by_id = {c.get("id"): c for c in claims_doc["claims"] if isinstance(c, dict)}
    errs = []
    for cid in claim_ids:
        row = by_id.get(cid)
        if not row:
            errs.append(f"claim_id 不存在于账本：{cid}")
        elif row.get("verification_status") != "已确认":
            errs.append(f"claim_id 状态为「{row.get('verification_status')}」非「已确认」：{cid}")
    return errs


def _walk_claim_ids(obj, out):
    if isinstance(obj, dict):
        if obj.get("claim_id"):
            out.append(str(obj["claim_id"]))
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk_claim_ids(v, out)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                _walk_claim_ids(item, out)


def _collect_resume_claim_ids(data):
    cids = []
    _walk_claim_ids(data, cids)
    return list(dict.fromkeys(cids))


def _find_demo_residue(raw_obj):
    blob = json.dumps(raw_obj, ensure_ascii=False)
    return [tok for tok in DEMO_RESIDUE_TOKENS if tok in blob]


def _resolve_profile(data, profile="auto"):
    if profile in ("compact-1p", "deep-2p"):
        return profile
    has_deep = bool(data.get("core_strengths")) or any(
        isinstance(e, dict) and e.get("subprojects") for e in (data.get("experience") or [])
    )
    return "deep-2p" if has_deep else "compact-1p"


def _apply_redact_to_data(data):
    """脱敏副本（姓名/手机/邮箱/可选公司名遮蔽），不改原对象。"""
    cloned = json.loads(json.dumps(data, ensure_ascii=False))
    if cloned.get("name"):
        cloned["name"] = _mask_name(cloned["name"])
    contacts = []
    for c in cloned.get("contacts") or []:
        if isinstance(c, dict):
            cc = dict(c)
            if cc.get("label"):
                cc["label"] = _mask_pii(cc["label"])
            if cc.get("value"):
                cc["value"] = _mask_pii(cc["value"])
            contacts.append(cc)
        else:
            contacts.append(_mask_pii(c))
    cloned["contacts"] = contacts
    return cloned


# ─────────────────────────── render-resume ───────────────────────────

def _resolve_template(spec):
    tdir = _templates_dir()
    s = str(spec or "01").strip()
    cand = os.path.join(tdir, s)
    if os.path.isfile(cand):
        return cand
    if re.fullmatch(r"\d{1,2}", s):
        prefix = s.zfill(2) + "-"
        matches = sorted(glob.glob(os.path.join(tdir, prefix + "*.html")))
        if matches:
            return matches[0]
    fb = os.path.join(tdir, "resume-template.html")
    if os.path.isfile(fb) and s == "fallback":
        return fb
    raise FileNotFoundError(f"未找到模板：{spec}（目录 {tdir}）")


def _render_bullet_item(b):
    if isinstance(b, dict):
        text = b.get("text") or b.get("detail") or ""
        label = b.get("label") or b.get("module") or ""
        return f"<li><strong>{_esc(label)}：</strong>{_esc(text)}</li>" if label else f"<li>{_esc(text)}</li>"
    return f"<li>{_esc(b)}</li>"


def _render_subproject_html(sp, idx):
    title = _esc(sp.get("title") or f"项目 {idx}")
    parts = [f'<div class="subproject"><h3 class="subproject-title">{title}</h3>']
    if sp.get("background"):
        parts.append(f'<p class="sub-block"><span class="sub-label">项目背景：</span>{_esc(sp["background"])}</p>')
    cw = sp.get("core_work") or []
    if cw:
        parts.append('<p class="sub-block"><span class="sub-label">核心工作：</span></p>')
        parts.append('<ol class="core-work-list">' + "".join(_render_bullet_item(x) for x in cw) + "</ol>")
    rs = sp.get("results") or []
    if rs:
        parts.append('<p class="sub-block"><span class="sub-label">项目结果：</span></p>')
        parts.append('<ol class="core-work-list">' + "".join(_render_bullet_item(x) for x in rs) + "</ol>")
    parts.append("</div>")
    return "".join(parts)


def _render_section_html(title, entries=None, bullets=None, copy_text="", en_label="", strengths=None, grouped_skills=None):
    en_html = f'<span class="section-en">{_esc(en_label)}</span>' if en_label else ""
    parts = [f'<section class="resume-section"><h2 class="section-title"><span>{_esc(title)}</span>{en_html}</h2>']
    if strengths:
        items = "".join(
            f'<li><strong>{_esc(s.get("label") or "")}：</strong>{_esc(s.get("detail") or "")}</li>'
            if isinstance(s, dict) else f"<li>{_esc(s)}</li>"
            for s in strengths
        )
        parts.append(f'<ul class="strength-list standalone">{items}</ul>')
    if entries:
        for e in entries:
            date = _esc(e.get("date") or "")
            org = _esc(e.get("org") or e.get("school") or e.get("name") or "")
            role = _esc(e.get("role") or e.get("degree") or "")
            has_sp = bool(e.get("subprojects"))
            entry_cls = "entry" if not has_sp else "entry"
            entry_style = ' style="break-inside:auto"' if has_sp else ""
            parts.append(
                f'<article class="{entry_cls}"{entry_style}>'
                f'<div class="entry-head"><span class="date">{date}</span>'
                f'<strong class="org">{org}</strong><strong class="role">{role}</strong></div>'
            )
            if e.get("overview"):
                parts.append(f'<p class="entry-copy"><span class="sub-label">工作概述：</span>{_esc(e["overview"])}</p>')
            elif e.get("summary"):
                parts.append(f'<p class="entry-copy">{_esc(e["summary"])}</p>')
            bl = e.get("bullets") or []
            if bl:
                parts.append('<ul class="bullet-list">' + "".join(_render_bullet_item(b) for b in bl) + "</ul>")
            for idx, sp in enumerate(e.get("subprojects") or [], 1):
                if isinstance(sp, dict):
                    parts.append(_render_subproject_html(sp, idx))
            parts.append("</article>")
    if grouped_skills:
        items = "".join(
            f'<li><strong>{_esc(g.get("group") or "")}：</strong>{_esc(g.get("items") or "")}</li>'
            for g in grouped_skills if isinstance(g, dict)
        )
        parts.append(f'<ul class="bullet-list standalone">{items}</ul>')
    elif bullets:
        parts.append('<ul class="bullet-list standalone">' + "".join(_render_bullet_item(b) for b in bullets) + "</ul>")
    if copy_text:
        parts.append(f'<p class="section-copy">{_esc(copy_text)}</p>')
    parts.append("</section>")
    return "".join(parts)


def render_resume_markdown(data, redact=False, profile="auto"):
    prof = _resolve_profile(data, profile)
    d = _apply_redact_to_data(data) if redact else data
    lines = [f"# {d.get('name') or '个人简历'}"]
    if redact:
        lines += ["", "> 已脱敏：姓名、手机号与邮箱已遮蔽，专业经历内容保持完整。"]
    if d.get("headline"):
        lines += ["", f"**求职方向**：{d['headline']}"]
    contacts = []
    for c in d.get("contacts") or []:
        if isinstance(c, dict):
            contacts.append(f"{c.get('label') or c.get('value') or ''}" + (f"（{c['url']}）" if c.get("url") else ""))
        elif str(c).strip():
            contacts.append(str(c).strip())
    if contacts:
        lines.append("**联系方式**：" + " ｜ ".join(contacts))
    if d.get("core_strengths"):
        lines += ["", "## 核心优势", ""]
        for s in d["core_strengths"]:
            if isinstance(s, dict):
                lines.append(f"- **{s.get('label') or ''}**：{s.get('detail') or ''}")
            else:
                lines.append(f"- {s}")
    exp_items = (d.get("experience") or []) + (d.get("internships") or [])
    if exp_items:
        lines += ["", "## 工作经历", ""]
        for e in exp_items:
            lines.append(f"### {e.get('org') or ''} ｜ {e.get('role') or ''} ｜ {e.get('date') or ''}")
            if e.get("overview"):
                lines += ["", f"**工作概述**：{e['overview']}"]
            if e.get("bullets"):
                lines.append("")
                for b in e["bullets"]:
                    lines.append(f"- {b.get('label') + '：' if isinstance(b, dict) and b.get('label') else ''}{b.get('text') if isinstance(b, dict) else b}")
            for sp in e.get("subprojects") or []:
                lines += ["", f"#### {sp.get('title') or ''}"]
                if sp.get("background"):
                    lines += ["", f"**项目背景**：{sp['background']}"]
                if sp.get("core_work"):
                    lines += ["", "**核心工作**：", ""]
                    for i, cw in enumerate(sp["core_work"], 1):
                        if isinstance(cw, dict):
                            lbl = cw.get("module") or cw.get("label") or ""
                            det = cw.get("detail") or cw.get("text") or ""
                            lines.append(f"{i}. **{lbl}**：{det}" if lbl else f"{i}. {det}")
                        else:
                            lines.append(f"{i}. {cw}")
                if sp.get("results"):
                    lines += ["", "**项目结果**：", ""]
                    for i, r in enumerate(sp["results"], 1):
                        lines.append(f"{i}. {r.get('text') if isinstance(r, dict) else r}")
            lines.append("")
    if d.get("projects"):
        lines += ["## 项目经历", ""]
        for p in d["projects"]:
            lines.append(f"### {p.get('org') or p.get('name') or ''} ｜ {p.get('role') or ''} ｜ {p.get('date') or ''}")
            for b in p.get("bullets") or []:
                lines.append(f"- {b.get('text') if isinstance(b, dict) else b}")
            lines.append("")
    if d.get("education"):
        lines += ["## 教育经历", ""]
        for ed in d["education"]:
            lines.append(f"**{ed.get('org') or ed.get('school') or ''}** ｜ {ed.get('role') or ed.get('degree') or ''} ｜ {ed.get('date') or ''}")
            for b in ed.get("bullets") or []:
                lines.append(f"- {b.get('text') if isinstance(b, dict) else b}")
        lines.append("")
    if d.get("skills_grouped"):
        lines += ["## 技能与资质", ""]
        for g in d["skills_grouped"]:
            lines.append(f"- **{g.get('group') or ''}**：{g.get('items') or ''}")
    elif d.get("skills"):
        lines += ["## 技能栈", ""]
        for s in d["skills"]:
            lines.append(f"- {s.get('text') if isinstance(s, dict) else s}")
    if d.get("summary") and prof != "deep-2p":
        lines += ["", "## 个人摘要", "", d["summary"]]
    return "\n".join(lines).strip() + "\n"


def render_resume_html(data, template_path, claims_doc=None, allow_draft=False, profile="auto", redact=False):
    cids = _collect_resume_claim_ids(data)
    if claims_doc is not None:
        errs = _check_claim_ids(cids, claims_doc)
        if errs and not allow_draft:
            return None, errs
    if not allow_draft:
        residue = _find_demo_residue(data)
        if residue:
            return None, [f"检测到模板示例残留字段：{', '.join(residue)}"]

    prof = _resolve_profile(data, profile)
    render_data = _apply_redact_to_data(data) if redact else data

    tpl_html = io.open(template_path, encoding="utf-8").read()
    tpl_html = _SHELL_ONLY_RE.sub("", tpl_html)
    tpl_name = os.path.basename(template_path)

    name = str(render_data.get("name") or "").strip()
    headline = str(render_data.get("headline") or "").strip()
    contacts = render_data.get("contacts") or []
    photo = str(render_data.get("photo") or "").strip()
    if photo and ("fictional-resume-photo" in photo):
        if not allow_draft:
            return None, ["禁止引用示例证件照 fictional-resume-photo.png"]
        photo = ""

    contact_spans = []
    for c in contacts:
        if isinstance(c, dict):
            url = _safe_url(c.get("url"))
            label = str(c.get("label") or c.get("value") or "")
            if url:
                contact_spans.append(f'<span><a href="{_esc(url)}" style="color:inherit;text-decoration:none">{_esc(label)}</a></span>')
            elif label:
                contact_spans.append(f"<span>{_esc(label)}</span>")
        elif str(c).strip():
            contact_spans.append(f"<span>{_esc(c)}</span>")

    photo_html = f'<figure class="photo-frame has-photo"><img src="{_esc(photo)}" alt="{_esc(name)}"></figure>' if photo else ""
    header_html = (
        '<header class="resume-header">'
        f'<div class="identity"><h1>{_esc(name)}</h1>'
        + (f'<p class="headline">{_esc(headline)}</p>' if headline else "")
        + f'<div class="contact-grid">{"".join(contact_spans)}</div></div>'
        + photo_html
        + "</header>"
    )

    sec_str = _render_section_html("核心优势", strengths=render_data.get("core_strengths")) if render_data.get("core_strengths") else ""
    sec_edu = _render_section_html("教育背景", entries=render_data.get("education")) if render_data.get("education") else ""
    exp_items = (render_data.get("experience") or []) + (render_data.get("internships") or [])
    sec_exp = _render_section_html("工作与实习经历", entries=exp_items) if exp_items else ""
    sec_proj = _render_section_html("项目经历", entries=render_data.get("projects")) if render_data.get("projects") else ""
    if render_data.get("skills_grouped"):
        sec_skill = _render_section_html("技能与资质", grouped_skills=render_data.get("skills_grouped"))
    elif render_data.get("skills"):
        sec_skill = _render_section_html("技能栈", bullets=render_data.get("skills"))
    else:
        sec_skill = ""
    sec_honor = _render_section_html("荣誉与发表", bullets=render_data.get("honors")) if render_data.get("honors") else ""
    sec_sum = _render_section_html("个人摘要", copy_text=render_data.get("summary") or "") if render_data.get("summary") else ""

    if tpl_name in SIDEBAR_TEMPLATES:
        body_inner = (
            f'<div class="layout-sidebar">'
            f'<aside class="sidebar">{sec_edu}{sec_skill}{sec_honor}</aside>'
            f'<div class="main-column">{sec_str}{sec_exp}{sec_proj}{sec_sum}</div>'
            f"</div>"
        )
    elif tpl_name in TWOCOL_TEMPLATES:
        body_inner = (
            f'<div class="layout-two-column">'
            f'<div>{sec_str}{sec_exp}{sec_proj}</div>'
            f'<div>{sec_edu}{sec_skill}{sec_honor}{sec_sum}</div>'
            f"</div>"
        )
    elif prof == "deep-2p":
        body_inner = "".join(x for x in (sec_str, sec_exp, sec_proj, sec_edu, sec_skill, sec_honor, sec_sum) if x)
    else:
        body_inner = "".join(x for x in (sec_edu, sec_str, sec_exp, sec_proj, sec_skill, sec_honor, sec_sum) if x)

    main_html = f'<main class="resume-page" contenteditable="false">{header_html}{body_inner}</main>'
    if not _MAIN_RE.search(tpl_html):
        return None, [f"模板 {tpl_name} 缺少 <main>...</main> 容器"]

    out_html = _MAIN_RE.sub(lambda _m: main_html, tpl_html, count=1)
    # 注入嵌套子项目打印 CSS（保持 >= 9.52pt）
    out_html = out_html.replace("</style>", _DEEP_CSS + "\n</style>", 1)
    body_drop = {"design-preview"}
    if prof == "deep-2p":
        # 标记多页类以便 print CSS 自然流转
        out_html = _BODY_RE.sub(
            lambda m: m.group(1) + " ".join(
                [c for c in m.group(2).split() if c not in body_drop]
                + (["variant-two-page"] if "variant-two-page" not in m.group(2).split() else [])
            ) + m.group(3),
            out_html,
            count=1,
        )
    else:
        out_html = _BODY_RE.sub(
            lambda m: m.group(1) + " ".join(c for c in m.group(2).split() if c not in body_drop) + m.group(3),
            out_html,
            count=1,
        )
    title_str = f"{name}｜{headline}" if headline else name
    out_html = _TITLE_RE.sub(lambda _m: f"<title>{_esc(title_str)}</title>", out_html, count=1)
    return out_html, []


# ─────────────────────────── tailor-resume ───────────────────────────

def _score_text_against_skills(text, jd_skills):
    low = (text or "").lower()
    score = 0
    for sk in jd_skills:
        if any(_alias_hit(low, al) > 0 for al in sk["_aliases"]):
            score += sk["freq"]
    return score


def tailor_master_profile(master_data, jd_text, profile="deep-2p", max_subprojects=2):
    jd_skills = extract_jd_skills(jd_text)
    out = json.loads(json.dumps(master_data, ensure_ascii=False))

    # 1. 核心优势按 JD 命中降序
    if out.get("core_strengths"):
        scored_cs = [
            (_score_text_against_skills(json.dumps(cs, ensure_ascii=False), jd_skills), i, cs)
            for i, cs in enumerate(out["core_strengths"])
        ]
        scored_cs.sort(key=lambda x: (-x[0], x[1]))
        keep_cs = scored_cs[:3] if profile == "compact-1p" else scored_cs
        out["core_strengths"] = [x[2] for x in keep_cs]

    # 2. 经历内子项目按 JD 命中排序；compact-1p 截断至 max_subprojects，早期无子项目经历压成简述
    all_sp_refs = []
    for ei, exp in enumerate(out.get("experience") or []):
        if isinstance(exp, dict) and exp.get("subprojects"):
            scored_sp = []
            for si, sp in enumerate(exp["subprojects"]):
                sc = _score_text_against_skills(json.dumps(sp, ensure_ascii=False), jd_skills)
                scored_sp.append((sc, si, sp))
            scored_sp.sort(key=lambda x: (-x[0], x[1]))
            exp["subprojects"] = [x[2] for x in scored_sp]
            for sc, _si, sp in scored_sp:
                all_sp_refs.append((sc, ei, sp.get("title") or ""))

    if profile == "compact-1p":
        kept_titles = {x[2] for x in sorted(all_sp_refs, key=lambda t: (-t[0], t[1]))[:max(1, max_subprojects)]}
        for exp in out.get("experience") or []:
            if not isinstance(exp, dict):
                continue
            if exp.get("subprojects"):
                kept = []
                for sp in exp["subprojects"]:
                    if (sp.get("title") or "") in kept_titles:
                        # compact-1p 只保留核心工作前 4 条与结果前 2 条
                        sp_c = dict(sp)
                        if sp_c.get("core_work"):
                            sp_c["core_work"] = sp_c["core_work"][:4]
                        if sp_c.get("results"):
                            sp_c["results"] = sp_c["results"][:2]
                        kept.append(sp_c)
                exp["subprojects"] = kept
            # 若工作概述过长且无保留子项目，压成 1 条 bullet 保持单页
            if not exp.get("subprojects") and exp.get("overview") and not exp.get("bullets"):
                exp["bullets"] = [exp["overview"][:90]]
                exp.pop("overview", None)

    # 3. 独立 projects 按 JD 命中排序
    if out.get("projects"):
        scored_p = [
            (_score_text_against_skills(json.dumps(p, ensure_ascii=False), jd_skills), i, p)
            for i, p in enumerate(out["projects"])
        ]
        scored_p.sort(key=lambda x: (-x[0], x[1]))
        out["projects"] = [x[2] for x in (scored_p[:2] if profile == "compact-1p" else scored_p)]

    meta = {
        "profile": profile,
        "jd_skill_count": len(jd_skills),
        "top_jd_skills": [x["skill"] for x in jd_skills[:8]],
    }
    return out, meta


# ─────────────────────────── import-handoff ───────────────────────────

def build_claim_from_handoff(doc, handoff_file="", as_of=""):
    req = ("schema_version", "source_skill", "target_skill", "summary", "atom_ids", "cost_summary", "open_gaps")
    errs = []
    if not isinstance(doc, dict):
        return None, ["handoff 顶层必须是 JSON 对象"]
    for k in req:
        if k not in doc:
            errs.append(f"缺少必填字段：{k}")
    if doc.get("schema_version") != "handoff-1":
        errs.append(f"schema_version 必须为 handoff-1（当前 {doc.get('schema_version')!r}）")
    if not str(doc.get("summary") or "").strip():
        errs.append("summary 不能为空")
    if errs:
        return None, errs

    src = str(doc.get("source_skill") or "unknown").strip()
    summary = str(doc.get("summary") or "").strip()
    digest = hashlib.sha1(f"{src}|{summary}".encode("utf-8")).hexdigest()[:6]
    cid = f"claim-handoff-{src}-{digest}"
    day = as_of or _dt.date.today().strftime("%Y-%m-%d")
    sources = [f"handoff:{os.path.basename(handoff_file) or 'inline'}（来自 {src}）"]
    atom_ids = [str(x) for x in (doc.get("atom_ids") or []) if str(x).strip()]
    if atom_ids:
        sources.append("引用编号：" + ", ".join(atom_ids[:12]))
    cost = doc.get("cost_summary") or {}
    risks = [f"待核缺口：{str(g)}" for g in (doc.get("open_gaps") or []) if str(g).strip()]
    if cost:
        risks.append("成本/收益基数源自上游测算，须核实是否为个人真实落地口径")
    risks.append("由 AI 协作技能产物导入，确认前须按九段证据链切分个人/团队/AI 动作")

    claim = {
        "id": cid,
        "source_fact": f"[{src}] {summary}",
        "candidate_wording": f"【待补：切分个人动作与核实口径】{summary[:100]}",
        "sources": sources,
        "responsibility_level": "参与",
        "verification_status": "待确认",
        "allowed_uses": ["面试问答"],
        "interview_details": "待补充个人决策、备选方案取舍、验证方式与失败复盘",
        "boundary": f"上游 {src} 产物（含 AI 协作生成），未经人工切分个人与团队边界前不得进入正式简历",
        "risk_notes": risks,
        "last_verified": day,
    }
    return claim, []


def merge_claim_into_ledger(claims_path, claim, as_of=""):
    day = as_of or _dt.date.today().strftime("%Y-%m-%d")
    if os.path.isfile(claims_path):
        with io.open(claims_path, encoding="utf-8") as fh:
            ledger = json.load(fh)
    else:
        ledger = {
            "schema_version": SCHEMA_VERSION_CLAIMS,
            "skill": SKILL_NAME,
            "updated_at": day,
            "verified_by": "本人",
            "claims": [],
        }
    claims = ledger.setdefault("claims", [])
    for existing in claims:
        if isinstance(existing, dict) and existing.get("id") == claim["id"]:
            return ledger, "skipped_existing"
    claims.append(claim)
    ledger["schema_version"] = SCHEMA_VERSION_CLAIMS
    ledger["skill"] = SKILL_NAME
    ledger["updated_at"] = day
    return ledger, "added"


# ─────────────────────────── scan-project (AST + .gitignore + test report + git) ───────────────────────────

_HARD_EXCLUDE_DIRS = frozenset((
    ".git", "node_modules", "dist", "build", "venv", ".venv", "__pycache__",
    ".next", "target", "coverage", ".pytest_cache", ".mypy_cache", ".tox",
))
_KNOWN_DEPS = (
    "langgraph", "langchain", "llamaindex", "fastapi", "flask", "django",
    "mcp", "pydantic", "pytest", "vitest", "jest", "react", "vue", "nextjs",
    "redis", "sqlalchemy", "psycopg", "pymongo", "milvus", "qdrant", "chromadb",
    "litellm", "openai", "anthropic", "rdkit", "torch", "transformers", "vllm",
)
_JS_COMMENT_RE = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/")
_JS_TEST_RE = re.compile(r"(?<![A-Za-z0-9_])(?:test|it)\s*\(")
_ROUTE_METHODS = frozenset(("get", "post", "put", "delete", "patch", "websocket", "api_route"))


def _load_gitignore_patterns(root_dir):
    gi = os.path.join(root_dir, ".gitignore")
    pats = []
    if not os.path.isfile(gi):
        return pats
    with io.open(gi, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            pats.append(line.rstrip("/"))
    return pats


def _is_ignored(rel_posix, is_dir, pats):
    parts = rel_posix.split("/")
    if any(p in _HARD_EXCLUDE_DIRS for p in parts):
        return True
    name = parts[-1]
    for pat in pats:
        clean = pat.lstrip("/")
        if fnmatch.fnmatch(rel_posix, clean) or fnmatch.fnmatch(name, clean):
            return True
        if is_dir and any(fnmatch.fnmatch(seg, clean) for seg in parts):
            return True
        if "/" in clean and rel_posix.startswith(clean + "/"):
            return True
    return False


def _parse_python_ast(path):
    src = io.open(path, encoding="utf-8", errors="replace").read()
    loc = sum(1 for ln in src.splitlines() if ln.strip())
    info = {"loc": loc, "classes": 0, "functions": 0, "test_functions": 0, "routes": 0, "tools": 0, "parse_ok": True}
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError:
        info["parse_ok"] = False
        return info
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            info["classes"] += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"] += 1
            if node.name.startswith("test_"):
                info["test_functions"] += 1
            for dec in node.decorator_list:
                dec_name = ""
                if isinstance(dec, ast.Call):
                    fn = dec.func
                    if isinstance(fn, ast.Attribute):
                        dec_name = fn.attr.lower()
                    elif isinstance(fn, ast.Name):
                        dec_name = fn.id.lower()
                elif isinstance(dec, ast.Attribute):
                    dec_name = dec.attr.lower()
                elif isinstance(dec, ast.Name):
                    dec_name = dec.id.lower()
                if dec_name in _ROUTE_METHODS:
                    info["routes"] += 1
                if dec_name == "tool" or dec_name == "register_tool":
                    info["tools"] += 1
    return info


def _parse_test_report(report_path):
    if not report_path or not os.path.isfile(report_path):
        return None
    p = pathlib.Path(report_path)
    if p.suffix.lower() == ".xml":
        root = ET.parse(str(p)).getroot()
        suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
        tests = sum(int(s.attrib.get("tests") or 0) for s in suites)
        failures = sum(int(s.attrib.get("failures") or 0) for s in suites)
        errors = sum(int(s.attrib.get("errors") or 0) for s in suites)
        skipped = sum(int(s.attrib.get("skipped") or 0) for s in suites)
        return {
            "source": os.path.basename(report_path),
            "format": "junit_xml",
            "total": tests,
            "passed": max(0, tests - failures - errors - skipped),
            "failed": failures + errors,
            "skipped": skipped,
        }
    if p.suffix.lower() == ".json":
        obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        if "numTotalTests" in obj:
            return {
                "source": os.path.basename(report_path),
                "format": "vitest_jest_json",
                "total": int(obj.get("numTotalTests") or 0),
                "passed": int(obj.get("numPassedTests") or 0),
                "failed": int(obj.get("numFailedTests") or 0),
                "skipped": int(obj.get("numPendingTests") or 0),
            }
        if isinstance(obj.get("summary"), dict):
            sm = obj["summary"]
            return {
                "source": os.path.basename(report_path),
                "format": "pytest_json",
                "total": int(sm.get("total") or sm.get("collected") or 0),
                "passed": int(sm.get("passed") or 0),
                "failed": int(sm.get("failed") or 0),
                "skipped": int(sm.get("skipped") or 0),
            }
    return None


def _git_provenance(root_dir, author=""):
    if not os.path.isdir(os.path.join(root_dir, ".git")):
        return {"available": False}
    try:
        p = subprocess.run(
            ["git", "log", "--format=%ad", "--date=short"],
            cwd=root_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if p.returncode != 0:
            return {"available": False}
        dates = [ln.strip() for ln in p.stdout.splitlines() if re.match(r"^20\d{2}-\d{2}-\d{2}$", ln.strip())]
        res = {
            "available": True,
            "total_commits": len(dates),
            "first_commit_date": min(dates) if dates else None,
            "last_commit_date": max(dates) if dates else None,
        }
        p2 = subprocess.run(
            ["git", "shortlog", "-sn", "HEAD"],
            cwd=root_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if p2.returncode == 0:
            authors = []
            for ln in p2.stdout.splitlines():
                m = re.match(r"\s*(\d+)\s+(.+)$", ln)
                if m:
                    authors.append({"commits": int(m.group(1)), "name": m.group(2).strip()})
            res["contributor_count"] = len(authors)
            if author and res["total_commits"] > 0:
                matched = sum(a["commits"] for a in authors if author.lower() in a["name"].lower())
                res["author_query"] = author
                res["author_commits"] = matched
                res["author_share"] = round(matched / float(res["total_commits"]), 3)
        return res
    except Exception:
        return {"available": False}


def scan_project_dir(root_dir, author="", test_report=""):
    root = os.path.abspath(root_dir)
    if not os.path.isdir(root):
        raise FileNotFoundError(f"项目目录不存在：{root}")
    gi_pats = _load_gitignore_patterns(root)

    py_files = py_loc = py_classes = py_funcs = py_tests = py_routes = py_tools = py_syntax_err = 0
    js_files = js_tests = pages_count = 0
    md_docs = adr_docs = openspec_docs = 0
    sample_test_files = []
    sample_adr_files = []
    deps_found = set()

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root).replace("\\", "/")
        dirnames[:] = sorted(
            d for d in dirnames
            if not _is_ignored(d if rel_dir == "." else f"{rel_dir}/{d}", True, gi_pats)
        )
        for fn in sorted(filenames):
            rel = fn if rel_dir == "." else f"{rel_dir}/{fn}"
            if _is_ignored(rel, False, gi_pats):
                continue
            full = os.path.join(dirpath, fn)
            ext = os.path.splitext(fn)[1].lower()
            low_rel = rel.lower()

            if ext == ".py":
                py_files += 1
                info = _parse_python_ast(full)
                py_loc += info["loc"]
                py_classes += info["classes"]
                py_funcs += info["functions"]
                py_tests += info["test_functions"]
                py_routes += info["routes"]
                py_tools += info["tools"]
                if not info["parse_ok"]:
                    py_syntax_err += 1
                if info["test_functions"] > 0 and len(sample_test_files) < 5:
                    sample_test_files.append(rel)
            elif ext in (".js", ".jsx", ".ts", ".tsx", ".vue"):
                js_files += 1
                if "/pages/" in f"/{low_rel}" or "/views/" in f"/{low_rel}" or "/app/" in f"/{low_rel}":
                    if ext in (".vue", ".tsx", ".jsx") and "test" not in fn.lower() and "spec" not in fn.lower():
                        pages_count += 1
                if re.search(r"(?:^|/)(?:__tests__/|tests?/)|(?:\.test\.|\.spec\.)", low_rel):
                    raw = _JS_COMMENT_RE.sub("", io.open(full, encoding="utf-8", errors="replace").read())
                    cnt = len(_JS_TEST_RE.findall(raw))
                    js_tests += cnt
                    if cnt > 0 and len(sample_test_files) < 5:
                        sample_test_files.append(rel)
            elif ext == ".md":
                md_docs += 1
                if "/adr/" in f"/{low_rel}" or fn.lower().startswith("adr-"):
                    adr_docs += 1
                    if len(sample_adr_files) < 5:
                        sample_adr_files.append(rel)
                if "openspec" in low_rel:
                    openspec_docs += 1

            if fn.lower() in ("pyproject.toml", "requirements.txt", "package.json"):
                txt = io.open(full, encoding="utf-8", errors="replace").read().lower()
                for dep in _KNOWN_DEPS:
                    if re.search(r"(?<![a-z0-9_])" + re.escape(dep) + r"(?![a-z0-9_])", txt):
                        deps_found.add(dep)

    rep = {
        "project_dir": root,
        "project_name": os.path.basename(root),
        "gitignore_rules": len(gi_pats),
        "python": {
            "files": py_files, "loc": py_loc, "classes": py_classes, "functions": py_funcs,
            "ast_test_functions": py_tests, "routes": py_routes, "tool_decorators": py_tools,
            "syntax_errors_skipped": py_syntax_err,
        },
        "frontend": {"files": js_files, "pages_or_views": pages_count, "test_cases": js_tests},
        "docs": {"markdown_files": md_docs, "adr_files": adr_docs, "openspec_files": openspec_docs},
        "detected_stack": sorted(deps_found),
        "test_report": _parse_test_report(test_report) if test_report else None,
        "git": _git_provenance(root, author=author),
        "evidence_samples": {"test_files": sample_test_files, "adr_files": sample_adr_files},
    }
    return rep


def build_claims_from_scan(scan_rep, as_of=""):
    day = as_of or _dt.date.today().strftime("%Y-%m-%d")
    proj = scan_rep["project_name"]
    slug = re.sub(r"[^a-z0-9]+", "-", proj.lower()).strip("-") or "proj"
    digest = hashlib.sha1(scan_rep["project_dir"].encode("utf-8")).hexdigest()[:6]
    py = scan_rep["python"]
    fe = scan_rep["frontend"]
    docs = scan_rep["docs"]
    tr = scan_rep.get("test_report")
    git_info = scan_rep.get("git") or {}

    parts = [f"Python 文件 {py['files']} 个（{py['loc']} 非空行，AST 测试函数 {py['ast_test_functions']} 个）"]
    if fe["files"]:
        parts.append(f"前端文件 {fe['files']} 个（测试 {fe['test_cases']} 条，页面/视图 {fe['pages_or_views']} 个）")
    if docs["adr_files"]:
        parts.append(f"ADR 文档 {docs['adr_files']} 份")
    if py["routes"] or py["tool_decorators"]:
        parts.append(f"路由 {py['routes']} 条 / 工具注册 {py['tool_decorators']} 项")
    if tr:
        parts.append(f"实跑测试报告 {tr['passed']}/{tr['total']} 通过（{tr['source']}）")
    fact = f"项目 {proj} 仓库静态与报告实扫：" + "；".join(parts)

    sources = [f"scan-project:{scan_rep['project_dir']}"]
    for tf in (scan_rep.get("evidence_samples") or {}).get("test_files") or []:
        sources.append(f"测试文件：{tf}")
    if tr:
        sources.append(f"测试报告：{tr['source']}")
    if git_info.get("available"):
        sources.append(f"git：{git_info.get('first_commit_date')} ~ {git_info.get('last_commit_date')}，共 {git_info.get('total_commits')} 次提交")

    return {
        "id": f"claim-scan-{slug}-{digest}",
        "source_fact": fact,
        "candidate_wording": f"【待补：切分本人/AI 协作占比与业务影响】{fact}",
        "sources": sources,
        "responsibility_level": "参与",
        "verification_status": "待确认",
        "allowed_uses": ["面试问答", "作品集说明书"],
        "interview_details": "须补充哪些模块与测试由本人设计、哪些由 AI 辅助生成，以及线上实际运行效果",
        "boundary": "仓库实扫仅证明工程资产存在，不自动证明个人独立手写占比或生产上线状态",
        "risk_notes": ["导入时默认为待确认，须经九段证据链切分后才可进入正式简历"],
        "last_verified": day,
    }


# ─────────────────────────── benchmark-numbers (真实性核查 + 外部基准 + 实时成本反算) ───────────────────────────

_NUM_CLAIM_RE = re.compile(
    r"[^\n。；;]{0,28}(?:(?:提升|降低|缩短|增长|节省|减少|提高|压降)\s*(?:了|至|到|约|超)?\s*\d+(?:\.\d+)?\s*(?:%|％|倍|ms|s|秒|分钟|小时|天|万|亿|元)"
    r"|(?:准确率|召回率|通过率|采纳率|合规率|成功率|命中率|可用性)\s*(?:达|达到|约|超|为|>=|≥)?\s*\d+(?:\.\d+)?\s*(?:%|％)"
    r"|(?:P95|P99|延迟|TTFT)\s*(?:<|<=|≤|降至|控制在|为)?\s*\d+(?:\.\d+)?\s*(?:ms|s|秒)"
    r"|(?:月\s*LLM\s*成本|单次成本|月成本|节省.*成本)[^\n。；;]{0,16}\d+(?:\.\d+)?\s*(?:元|万|美元|USD|¥))[^\n。；;]{0,28}",
    re.I,
)
_BASELINE_HINT_RE = re.compile(r"(?:从|由)\s*\d+|基线|baseline|->|→|对比|相比|较原", re.I)
_SAMPLE_HINT_RE = re.compile(r"\d+\s*(?:条|份|名|个|所|万|笔|次|页|题|张)|并发|日均|单次|单校|评测集|测试集|黄金集|样本|压测|线上", re.I)


def audit_resume_numbers(resume_text):
    items = []
    seen = set()
    for line in (resume_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        for m in _NUM_CLAIM_RE.finditer(s):
            frag = m.group(0).strip()
            if frag in seen:
                continue
            seen.add(frag)
            has_base = bool(_BASELINE_HINT_RE.search(s))
            has_sample = bool(_SAMPLE_HINT_RE.search(s))
            missing = []
            if not has_base:
                missing.append("基线/前后对比")
            if not has_sample:
                missing.append("分母/样本量/时间窗")
            if missing:
                items.append({
                    "snippet": frag[:90],
                    "has_baseline": has_base,
                    "has_sample_or_denominator": has_sample,
                    "missing": missing,
                    "needs_confirmation": True,
                    "interviewer_probe": f"这个数字（{frag[:36]}）的{'与'.join(missing)}是什么？如何复核？",
                })
    return items


def query_local_benchmarks(scene, limit=6):
    if not scene:
        return []
    try:
        import atoms_query as AQ
    except Exception:
        return []
    rows = []
    per_line = max(1, (limit + 2) // 3)
    for ln in ("industry", "proposal", "efficiency"):
        try:
            _tot, picked = AQ.query_atoms(ln, q=scene, active_only=True, limit=per_line, use_overlay=True)
            for r in picked:
                quote = r.get("effect_quote") or r.get("benchmark_note") or r.get("title") or ""
                if not quote:
                    continue
                rows.append({
                    "line": ln,
                    "id": r.get("id"),
                    "accessed_on": r.get("accessed_on"),
                    "source_url": r.get("source_url"),
                    "excerpt": str(quote)[:140],
                    "external_reference_only": True,
                })
        except Exception:
            continue
    return rows[:limit]


def calc_live_model_cost(model_id, daily_calls, avg_in_tokens, avg_out_tokens, cache_hit_rate=0.0, fx_rate=7.2, snapshot_path=""):
    snap = snapshot_path or os.path.join(_default_state_dir(), "stack-snapshot.json")
    if not os.path.isfile(snap):
        return {"available": False, "reason": f"未找到动态价格快照：{snap}"}
    data = json.load(io.open(snap, encoding="utf-8"))
    entry = (data.get("entries") or {}).get(model_id)
    if not entry:
        return {"available": False, "reason": f"快照中未找到模型槽位：{model_id}"}
    pr = ((entry.get("signals") or {}).get("pricing")) or {}
    in_p = pr.get("input_usd_per_m")
    out_p = pr.get("output_usd_per_m")
    if in_p is None or out_p is None:
        return {"available": False, "reason": f"模型 {model_id} 缺少实时 input/output 单价"}
    cache_p = pr.get("cache_read_usd_per_m")
    if cache_p is None:
        cache_p = in_p
    hr = min(1.0, max(0.0, float(cache_hit_rate)))
    monthly_calls = max(0, int(daily_calls)) * 30
    total_in_m = monthly_calls * float(avg_in_tokens) / 1_000_000.0
    total_out_m = monthly_calls * float(avg_out_tokens) / 1_000_000.0
    in_usd = total_in_m * ((1.0 - hr) * float(in_p) + hr * float(cache_p))
    out_usd = total_out_m * float(out_p)
    total_usd = in_usd + out_usd
    total_cny = total_usd * float(fx_rate)
    return {
        "available": True,
        "model_id": model_id,
        "pricing_key": pr.get("pricing_key"),
        "provider_source": pr.get("provider_source"),
        "retrieved_at": pr.get("retrieved_at"),
        "source_url": pr.get("source_url"),
        "fx_rate_usd_cny": float(fx_rate),
        "monthly_calls": monthly_calls,
        "input_usd_per_m": float(in_p),
        "output_usd_per_m": float(out_p),
        "cache_read_usd_per_m": float(cache_p),
        "cache_hit_rate": hr,
        "monthly_usd": round(total_usd, 4),
        "monthly_cny": round(total_cny, 2),
        "per_call_cny": round(total_cny / monthly_calls, 5) if monthly_calls else 0.0,
        "external_reference_only": True,
        "caveat": pr.get("caveat") or "汇率按参数口径估算，国内官方人民币阶梯价/资源包须以官方定价页为准。",
    }


def calc_baseline_backcalc(cfg):
    before = float(cfg.get("before_val") or 0)
    after = float(cfg.get("after_val") or 0)
    unit = str(cfg.get("unit") or "").strip()
    unit_cost = float(cfg.get("unit_cost_cny") or 0)
    monthly_vol = float(cfg.get("monthly_volume") or 0)
    team_size = int(cfg.get("team_size") or 1)
    months = float(cfg.get("months") or 1)

    delta_pct = round((before - after) / before * 100.0, 1) if before > 0 else None
    monthly_save = round(max(0.0, before - after) * unit_cost * monthly_vol, 2)
    annual_save = round(monthly_save * 12.0, 2)
    alerts = []
    if delta_pct is not None and abs(delta_pct) > 85.0:
        alerts.append(f"变化幅度达 {delta_pct}%（>85%），面试必深挖分母与对照实验，无硬凭证建议下调或标离线验证")
    if team_size == 1 and months < 1.0:
        alerts.append("单人且周期不足 1 个月，若同时声称全链路生产上线与高并发稳定性，易触发真实性追问")
    return {
        "before": f"{before}{unit}",
        "after": f"{after}{unit}",
        "delta_pct": delta_pct,
        "monthly_savings_cny": monthly_save,
        "annual_savings_cny": annual_save,
        "plausibility_alerts": alerts,
        "external_reference_only": False,
        "source_level_suggestion": "业务反推估算（须标注基数与假设前提）",
    }


def _format_benchmark_md(rep):
    lines = ["# 项目数字真实性核查与基准工作表", ""]
    lines.append("> 外部行业样本与实时模型成本仅作参照与反推校验，**不会自动写入** `state-claims.json` 已确认账本。")
    lines += ["", "## 待补基线/分母的数字主张", ""]
    na = rep["number_audit"]
    if not na:
        lines.append("- 未检出缺失基线或样本量的数字主张。")
    else:
        lines += ["| 简历原句片段 | 缺失要素 | 面试官必追问 |", "|---|---|---|"]
        for x in na:
            lines.append(f"| {x['snippet']} | {'、'.join(x['missing'])} | {x['interviewer_probe']} |")
        lines += ["", "## 逐数确认单（由本人核实后才入账）", "", "| 候选数字 | 最终取值 | 统计口径（分子/分母/样本/周期） | 来源等级 | 备查凭证 |", "|---|---|---|---|---|"]
        for x in na:
            lines.append(f"| {x['snippet'][:30]} | 【待确认】 | 【待补】 | 线上实测 / 离线评测 / 压测 / 业务反推 | 【待补】 |")

    bms = rep.get("local_benchmarks") or []
    if bms:
        lines += ["", "## 本地真实样本参照（仅供对照，禁冒充本人战绩）", "", "| 线 | 编号 | 核验日期 | 摘要 |", "|---|---|---|---|"]
        for b in bms:
            lines.append(f"| {b['line']} | `{b['id']}` | {b.get('accessed_on') or '—'} | {b['excerpt']} |")

    mc = rep.get("model_cost_estimate")
    if isinstance(mc, dict) and mc.get("available"):
        lines += [
            "", "## 实时模型成本反算（外部快照）", "",
            f"- 槽位 / 映射：`{mc['model_id']}` → `{mc['pricing_key']}`（{mc['provider_source']}，抓取时间 `{mc['retrieved_at']}`）",
            f"- 单价（USD / 百万 Token）：输入 `${mc['input_usd_per_m']}` / 输出 `${mc['output_usd_per_m']}` / 缓存读 `${mc['cache_read_usd_per_m']}`（命中率 `{mc['cache_hit_rate']*100:.0f}%`）",
            f"- 估算规模：`{mc['monthly_calls']}` 次/月 → **月度约 `${mc['monthly_usd']}` / `¥{mc['monthly_cny']}`**（汇率 `{mc['fx_rate_usd_cny']}`，单次约 `¥{mc['per_call_cny']}`）",
        ]
    bc = rep.get("baseline_backcalc")
    if isinstance(bc, dict):
        lines += [
            "", "## 业务口径反推结果", "",
            f"- 变化：{bc['before']} → {bc['after']}（幅度 `{bc['delta_pct']}%`）",
            f"- 节省测算：月度 `¥{bc['monthly_savings_cny']}` / 年度 `¥{bc['annual_savings_cny']}`",
            f"- 建议来源等级：{bc['source_level_suggestion']}",
        ]
        for al in bc.get("plausibility_alerts") or []:
            lines.append(f"- **合理性预警**：{al}")
    return "\n".join(lines) + "\n"


# ─────────────────────────── render-portfolio (card + dossier) ───────────────────────────

def render_portfolio_markdown(data, mode="card"):
    lines = [f"# {data.get('title') or '项目作品集'}"]
    if data.get("background") or data.get("problem"):
        lines += ["", f"**项目背景**：{data.get('background') or data.get('problem')}"]
    if data.get("goal"):
        lines += ["", f"**项目目标**：{data['goal']}"]
    if data.get("period"):
        lines += ["", f"**产品周期**：{data['period']}"]
    if data.get("team_size"):
        lines += ["", f"**团队规模**：{data['team_size']}"]
    if mode == "dossier" and data.get("highlights"):
        lines += ["", "**核心成果**："] + [f"- {h.get('text') if isinstance(h, dict) else h}" for h in data["highlights"]]
    if data.get("work_domains"):
        lines += ["", "**核心工作**：", ""]
        for wd in data["work_domains"]:
            lines.append(f"- **{wd.get('domain') or ''}**：{wd.get('detail') or ''}")
    if data.get("metrics"):
        lines += ["", "**量化指标**：", ""]
        for m in data["metrics"]:
            lines.append(f"- **{m.get('label') or ''}**：{m.get('value') or ''}（{m.get('scope') or ''}）")
    if data.get("results"):
        lines += ["", "**项目结果**："] + [f"- {r.get('text') if isinstance(r, dict) else r}" for r in data["results"]]
    if data.get("product_value"):
        lines += ["", f"**产品价值**：{data['product_value']}"]
    if data.get("personal_scope") or data.get("ai_scope"):
        lines += ["", f"**个人主导**：{data.get('personal_scope') or ''}", f"**团队/AI 协作**：{data.get('ai_scope') or ''}"]
    return "\n".join(lines).strip() + "\n"


def render_portfolio_html(data, claims_doc=None, mode="card"):
    cids = []
    _walk_claim_ids(data, cids)
    if claims_doc is not None:
        errs = _check_claim_ids(list(dict.fromkeys(cids)), claims_doc)
        if errs:
            return None, errs

    links_html = []
    for key, label in (("demo_url", "在线演示"), ("repo_url", "源码仓库"), ("doc_url", "技术复盘")):
        raw = data.get(key)
        if raw:
            safe = _safe_url(raw)
            if safe is None:
                return None, [f"非法链接协议：{key}={raw!r}（仅允许 http/https）"]
            links_html.append(f'<a href="{_esc(safe)}">{label}：{_esc(safe)}</a>')

    title = _esc(data.get("title") or "项目作品集")
    role = _esc(data.get("role") or "")
    period = _esc(data.get("period") or "")
    team = _esc(data.get("team_size") or "")
    stack = " · ".join(_esc(s) for s in (data.get("stack") or []))
    problem = _esc(data.get("background") or data.get("problem") or "")
    personal = _esc(data.get("personal_scope") or "")
    ai_scope = _esc(data.get("ai_scope") or "")

    arch = data.get("architecture_layers") or []
    arch_html = ""
    if arch:
        boxes = "".join(
            f'<div class="arch-box"><strong>{_esc(layer.get("name") or "")}</strong>'
            f'<span>{_esc(layer.get("detail") or "")}</span></div>'
            for layer in arch if isinstance(layer, dict)
        )
        arch_html = f'<section class="card-sec"><h2>架构与数据流</h2><div class="arch-grid">{boxes}</div></section>'

    metrics = data.get("metrics") or []
    metric_html = ""
    if metrics:
        cards = "".join(
            f'<div class="metric-card"><div class="m-val">{_esc(m.get("value") or "")}</div>'
            f'<div class="m-label">{_esc(m.get("label") or "")}</div>'
            f'<div class="m-scope">{_esc(m.get("scope") or "")}</div></div>'
            for m in metrics if isinstance(m, dict)
        )
        metric_html = f'<section class="card-sec"><h2>核验指标与口径</h2><div class="metric-grid">{cards}</div></section>'

    issues = data.get("troubleshooting") or []
    issue_html = ""
    if issues:
        rows = "".join(
            f"<tr><td>{_esc(x.get('issue') or '')}</td><td>{_esc(x.get('root_cause') or '')}</td>"
            f"<td>{_esc(x.get('action') or '')}</td><td>{_esc(x.get('delta') or '')}</td></tr>"
            for x in issues if isinstance(x, dict)
        )
        issue_html = (
            '<section class="card-sec"><h2>关键故障与取舍记录</h2>'
            '<table><thead><tr><th>问题</th><th>根因</th><th>处置</th><th>变化</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></section>"
        )

    dossier_extra = ""
    if mode == "dossier":
        sec_list = []
        if data.get("goal"):
            sec_list.append(f'<section class="card-sec"><h2>项目目标</h2><p>{_esc(data["goal"])}</p></section>')
        if data.get("highlights"):
            items = "".join(f"<li>{_esc(h.get('text') if isinstance(h, dict) else h)}</li>" for h in data["highlights"])
            sec_list.append(f'<section class="card-sec"><h2>核心成果</h2><ul class="bullet-ul">{items}</ul></section>')
        if data.get("work_domains"):
            items = "".join(
                f'<li><strong>{_esc(wd.get("domain") or "")}：</strong>{_esc(wd.get("detail") or "")}</li>'
                for wd in data["work_domains"] if isinstance(wd, dict)
            )
            sec_list.append(f'<section class="card-sec"><h2>核心工作拆解</h2><ul class="bullet-ul">{items}</ul></section>')
        if data.get("results"):
            items = "".join(f"<li>{_esc(r.get('text') if isinstance(r, dict) else r)}</li>" for r in data["results"])
            sec_list.append(f'<section class="card-sec"><h2>项目结果</h2><ul class="bullet-ul">{items}</ul></section>')
        if data.get("product_value"):
            sec_list.append(f'<section class="card-sec"><h2>产品价值与迁移能力</h2><p>{_esc(data["product_value"])}</p></section>')
        dossier_extra = "".join(sec_list)

    meta_spans = [s for s in (role, period, team, stack) if s]
    meta_html = "".join(f"<span>{s}</span>" for s in meta_spans)
    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Arial, "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; color: #1c2430; background: #edf1f5; font-size: 10pt; line-height: 1.46; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.sheet {{ width: 210mm; min-height: 297mm; margin: 16px auto; padding: 13mm 14mm; background: #fff; box-shadow: 0 8px 28px rgba(20,35,55,.12); }}
.hdr {{ border-bottom: 3px solid #244a7c; padding-bottom: 10px; margin-bottom: 12px; }}
.hdr h1 {{ margin: 0 0 4px; font-size: 19pt; color: #101824; }}
.meta {{ color: #475569; font-size: 9.8pt; display: flex; flex-wrap: wrap; gap: 6px 16px; }}
.links {{ margin-top: 6px; display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 9.7pt; }}
.links a {{ color: #244a7c; text-decoration: none; }}
.card-sec {{ margin-top: 12px; break-inside: {"auto" if mode == "dossier" else "avoid"}; }}
h2 {{ margin: 0 0 6px; font-size: 11.4pt; color: #244a7c; border-left: 4px solid #244a7c; padding-left: 8px; }}
p {{ margin: 0; }}
.bullet-ul {{ margin: 0; padding-left: 19px; }}
.bullet-ul li {{ margin: 3px 0; break-inside: avoid; }}
.arch-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; }}
.arch-box {{ border: 1px solid #cbd5e1; border-top: 3px solid #315f98; border-radius: 4px; padding: 7px 9px; background: #f8fafc; }}
.arch-box strong {{ display: block; font-size: 9.8pt; margin-bottom: 2px; color: #0f172a; }}
.arch-box span {{ font-size: 9.7pt; color: #334155; }}
.metric-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 8px; }}
.metric-card {{ border: 1px solid #cbd5e1; border-radius: 4px; padding: 8px 10px; background: #f4f7fb; }}
.m-val {{ font-size: 15pt; font-weight: 700; color: #1e3a5f; }}
.m-label {{ font-size: 9.8pt; font-weight: 700; color: #1e293b; }}
.m-scope {{ font-size: 9.7pt; color: #475569; margin-top: 2px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 9.7pt; }}
th, td {{ border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; vertical-align: top; }}
th {{ background: #eef3f8; color: #1e293b; }}
.boundary {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.boundary div {{ border: 1px solid #d5dde7; border-radius: 4px; padding: 8px 10px; background: #fafbfd; }}
.boundary strong {{ display: block; margin-bottom: 3px; color: #1e3a5f; }}
@media print {{ body {{ background: #fff; }} .sheet {{ margin: 0; box-shadow: none; width: 100%; min-height: auto; padding: 11mm 13mm; }} }}
</style></head>
<body><main class="sheet">
<header class="hdr">
  <h1>{title}</h1>
  <div class="meta">{meta_html}</div>
  {f'<div class="links">{"".join(links_html)}</div>' if links_html else ''}
</header>
{f'<section class="card-sec"><h2>项目背景</h2><p>{problem}</p></section>' if problem else ''}
{dossier_extra if mode == "dossier" else ''}
{arch_html}
{metric_html}
{issue_html}
{f'<section class="card-sec"><h2>职责与协作边界</h2><div class="boundary"><div><strong>个人主导与交付</strong><p>{personal}</p></div><div><strong>团队与 AI 协作范围</strong><p>{ai_scope}</p></div></div></section>' if (personal or ai_scope) else ''}
</main></body></html>"""
    return doc, []


# ─────────────────────────── render-battlecard ───────────────────────────

def _extract_atom_stem(row):
    for key in ("stem", "heading_verbatim", "group"):
        val = row.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict) and isinstance(val.get("text"), str) and val["text"].strip():
            return val["text"].strip()
    return str(row.get("id") or "")


def _extract_atom_followups(row):
    out = []
    for lv in row.get("levels") or []:
        if isinstance(lv, dict) and lv.get("text"):
            out.append(str(lv["text"]).strip())
    return out


def _select_battlecard_atoms(track, missing_skills, limit=15):
    path = _atoms_path()
    if not os.path.isfile(path):
        return []
    miss_tokens = [s["skill"].lower() for s in missing_skills]
    for s in missing_skills:
        for t in _ATOM_SPLIT_RE.split(s["skill"].lower()):
            if len(t) >= 2:
                miss_tokens.append(t)
    scored = []
    with io.open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            kind = r.get("kind")
            if kind not in ("bank_question", "followup_chain", "new_point"):
                continue
            applies_blob = json.dumps(r.get("applies") or r.get("role_track") or "", ensure_ascii=False).lower()
            track_match = (r.get("role_track") == track) or (track in applies_blob)
            text_blob = json.dumps(r, ensure_ascii=False).lower()
            kw_hits = sum(1 for tok in set(miss_tokens) if tok and tok in text_blob)
            if not track_match and kw_hits == 0:
                continue
            score = (3 if track_match else 0) + kw_hits * 2 + (1 if kind == "new_point" else 0) + (1 if kind == "followup_chain" else 0)
            scored.append((score, r.get("id") or "", {
                "id": r.get("id"),
                "kind": kind,
                "stem": _extract_atom_stem(r),
                "followups": _extract_atom_followups(r)[:3],
                "failure": (r.get("common_failure") or {}).get("text") if isinstance(r.get("common_failure"), dict) else "",
                "source": (r.get("source") or {}).get("origin") if isinstance(r.get("source"), dict) else "",
            }))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [item for _s, _id, item in scored[:max(1, limit)]]


def render_battlecard_html(audit_rep, questions, retries=None, confirmed_claims=None, company=""):
    tr = audit_rep["track"]
    sm = audit_rep["skills_match"]
    title = f"战前作战卡｜{company + ' · ' if company else ''}{tr['label']}"

    flaw_items = "".join(
        f'<li><span class="badge">{_esc(f["priority"])}</span><strong>{_esc(f["type"])}</strong>：{_esc(f["detail"])}</li>'
        for f in audit_rep["flaws"]
    ) or "<li>未检出明显结构性破绽。</li>"

    q_html = []
    for i, q in enumerate(questions, 1):
        fu_html = "".join(f"<li>{_esc(x)}</li>" for x in q["followups"])
        fail_html = f'<p class="fail"><strong>常见失分：</strong>{_esc(q["failure"])}</p>' if q["failure"] else ""
        q_html.append(
            f'<details class="q-item" open><summary><span class="qid">{i}. {_esc(q["id"])}</span> {_esc(q["stem"])}</summary>'
            + (f"<ol>{fu_html}</ol>" if fu_html else "")
            + fail_html
            + "</details>"
        )

    retry_html = ""
    if retries:
        rows = "".join(
            f"<tr><td>{_esc(r['claim_id'])}</td><td>{_esc(r['weak'])}</td>"
            f"<td>{_esc(r['last_axis'])} → {_esc(r['recommended_axis'])}</td><td>{r['priority_score']}</td></tr>"
            for r in retries
        )
        retry_html = (
            '<section class="card-sec"><h2>优先复练队列</h2>'
            '<table><thead><tr><th>编号</th><th>弱项</th><th>换轴方向</th><th>优先级</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></section>"
        )

    claim_html = ""
    if confirmed_claims:
        crows = "".join(
            f"<li><strong>{_esc(c.get('id'))}</strong>：{_esc(c.get('candidate_wording') or c.get('source_fact'))}</li>"
            for c in confirmed_claims[:10]
        )
        claim_html = f'<section class="card-sec"><h2>已确认数字与口径</h2><ul class="tight">{crows}</ul></section>'

    miss_text = "、".join(_esc(x["skill"]) for x in sm["missing"][:10]) or "无"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title>
<style>
@page {{ size: A4; margin: 12mm; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Arial, "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; color: #1c2430; background: #edf1f5; font-size: 9.8pt; line-height: 1.45; }}
.sheet {{ max-width: 210mm; margin: 14px auto; padding: 12mm 14mm; background: #fff; box-shadow: 0 8px 24px rgba(20,35,55,.1); }}
.hdr {{ border-bottom: 3px solid #244a7c; padding-bottom: 8px; margin-bottom: 12px; }}
.hdr h1 {{ margin: 0 0 4px; font-size: 17pt; }}
.kpi {{ display: flex; flex-wrap: wrap; gap: 6px 18px; color: #334155; font-size: 9.6pt; }}
.card-sec {{ margin-top: 13px; }}
h2 {{ margin: 0 0 7px; font-size: 11.2pt; color: #244a7c; border-left: 4px solid #244a7c; padding-left: 8px; }}
.tight {{ margin: 0; padding-left: 18px; }}
.tight li {{ margin: 3px 0; }}
.badge {{ display: inline-block; background: #1e3a5f; color: #fff; padding: 0 6px; border-radius: 3px; margin-right: 6px; font-size: 8.6pt; }}
.q-item {{ border: 1px solid #d5dde7; border-radius: 4px; padding: 7px 10px; margin-bottom: 7px; break-inside: avoid; }}
.q-item summary {{ cursor: pointer; font-weight: 700; color: #0f172a; }}
.qid {{ color: #244a7c; margin-right: 4px; }}
.q-item ol {{ margin: 5px 0 3px; padding-left: 20px; }}
.fail {{ margin: 4px 0 0; color: #7f1d1d; font-size: 9.5pt; }}
table {{ width: 100%; border-collapse: collapse; font-size: 9.5pt; }}
th, td {{ border: 1px solid #cbd5e1; padding: 5px 7px; text-align: left; }}
th {{ background: #eef3f8; }}
@media print {{ body {{ background: #fff; }} .sheet {{ margin: 0; padding: 0; box-shadow: none; max-width: none; }} details > * {{ display: block !important; }} }}
</style></head>
<body><main class="sheet">
<header class="hdr">
  <h1>{_esc(title)}</h1>
  <div class="kpi">
    <span>JD 覆盖：{sm['matched_count']}/{sm['total_skills']}（{sm['coverage_ratio']*100:.1f}%）</span>
    <span>缺口词：{miss_text}</span>
    <span>预测题：{len(questions)} 道</span>
  </div>
</header>
<section class="card-sec"><h2>必考破绽点</h2><ul class="tight">{flaw_items}</ul></section>
{retry_html}
{claim_html}
<section class="card-sec"><h2>预测题与追问链</h2>{"".join(q_html)}</section>
</main></body></html>"""


# ─────────────────────────── CLI 子命令 ───────────────────────────

def _cmd_jd_audit(ns):
    jd_text = _read_doc_text(ns.jd)
    resume_text = _read_doc_text(ns.resume)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    rep = run_jd_audit(jd_text, resume_text, claims_doc=claims_doc, track=ns.track)
    out = json.dumps(rep, ensure_ascii=False, indent=2) if ns.format == "json" else _format_audit_md(rep)
    if ns.out:
        _atomic_write(ns.out, out)
    _emit(out.rstrip("\n"))
    return 0


def _cmd_render_resume(ns):
    with io.open(ns.data, encoding="utf-8") as fh:
        data = json.load(fh)
    tpl = _resolve_template(ns.template)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    html_text, errs = render_resume_html(
        data, tpl, claims_doc=claims_doc, allow_draft=ns.allow_unverified_draft,
        profile=ns.profile, redact=ns.redact,
    )
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    _atomic_write(ns.out, html_text)
    prof = _resolve_profile(data, ns.profile)
    _emit(f"✔ 已渲染简历：{ns.out}（模板 {os.path.basename(tpl)}，档位 {prof}）")
    if ns.export_md:
        _atomic_write(ns.export_md, render_resume_markdown(data, redact=ns.redact, profile=prof))
        _emit(f"✔ 已导出 Markdown：{ns.export_md}")
    if ns.export_pdf:
        if _RQA is None:
            _emit("✘ 未载入 resume_qa.py，无法导出 PDF")
            return 2
        ok, info = _RQA.render_pdf(ns.out, ns.export_pdf)
        if not ok:
            _emit(f"✘ PDF 导出失败：{info}")
            return 1
        _emit(f"✔ 已导出 PDF：{ns.export_pdf}")
    return 0


def _cmd_tailor_resume(ns):
    with io.open(ns.master, encoding="utf-8") as fh:
        master = json.load(fh)
    jd_text = _read_doc_text(ns.jd)
    tailored, meta = tailor_master_profile(master, jd_text, profile=ns.profile, max_subprojects=ns.max_subprojects)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    if ns.out_json:
        _atomic_write(ns.out_json, json.dumps(tailored, ensure_ascii=False, indent=2) + "\n")
        _emit(f"✔ 已输出裁剪主档案：{ns.out_json}（档位 {meta['profile']}，命中 JD 技能 {meta['jd_skill_count']} 项）")
    if ns.out_html:
        tpl = _resolve_template(ns.template)
        html_text, errs = render_resume_html(
            tailored, tpl, claims_doc=claims_doc, allow_draft=ns.allow_unverified_draft,
            profile=ns.profile, redact=ns.redact,
        )
        if errs:
            for e in errs:
                _emit(f"✘ {e}")
            return 1
        _atomic_write(ns.out_html, html_text)
        _emit(f"✔ 已渲染 HTML：{ns.out_html}（模板 {os.path.basename(tpl)}）")
        if ns.export_pdf:
            if _RQA is None:
                _emit("✘ 未载入 resume_qa.py，无法导出 PDF")
                return 2
            ok, info = _RQA.render_pdf(ns.out_html, ns.export_pdf)
            if not ok:
                _emit(f"✘ PDF 导出失败：{info}")
                return 1
            _emit(f"✔ 已导出 PDF：{ns.export_pdf}")
    if ns.export_md:
        _atomic_write(ns.export_md, render_resume_markdown(tailored, redact=ns.redact, profile=ns.profile))
        _emit(f"✔ 已导出 Markdown：{ns.export_md}")
    return 0


def _cmd_import_handoff(ns):
    with io.open(ns.handoff, encoding="utf-8") as fh:
        hdoc = json.load(fh)
    claim, errs = build_claim_from_handoff(hdoc, handoff_file=ns.handoff, as_of=ns.as_of)
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    claims_path = ns.claims or os.path.join(_default_state_dir(), "state-claims.json")
    if not ns.write:
        _emit(json.dumps(claim, ensure_ascii=False, indent=2))
        return 0
    ledger, status = merge_claim_into_ledger(claims_path, claim, as_of=ns.as_of)
    if status == "added":
        _atomic_write(claims_path, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    _emit(f"✔ handoff 导入：{claim['id']} [{status}] -> {claims_path}")
    return 0


def _cmd_scan_project(ns):
    rep = scan_project_dir(ns.dir, author=ns.author, test_report=ns.test_report)
    if ns.out:
        _atomic_write(ns.out, json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    if ns.write_claims:
        claim = build_claims_from_scan(rep, as_of=ns.as_of)
        ledger, status = merge_claim_into_ledger(ns.write_claims, claim, as_of=ns.as_of)
        if status == "added":
            _atomic_write(ns.write_claims, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
        rep["claim_import"] = {"id": claim["id"], "status": status, "claims_path": ns.write_claims}
    _emit(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


def _cmd_benchmark_numbers(ns):
    resume_text = _read_doc_text(ns.resume)
    na = audit_resume_numbers(resume_text)
    local_bms = query_local_benchmarks(ns.scene, limit=6) if ns.scene else []
    model_cost = None
    if ns.model and ns.daily_calls > 0:
        model_cost = calc_live_model_cost(
            ns.model, ns.daily_calls, ns.avg_in_tokens, ns.avg_out_tokens,
            cache_hit_rate=ns.cache_hit_rate, fx_rate=ns.fx_rate, snapshot_path=ns.snapshot,
        )
    backcalc = None
    if ns.baseline_calc:
        with io.open(ns.baseline_calc, encoding="utf-8") as fh:
            backcalc = calc_baseline_backcalc(json.load(fh))
    rep = {
        "number_audit": na,
        "local_benchmarks": local_bms,
        "model_cost_estimate": model_cost,
        "baseline_backcalc": backcalc,
        "external_reference_only": True,
    }
    out = json.dumps(rep, ensure_ascii=False, indent=2) if ns.format == "json" else _format_benchmark_md(rep)
    if ns.out:
        _atomic_write(ns.out, out)
    _emit(out.rstrip("\n"))
    return 0


def _cmd_render_portfolio(ns):
    with io.open(ns.data, encoding="utf-8") as fh:
        data = json.load(fh)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    html_text, errs = render_portfolio_html(data, claims_doc=claims_doc, mode=ns.mode)
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    _atomic_write(ns.out, html_text)
    _emit(f"✔ 已渲染作品集（mode={ns.mode}）：{ns.out}")
    if ns.export_md:
        _atomic_write(ns.export_md, render_portfolio_markdown(data, mode=ns.mode))
        _emit(f"✔ 已导出 Markdown：{ns.export_md}")
    if ns.export_pdf:
        if _RQA is None:
            _emit("✘ 未载入 resume_qa.py，无法导出 PDF")
            return 2
        ok, info = _RQA.render_pdf(ns.out, ns.export_pdf)
        if not ok:
            _emit(f"✘ PDF 导出失败：{info}")
            return 1
        _emit(f"✔ 已导出 PDF：{ns.export_pdf}")
    return 0


def _cmd_render_battlecard(ns):
    jd_text = _read_doc_text(ns.jd)
    resume_text = _read_doc_text(ns.resume)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    audit_rep = run_jd_audit(jd_text, resume_text, claims_doc=claims_doc, track=ns.track)
    questions = _select_battlecard_atoms(audit_rep["track"]["track"], audit_rep["skills_match"]["missing"], limit=ns.limit)
    retries = []
    if ns.state and os.path.isfile(ns.state) and _RS is not None:
        with io.open(ns.state, encoding="utf-8") as fh:
            sdoc = json.load(fh)
        retries, _skipped = _RS.schedule_retries(sdoc, _dt.date.today().strftime("%Y-%m-%d"), limit=5)
    confirmed = []
    if claims_doc and isinstance(claims_doc.get("claims"), list):
        confirmed = [c for c in claims_doc["claims"] if isinstance(c, dict) and c.get("verification_status") == "已确认"]
    html_text = render_battlecard_html(audit_rep, questions, retries=retries, confirmed_claims=confirmed, company=ns.company)
    _atomic_write(ns.out, html_text)
    _emit(f"✔ 已渲染战前作战卡：{ns.out}（命中题库 {len(questions)} 条，复练 {len(retries)} 条）")
    if ns.export_pdf:
        if _RQA is None:
            _emit("✘ 未载入 resume_qa.py，无法导出 PDF")
            return 2
        ok, info = _RQA.render_pdf(ns.out, ns.export_pdf)
        if not ok:
            _emit(f"✘ PDF 导出失败：{info}")
            return 1
        _emit(f"✔ 已导出 PDF：{ns.export_pdf}")
    return 0


# ─────────────────────────── 自检 ───────────────────────────

def _selfcheck():
    import shutil
    import tempfile

    checks = []

    def ok(name, cond):
        checks.append((name, bool(cond)))

    jd_sample = """高级 AI 算法工程师
职责：负责企业知识库 RAG 搭建、Prompt 调优、MCP 工具集成与 Dify 工作流编排，评估准确率与 ROI。"""
    cv_sample = """张三
2025.01-2025.06 甲公司 Agent 实习生
- 我们搭建了企业知识库 RAG 系统，我们负责需求，我们完成上线，显著提升检索效率。
2024.01-2024.06 乙公司 实习生
- 我们参与了数据分析。
2023.01-2023.06 丙公司 实习生
- 我们写了接口文档。"""
    claims_sample = {
        "schema_version": "2.1",
        "skill": SKILL_NAME,
        "updated_at": "2026-12-29",
        "verified_by": "本人",
        "claims": [
            {
                "id": "claim-ok-1",
                "source_fact": "将检索延迟从 900ms 降至 320ms",
                "candidate_wording": "将检索响应 P95 延迟从 900ms 降至 320ms",
                "responsibility_level": "负责模块",
                "verification_status": "已确认",
                "boundary": "个人负责检索链路优化",
            },
            {
                "id": "claim-wait-1",
                "source_fact": "预估节省 30 万/年",
                "candidate_wording": "预估节省 30 万/年",
                "responsibility_level": "参与",
                "verification_status": "待确认",
                "boundary": "未拿到财务确认",
            },
        ],
    }

    rep = run_jd_audit(jd_sample, cv_sample, claims_doc=claims_sample, as_of=_dt.date(2026, 12, 29))
    ok("jd-audit detects RAG hit", any(x["skill"] == "RAG" for x in rep["skills_match"]["matched"]))
    ok("jd-audit detects MCP missing", any(x["skill"] == "MCP" for x in rep["skills_match"]["missing"]))
    ok("jd-audit detects title-vs-content mismatch", bool(rep["track"]["title_mismatch"]))
    ok("jd-audit detects timeline gap > 3m", len(rep["timeline"]["gaps"]) >= 1)
    ok("jd-audit detects short avg tenure", rep["timeline"]["avg_tenure_months"] < 12.0)
    ok("jd-audit detects unquantified + we-heavy + unbacked strong verb",
       {"项目无数字", "单薄个体", "强主张未落账"}.issubset({f["type"] for f in rep["flaws"]}))

    tpl01 = _resolve_template("01")
    html_x, errs_x = render_resume_html(
        {"name": "林测试", "contacts": ["t@c.cn"], "projects": [{"date": "2025.01–2026.01", "org": "X", "role": "Y", "claim_id": "claim-wait-1", "bullets": ["x"]}]},
        tpl01, claims_doc=claims_sample,
    )
    ok("render-resume blocks unconfirmed claim_id", html_x is None and any("待确认" in e for e in errs_x))

    # 嵌套子项目未确认 claim_id 也必须阻断
    nested_bad = {
        "name": "林测试", "contacts": ["t@c.cn"],
        "experience": [{"date": "2024.12–2026.02", "org": "A公司", "role": "AI PM",
                        "subprojects": [{"title": "AI 数字员工", "core_work": [{"module": "评测", "detail": "四维评测", "claim_id": "claim-wait-1"}]}]}],
    }
    hn_bad, en_bad = render_resume_html(nested_bad, tpl01, claims_doc=claims_sample, profile="deep-2p")
    ok("render-resume blocks unconfirmed nested subproject claim_id", hn_bad is None and any("claim-wait-1" in e for e in en_bad))

    html_d, errs_d = render_resume_html(
        {"name": "林测试", "contacts": ["sample@example.com"], "experience": [{"date": "2025.01–2026.01", "org": "示例科技公司", "role": "D", "bullets": ["x"]}]},
        tpl01,
    )
    ok("render-resume blocks template demo residue", html_d is None and any("示例残留" in e for e in errs_d))

    resume_deep = {
        "name": "李知远", "headline": "AI 产品经理",
        "contacts": ["159-8888-5141", "lizhiyuan@corp.cn", {"label": "GitHub", "url": "https://github.com/example/rag"}],
        "core_strengths": [
            {"label": "AI Agent 设计", "detail": "LangGraph + MCP + HITL"},
            {"label": "AIGC 生产流水线", "detail": "ComfyUI + LoRA"},
        ],
        "experience": [{
            "date": "2024.12–2026.02", "org": "某美妆电商", "role": "AI 产品经理",
            "overview": "主导智能体与 AIGC 提效体系",
            "subprojects": [
                {"title": "项目一：AI 数字员工", "background": "客服行政答疑压力大",
                 "core_work": [{"module": "知识库构建", "detail": "分库与混合检索", "claim_id": "claim-ok-1"}],
                 "results": ["响应效率提升 60%"]},
                {"title": "项目二：AIGC 图文流水线", "background": "拍摄成本高",
                 "core_work": [{"module": "模型选型", "detail": "Stable Diffusion + ComfyUI"}],
                 "results": ["月产能提升 5 倍"]},
            ],
        }],
        "skills_grouped": [{"group": "AI 技术栈", "items": "LangGraph、MCP、ComfyUI"}],
    }
    h_deep, e_deep = render_resume_html(resume_deep, tpl01, claims_doc=claims_sample, profile="auto", redact=True)
    ok("render-resume deep-2p auto-detects nested subprojects & redacts PII",
       h_deep is not None and not e_deep and "subproject-title" in h_deep and "李**" in h_deep and "159****5141" in h_deep and "159-8888-5141" not in h_deep)

    md_deep = render_resume_markdown(resume_deep, redact=True, profile="deep-2p")
    ok("render-resume markdown redacts email and phone", "李**" in md_deep and "159****5141" in md_deep and "liz****@corp.cn" in md_deep)

    h05, e05 = render_resume_html(resume_deep, _resolve_template("05"), claims_doc=claims_sample)
    ok("render-resume 05 sidebar wraps layout-sidebar", h05 is not None and not e05 and "layout-sidebar" in h05 and "<aside class=\"sidebar\">" in h05)
    h08, e08 = render_resume_html(resume_deep, _resolve_template("08"), claims_doc=claims_sample)
    ok("render-resume 08 two-col wraps layout-two-column", h08 is not None and not e08 and "layout-two-column" in h08)

    # tailor-resume 按 JD 自动裁剪
    t1p, tmeta = tailor_master_profile(resume_deep, "招聘 AIGC 图文内容产品经理，熟悉 ComfyUI / LoRA / Stable Diffusion", profile="compact-1p", max_subprojects=1)
    ok("tailor-resume ranks AIGC subproject first and trims to 1",
       tmeta["profile"] == "compact-1p" and len(t1p["experience"][0]["subprojects"]) == 1 and "AIGC" in t1p["experience"][0]["subprojects"][0]["title"])

    # import-handoff 幂等 + 不降级
    hdoc = {
        "schema_version": "handoff-1", "source_skill": "product", "target_skill": "career",
        "created_at": "2026-12-29", "customer_tier": "b2b",
        "summary": "完成客服 Agent OpenSpec 与评测契约设计",
        "atom_ids": ["wfai-a01"], "radar_snapshot": [], "cost_summary": {"monthly_usd": 120},
        "open_gaps": ["未拿到线上真实留存数据"],
    }
    c_new, c_errs = build_claim_from_handoff(hdoc, handoff_file="handoff.json", as_of="2026-12-29")
    ok("import-handoff produces 待确认 claim", c_new is not None and not c_errs and c_new["verification_status"] == "待确认")

    tmp = tempfile.mkdtemp(prefix="lj_ccli2_")
    try:
        lp = os.path.join(tmp, "state-claims.json")
        led1, st1 = merge_claim_into_ledger(lp, c_new, as_of="2026-12-29")
        _atomic_write(lp, json.dumps(led1, ensure_ascii=False, indent=2))
        led1["claims"][0]["verification_status"] = "已确认"
        _atomic_write(lp, json.dumps(led1, ensure_ascii=False, indent=2))
        led2, st2 = merge_claim_into_ledger(lp, c_new, as_of="2026-12-29")
        ok("import-handoff merge is idempotent and never downgrades 已确认",
           st1 == "added" and st2 == "skipped_existing" and led2["claims"][0]["verification_status"] == "已确认")

        # scan-project: AST 忽略注释伪测试 + .gitignore 排除 node_modules + JUnit XML
        fake_repo = os.path.join(tmp, "demo-app")
        os.makedirs(os.path.join(fake_repo, "adr"), exist_ok=True)
        os.makedirs(os.path.join(fake_repo, "node_modules", "pkg"), exist_ok=True)
        os.makedirs(os.path.join(fake_repo, "ignored_dir"), exist_ok=True)
        os.makedirs(os.path.join(fake_repo, "src", "__tests__"), exist_ok=True)
        io.open(os.path.join(fake_repo, ".gitignore"), "w", encoding="utf-8").write("ignored_dir/\n")
        io.open(os.path.join(fake_repo, "app.py"), "w", encoding="utf-8").write(
            "# def test_commented_out(): pass\n"
            "@app.get('/ping')\n"
            "def ping(): return 'ok'\n"
            "@tool\n"
            "def search_kb(): return []\n"
            "def test_real_one(): assert True\n"
        )
        io.open(os.path.join(fake_repo, "ignored_dir", "bad.py"), "w", encoding="utf-8").write("def test_ignored(): pass\n")
        io.open(os.path.join(fake_repo, "node_modules", "pkg", "index.test.js"), "w", encoding="utf-8").write("test('fake', () => {});\n")
        io.open(os.path.join(fake_repo, "src", "__tests__", "ui.test.ts"), "w", encoding="utf-8").write("// test('commented', () => {})\nit('renders', () => {});\n")
        io.open(os.path.join(fake_repo, "adr", "0001-arch.md"), "w", encoding="utf-8").write("# ADR\n")
        io.open(os.path.join(fake_repo, "requirements.txt"), "w", encoding="utf-8").write("fastapi\nlanggraph\npytest\n")
        junit = os.path.join(tmp, "junit.xml")
        io.open(junit, "w", encoding="utf-8").write('<testsuite tests="12" failures="1" errors="0" skipped="1"></testsuite>')
        srep = scan_project_dir(fake_repo, test_report=junit)
        ok("scan-project AST counts real test/route/tool and skips comments+gitignore",
           srep["python"]["ast_test_functions"] == 1 and srep["python"]["routes"] == 1 and srep["python"]["tool_decorators"] == 1)
        ok("scan-project ignores node_modules & JS comments", srep["frontend"]["test_cases"] == 1)
        ok("scan-project parses ADR, stack & JUnit XML",
           srep["docs"]["adr_files"] == 1 and "langgraph" in srep["detected_stack"] and srep["test_report"]["passed"] == 10)
        sc = build_claims_from_scan(srep, as_of="2026-12-29")
        ok("scan-project generated claim stays 待确认", sc["verification_status"] == "待确认" and "claim-scan-" in sc["id"])

        # benchmark-numbers: 缺基线/分母检测 + 实时快照成本反算 + 业务反推合理性预警
        na = audit_resume_numbers("提升响应效率 60%，准确率达 92%。\n在 500 条评测集上，召回率从 62% 提升至 89%。")
        ok("benchmark-numbers flags bare percent and passes baseline+sample line",
           any("60%" in x["snippet"] for x in na) and not any("89%" in x["snippet"] for x in na))

        fake_snap = os.path.join(tmp, "snap.json")
        io.open(fake_snap, "w", encoding="utf-8").write(json.dumps({
            "entries": {"deepseek-api": {"signals": {"pricing": {
                "pricing_key": "deepseek/test", "provider_source": "openrouter",
                "input_usd_per_m": 0.1, "output_usd_per_m": 0.4, "cache_read_usd_per_m": 0.02,
                "retrieved_at": "2026-12-29T00:00:00Z", "source_url": "https://openrouter.ai/models",
            }}}}
        }))
        mc = calc_live_model_cost("deepseek-api", 500, 2000, 500, cache_hit_rate=0.5, fx_rate=7.2, snapshot_path=fake_snap)
        ok("benchmark-numbers live cost calculator computes monthly CNY & tags external",
           mc["available"] is True and mc["external_reference_only"] is True and mc["monthly_cny"] > 0)

        bc = calc_baseline_backcalc({"before_val": 10, "after_val": 1, "unit": "h", "unit_cost_cny": 100, "monthly_volume": 20, "team_size": 1, "months": 0.5})
        ok("benchmark-numbers backcalc computes delta and flags plausibility",
           bc["delta_pct"] == 90.0 and bc["monthly_savings_cny"] == 18000.0 and len(bc["plausibility_alerts"]) == 2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # render-portfolio (card + dossier + URL allowlist)
    ph_b, pe_b = render_portfolio_html({"title": "X", "demo_url": "javascript:alert(1)"})
    ok("render-portfolio rejects javascript URL", ph_b is None and any("非法链接协议" in e for e in pe_b))
    dossier_ok = {
        "title": "AI 化学教学 Agent", "role": "独立负责人", "period": "2026.04–2026.12", "team_size": "1 人 + AI 协作",
        "background": "错因分析耗时 6–10 小时", "goal": "45 分钟内完成",
        "highlights": ["69 项工具单 Agent"], "work_domains": [{"domain": "架构设计", "detail": "GraphRAG + 确定性校验"}],
        "results": ["诊断采纳率 82%"], "product_value": "可迁移至物理生物学科",
    }
    dh, de = render_portfolio_html(dossier_ok, mode="dossier")
    ok("render-portfolio dossier mode renders all sections",
       dh is not None and not de and "项目目标" in dh and "核心成果" in dh and "产品价值与迁移能力" in dh)

    # render-battlecard 命中真实原子层
    qs = _select_battlecard_atoms("ai-product", [{"skill": "LLM-as-Judge"}, {"skill": "HITL"}], limit=8)
    bc_html = render_battlecard_html(rep, qs, company="示例目标")
    ok("render-battlecard hits real interview atoms", len(qs) >= 3 and "预测题与追问链" in bc_html)

    # XSS 转义检查
    h_xss, _ = render_resume_html({"name": "<script>alert(1)</script>", "contacts": ["a@b.cn"]}, tpl01)
    ok("render-resume escapes HTML injection", h_xss is not None and "<script>alert(1)</script>" not in h_xss and "&lt;script&gt;" in h_xss)

    misses = [n for n, passed in checks if not passed]
    _emit("[career-cli-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-career-skill 确定性工作台 v2.17.0")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ja = sub.add_parser("jd-audit", help="JD × 简历匹配、强主张与破绽扫描")
    p_ja.add_argument("--jd", required=True)
    p_ja.add_argument("--resume", required=True)
    p_ja.add_argument("--claims", default="")
    p_ja.add_argument("--track", default="auto", choices=("auto",) + VALID_TRACKS)
    p_ja.add_argument("--format", default="md", choices=("md", "json"))
    p_ja.add_argument("--out", default="")
    p_ja.set_defaults(func=_cmd_jd_audit)

    p_rr = sub.add_parser("render-resume", help="账本门禁驱动的模板 HTML/PDF/Markdown 渲染")
    p_rr.add_argument("--data", required=True)
    p_rr.add_argument("--out", required=True)
    p_rr.add_argument("--template", default="01")
    p_rr.add_argument("--profile", default="auto", choices=("auto", "compact-1p", "deep-2p"))
    p_rr.add_argument("--claims", default="")
    p_rr.add_argument("--allow-unverified-draft", action="store_true")
    p_rr.add_argument("--redact", action="store_true")
    p_rr.add_argument("--export-md", default="")
    p_rr.add_argument("--export-pdf", default="")
    p_rr.set_defaults(func=_cmd_render_resume)

    p_tr = sub.add_parser("tailor-resume", help="单一主档案按目标 JD 自动打分裁剪多视图")
    p_tr.add_argument("--master", required=True)
    p_tr.add_argument("--jd", required=True)
    p_tr.add_argument("--profile", default="deep-2p", choices=("compact-1p", "deep-2p"))
    p_tr.add_argument("--max-subprojects", type=int, default=2)
    p_tr.add_argument("--template", default="01")
    p_tr.add_argument("--claims", default="")
    p_tr.add_argument("--allow-unverified-draft", action="store_true")
    p_tr.add_argument("--redact", action="store_true")
    p_tr.add_argument("--out-json", default="")
    p_tr.add_argument("--out-html", default="")
    p_tr.add_argument("--export-md", default="")
    p_tr.add_argument("--export-pdf", default="")
    p_tr.set_defaults(func=_cmd_tailor_resume)

    p_ih = sub.add_parser("import-handoff", help="无损导入上游 handoff.json 为待确认主张")
    p_ih.add_argument("--handoff", required=True)
    p_ih.add_argument("--claims", default="")
    p_ih.add_argument("--write", action="store_true")
    p_ih.add_argument("--as-of", default="")
    p_ih.set_defaults(func=_cmd_import_handoff)

    p_sp = sub.add_parser("scan-project", help="AST + .gitignore + 测试报告 + git 实证扫描")
    p_sp.add_argument("--dir", required=True)
    p_sp.add_argument("--author", default="")
    p_sp.add_argument("--test-report", default="")
    p_sp.add_argument("--out", default="")
    p_sp.add_argument("--write-claims", default="")
    p_sp.add_argument("--as-of", default="")
    p_sp.set_defaults(func=_cmd_scan_project)

    p_bn = sub.add_parser("benchmark-numbers", help="数字真实性核查 + 本地真实基准参照 + 实时成本反算")
    p_bn.add_argument("--resume", required=True)
    p_bn.add_argument("--claims", default="")
    p_bn.add_argument("--scene", default="")
    p_bn.add_argument("--model", default="")
    p_bn.add_argument("--daily-calls", type=int, default=0)
    p_bn.add_argument("--avg-in-tokens", type=int, default=2000)
    p_bn.add_argument("--avg-out-tokens", type=int, default=500)
    p_bn.add_argument("--cache-hit-rate", type=float, default=0.0)
    p_bn.add_argument("--fx-rate", type=float, default=7.2)
    p_bn.add_argument("--baseline-calc", default="")
    p_bn.add_argument("--snapshot", default="")
    p_bn.add_argument("--format", default="md", choices=("md", "json"))
    p_bn.add_argument("--out", default="")
    p_bn.set_defaults(func=_cmd_benchmark_numbers)

    p_rp = sub.add_parser("render-portfolio", help="生成 A4 作品集单页卡或深度说明书")
    p_rp.add_argument("--data", required=True)
    p_rp.add_argument("--out", required=True)
    p_rp.add_argument("--mode", default="card", choices=("card", "dossier"))
    p_rp.add_argument("--claims", default="")
    p_rp.add_argument("--export-md", default="")
    p_rp.add_argument("--export-pdf", default="")
    p_rp.set_defaults(func=_cmd_render_portfolio)

    p_rb = sub.add_parser("render-battlecard", help="生成考前战前作战卡")
    p_rb.add_argument("--jd", required=True)
    p_rb.add_argument("--resume", required=True)
    p_rb.add_argument("--claims", default="")
    p_rb.add_argument("--state", default="")
    p_rb.add_argument("--track", default="auto", choices=("auto",) + VALID_TRACKS)
    p_rb.add_argument("--company", default="")
    p_rb.add_argument("--limit", type=int, default=15)
    p_rb.add_argument("--out", required=True)
    p_rb.add_argument("--export-pdf", default="")
    p_rb.set_defaults(func=_cmd_render_battlecard)

    ns = ap.parse_args(args_in)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())
