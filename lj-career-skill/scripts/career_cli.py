#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""career_cli.py — lj-career-skill 确定性工作台（JD 审计 / 账本门禁简历渲染 / handoff 导入 / 作品集单页卡 / 战前作战卡）。

零外部依赖（仅 Python 标准库，按需复用同目录 print_clean.py、resume_qa.py、retry_scheduler.py
及套件脚本 handoff.py）。stdout 强制 UTF-8，Windows/macOS/Linux 同一条命令。

用法:
  python scripts/career_cli.py jd-audit --jd <jd.txt> --resume <cv.html|pdf|md> [--claims state-claims.json] [--track auto] [--format md|json] [--out report.md]
  python scripts/career_cli.py render-resume --data resume.json --out out.html [--template 01] [--claims state-claims.json] [--allow-unverified-draft] [--export-pdf out.pdf]
  python scripts/career_cli.py import-handoff --handoff handoff.json [--claims state-claims.json] [--write] [--as-of YYYY-MM-DD]
  python scripts/career_cli.py render-portfolio --data portfolio.json --out portfolio.html [--claims state-claims.json] [--export-pdf portfolio.pdf]
  python scripts/career_cli.py render-battlecard --jd <jd.txt> --resume <cv.md> [--claims state-claims.json] [--state state-career.json] [--track auto] [--company 名称] [--limit 15] --out card.html [--export-pdf card.pdf]
  python scripts/career_cli.py --selfcheck
"""

import argparse
import datetime as _dt
import glob
import hashlib
import html as _html
import io
import json
import os
import pathlib
import re
import sys
import urllib.parse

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

# 与 references/claims.md 保持同一权威强动词词表
STRONG_VERBS = (
    "主导", "架构", "负责人", "Owner", "0→1", "0到1", "0-1",
    "核心作者", "显著提升", "大幅优化", "搭建了", "第一",
)
QUANT_CLAIM_RE = re.compile(r"(?:提升|降低|缩短|增长|节省|减少|优化|提高)\s*\d+(?:\.\d+)?\s*(?:%|％|倍|ms|s|秒|分钟|小时|万|元)")

# 模板演示残留（拦截误把示例内容写进正式交付稿）
DEMO_RESIDUE_TOKENS = (
    "示例科技公司",
    "sample@example.com",
    "188-0000-0000",
    "sample-id",
    "fictional-resume-photo.png",
    "示例证件照",
)

# 2026 AI 岗位核心技能词典：(规范名, [同义词/别名], 岗位权重标签)
SKILL_LEXICON = [
    ("RAG", ["rag", "检索增强", "知识库问答", "知识增强"], ("ai-application", "ai-solution", "ai-product")),
    ("Rerank", ["rerank", "重排", "精排"], ("ai-application", "ai-algorithm")),
    ("Agent", ["agent", "智能体", "multi-agent", "多智能体", "agentic"], ("ai-application", "ai-product", "ai-solution")),
    ("MCP", ["mcp", "model context protocol", "模型上下文协议"], ("ai-application", "ai-solution")),
    ("A2A", ["a2a", "agent-to-agent"], ("ai-application", "ai-solution")),
    ("Skills", ["skills", "skill渐进式披露", "技能封装"], ("ai-application", "ai-product")),
    ("Agent Harness", ["harness", "runtime", "运行时", "durable execution", "断点续跑", "checkpoint"], ("ai-application", "ai-algorithm")),
    ("Context Engineering", ["context engineering", "上下文工程", "上下文压缩", "记忆分层", "prompt caching", "语义缓存"], ("ai-application", "ai-product")),
    ("Prompt Engineering", ["prompt engineering", "prompt调优", "提示词工程", "提示词"], ("ai-application", "ai-product", "ai-solution")),
    ("Function Calling", ["function calling", "工具调用", "tool use", "tool calling"], ("ai-application",)),
    ("LangGraph", ["langgraph", "langchain", "llamaindex", "编排框架"], ("ai-application",)),
    ("Dify/Coze", ["dify", "coze", "扣子", "n8n", "工作流编排"], ("ai-application", "ai-product", "ai-solution")),
    ("AI Eval", ["eval", "评测", "评测集", "回归测试", "trajectory", "轨迹评测", "ragas"], ("ai-application", "ai-product", "data")),
    ("LLM-as-Judge", ["llm-as-judge", "llm as judge", "模型打分", "裁判模型", "rubric"], ("ai-product", "data", "ai-application")),
    ("HITL", ["hitl", "human-in-the-loop", "人机协同", "确认门", "人工复核", "人工接管"], ("ai-product", "ai-solution", "ai-application")),
    ("Spec-Driven/Prototype", ["openspec", "spec-driven", "spec driven", "可点击原型", "prd", "原型评审"], ("ai-product",)),
    ("Guardrails/安全", ["guardrail", "护栏", "prompt injection", "注入防护", "权限隔离", "acl", "脱敏", "pii", "合规"], ("ai-solution", "ai-application", "ai-product")),
    ("ROI/TCO", ["roi", "tco", "npv", "irr", "成本核算", "token成本", "毛利", "降本增效", "一利五率"], ("ai-product", "ai-solution")),
    ("信创/私有化", ["信创", "私有化", "本地部署", "国密", "昇腾", "算力部署", "poc", "招投标", "标书", "售前"], ("ai-solution",)),
    ("多模型路由", ["模型路由", "routing", "混合路由", "思考档位", "大小模型", "延迟预算", "ttft"], ("ai-application", "ai-product", "ai-solution")),
    ("SFT/微调", ["sft", "lora", "qlora", "微调", "指令微调", "post-training", "后训练"], ("ai-algorithm",)),
    ("RLHF/RLVR", ["rlhf", "dpo", "grpo", "rlvr", "偏好对齐", "强化学习"], ("ai-algorithm",)),
    ("vLLM/推理优化", ["vllm", "tensorrt", "sglang", "量化", "fp8", "awq", "gptq", "kv cache", "推理加速"], ("ai-algorithm", "ai-application")),
    ("A/B Test/归因", ["a/b", "abtest", "实验设计", "因果推断", "漏斗", "留存", "指标体系", "归因"], ("ai-product", "data")),
    ("向量数据库", ["milvus", "pgvector", "qdrant", "faiss", "es", "elasticsearch", "bm25", "混合检索", "hnsw"], ("ai-application", "data", "ai-solution")),
    ("多模态/语音", ["多模态", "vlm", "ocr", "表格解析", "pdf解析", "asr", "tts", "语音agent"], ("ai-application", "ai-algorithm", "ai-product")),
    ("Python", ["python"], ("ai-application", "ai-algorithm", "data")),
    ("SQL", ["sql", "postgresql", "mysql", "clickhouse", "hive", "spark"], ("data", "ai-application")),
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
_SHELL_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
_ATOM_SPLIT_RE = re.compile(r"[、，,；;。/|\s]+")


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


# ─────────────────────────── JD 词典与匹配 ───────────────────────────

def _alias_hit(text_lower, alias):
    a = alias.lower()
    if re.fullmatch(r"[a-z0-9/+\-\. ]+", a):
        pat = r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
        return len(re.findall(pat, text_lower))
    return text_lower.count(a)


def extract_jd_skills(jd_text):
    """按 2026 词典提取 JD 技能及其频度、所属岗位标签。"""
    low = (jd_text or "").lower()
    found = []
    for canon, aliases, tracks in SKILL_LEXICON:
        hits = sum(_alias_hit(low, al) for al in aliases)
        if hits > 0:
            found.append({"skill": canon, "freq": hits, "tracks": list(tracks), "_aliases": aliases})
    found.sort(key=lambda x: (-x["freq"], x["skill"]))
    return found


def match_jd_keywords(jd_text, target_text):
    """供 jd-audit 与 resume_qa --jd 共同复用，避免双套口径漂移。"""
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
    """按实际动作与技能权重判定岗位类，并检测 title 与实际工作内容背离。"""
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
    first_chunk = title_line
    if ("算法工程师" in first_chunk or "大模型算法" in first_chunk) and best_track in ("ai-application", "ai-solution"):
        if scores.get("ai-algorithm", 0) < 2.0 and scores.get(best_track, 0) >= 3.0:
            title_mismatch = f"岗位标题含「算法」，但正文动作集中在 {_TRACK_LABEL[best_track]}，建议按实际内容备题"
    elif ("架构师" in first_chunk) and best_track == "ai-solution" and scores.get("ai-solution", 0) >= 3.0:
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
    # 按起点去重并排序
    uniq = sorted(set(ranges), key=lambda x: (x[0], x[1]))
    # 合并重叠段再算断档（避免教育与实习重叠被误判）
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
    # 只统计非「长期在校」或全部段时长均值作为提醒信号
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
    # 检查是否有项目/经历描述缺少数字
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
    """返回阻断错误列表：claim_id 缺失或状态非「已确认」一律拒绝。"""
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


def _collect_resume_claim_ids(data):
    cids = []
    for sec in ("education", "experience", "internships", "projects", "honors"):
        for item in data.get(sec) or []:
            if isinstance(item, dict):
                if item.get("claim_id"):
                    cids.append(str(item["claim_id"]))
                for b in item.get("bullets") or []:
                    if isinstance(b, dict) and b.get("claim_id"):
                        cids.append(str(b["claim_id"]))
    for s in data.get("skills") or []:
        if isinstance(s, dict) and s.get("claim_id"):
            cids.append(str(s["claim_id"]))
    # 保序去重
    return list(dict.fromkeys(cids))


def _find_demo_residue(raw_obj):
    blob = json.dumps(raw_obj, ensure_ascii=False)
    return [tok for tok in DEMO_RESIDUE_TOKENS if tok in blob]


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


def _esc(val):
    return _html.escape(str(val or ""), quote=True)


def _render_bullet_item(b):
    if isinstance(b, dict):
        text = b.get("text") or ""
        label = b.get("label") or ""
        return f"<li><strong>{_esc(label)}：</strong>{_esc(text)}</li>" if label else f"<li>{_esc(text)}</li>"
    return f"<li>{_esc(b)}</li>"


def _render_section_html(title, entries=None, bullets=None, copy_text="", en_label=""):
    en_html = f'<span class="section-en">{_esc(en_label)}</span>' if en_label else ""
    parts = [f'<section class="resume-section"><h2 class="section-title"><span>{_esc(title)}</span>{en_html}</h2>']
    if entries:
        for e in entries:
            date = _esc(e.get("date") or "")
            org = _esc(e.get("org") or e.get("school") or e.get("name") or "")
            role = _esc(e.get("role") or e.get("degree") or "")
            parts.append(
                '<article class="entry">'
                f'<div class="entry-head"><span class="date">{date}</span>'
                f'<strong class="org">{org}</strong><strong class="role">{role}</strong></div>'
            )
            if e.get("summary"):
                parts.append(f'<p class="entry-copy">{_esc(e["summary"])}</p>')
            bl = e.get("bullets") or []
            if bl:
                parts.append('<ul class="bullet-list">' + "".join(_render_bullet_item(b) for b in bl) + "</ul>")
            parts.append("</article>")
    if bullets:
        parts.append('<ul class="bullet-list standalone">' + "".join(_render_bullet_item(b) for b in bullets) + "</ul>")
    if copy_text:
        parts.append(f'<p class="section-copy">{_esc(copy_text)}</p>')
    parts.append("</section>")
    return "".join(parts)


def render_resume_html(data, template_path, claims_doc=None, allow_draft=False):
    cids = _collect_resume_claim_ids(data)
    if claims_doc is not None:
        errs = _check_claim_ids(cids, claims_doc)
        if errs and not allow_draft:
            return None, errs
    if not allow_draft:
        residue = _find_demo_residue(data)
        if residue:
            return None, [f"检测到模板示例残留字段：{', '.join(residue)}"]

    tpl_html = io.open(template_path, encoding="utf-8").read()
    tpl_html = _SHELL_ONLY_RE.sub("", tpl_html)
    tpl_name = os.path.basename(template_path)

    name = str(data.get("name") or "").strip()
    headline = str(data.get("headline") or "").strip()
    contacts = data.get("contacts") or []
    photo = str(data.get("photo") or "").strip()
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

    photo_html = ""
    if photo:
        photo_html = f'<figure class="photo-frame has-photo"><img src="{_esc(photo)}" alt="{_esc(name)}"></figure>'
    header_html = (
        '<header class="resume-header">'
        f'<div class="identity"><h1>{_esc(name)}</h1>'
        + (f'<p class="headline">{_esc(headline)}</p>' if headline else "")
        + f'<div class="contact-grid">{"".join(contact_spans)}</div></div>'
        + photo_html
        + "</header>"
    )

    sec_edu = _render_section_html("教育背景", entries=data.get("education")) if data.get("education") else ""
    exp_items = (data.get("experience") or []) + (data.get("internships") or [])
    sec_exp = _render_section_html("工作与实习经历", entries=exp_items) if exp_items else ""
    sec_proj = _render_section_html("项目经历", entries=data.get("projects")) if data.get("projects") else ""
    sec_skill = _render_section_html("技能栈", bullets=data.get("skills")) if data.get("skills") else ""
    sec_honor = _render_section_html("荣誉与发表", bullets=data.get("honors")) if data.get("honors") else ""
    sec_sum = _render_section_html("个人摘要", copy_text=data.get("summary") or "") if data.get("summary") else ""

    if tpl_name in SIDEBAR_TEMPLATES:
        body_inner = (
            f'<div class="layout-sidebar">'
            f'<aside class="sidebar">{sec_edu}{sec_skill}{sec_honor}</aside>'
            f'<div class="main-column">{sec_exp}{sec_proj}{sec_sum}</div>'
            f"</div>"
        )
    elif tpl_name in TWOCOL_TEMPLATES:
        body_inner = (
            f'<div class="layout-two-column">'
            f'<div>{sec_exp}{sec_proj}</div>'
            f'<div>{sec_edu}{sec_skill}{sec_honor}{sec_sum}</div>'
            f"</div>"
        )
    else:
        body_inner = "".join(x for x in (sec_edu, sec_exp, sec_proj, sec_skill, sec_honor, sec_sum) if x)

    main_html = f'<main class="resume-page" contenteditable="false">{header_html}{body_inner}</main>'
    if not _MAIN_RE.search(tpl_html):
        return None, [f"模板 {tpl_name} 缺少 <main>...</main> 容器"]

    out_html = _MAIN_RE.sub(lambda _m: main_html, tpl_html, count=1)
    # 移除设计预览标识，避免顶部留白影响打印与 ATS
    out_html = _BODY_RE.sub(
        lambda m: m.group(1) + " ".join(c for c in m.group(2).split() if c != "design-preview") + m.group(3),
        out_html,
        count=1,
    )
    title_str = f"{name}｜{headline}" if headline else name
    out_html = _TITLE_RE.sub(lambda _m: f"<title>{_esc(title_str)}</title>", out_html, count=1)
    return out_html, []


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
            # 幂等且绝不降级已确认条目
            return ledger, "skipped_existing"
    claims.append(claim)
    ledger["schema_version"] = SCHEMA_VERSION_CLAIMS
    ledger["skill"] = SKILL_NAME
    ledger["updated_at"] = day
    return ledger, "added"


# ─────────────────────────── render-portfolio ───────────────────────────

def render_portfolio_html(data, claims_doc=None):
    metrics = data.get("metrics") or []
    cids = [str(m["claim_id"]) for m in metrics if isinstance(m, dict) and m.get("claim_id")]
    if data.get("claim_id"):
        cids.append(str(data["claim_id"]))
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

    arch = data.get("architecture_layers") or []
    arch_html = ""
    if arch:
        boxes = "".join(
            f'<div class="arch-box"><strong>{_esc(layer.get("name") or "")}</strong>'
            f'<span>{_esc(layer.get("detail") or "")}</span></div>'
            for layer in arch if isinstance(layer, dict)
        )
        arch_html = f'<section class="card-sec"><h2>架构与数据流</h2><div class="arch-grid">{boxes}</div></section>'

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

    title = _esc(data.get("title") or "项目作品集单页卡")
    subtitle = _esc(data.get("role") or "")
    period = _esc(data.get("period") or "")
    stack = " · ".join(_esc(s) for s in (data.get("stack") or []))
    problem = _esc(data.get("problem") or "")
    personal = _esc(data.get("personal_scope") or "")
    ai_scope = _esc(data.get("ai_scope") or "")

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Arial, "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; color: #1c2430; background: #edf1f5; font-size: 10pt; line-height: 1.44; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.sheet {{ width: 210mm; min-height: 297mm; margin: 16px auto; padding: 13mm 14mm; background: #fff; box-shadow: 0 8px 28px rgba(20,35,55,.12); }}
.hdr {{ border-bottom: 3px solid #244a7c; padding-bottom: 10px; margin-bottom: 12px; }}
.hdr h1 {{ margin: 0 0 4px; font-size: 19pt; color: #101824; }}
.meta {{ color: #475569; font-size: 9.8pt; display: flex; flex-wrap: wrap; gap: 6px 16px; }}
.links {{ margin-top: 6px; display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 9.7pt; }}
.links a {{ color: #244a7c; text-decoration: none; }}
.card-sec {{ margin-top: 13px; break-inside: avoid; }}
h2 {{ margin: 0 0 7px; font-size: 11.4pt; color: #244a7c; border-left: 4px solid #244a7c; padding-left: 8px; }}
p {{ margin: 0; }}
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
  <div class="meta"><span>{subtitle}</span><span>{period}</span><span>{stack}</span></div>
  {f'<div class="links">{"".join(links_html)}</div>' if links_html else ''}
</header>
{f'<section class="card-sec"><h2>业务问题与范围</h2><p>{problem}</p></section>' if problem else ''}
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
    html_text, errs = render_resume_html(data, tpl, claims_doc=claims_doc, allow_draft=ns.allow_unverified_draft)
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    _atomic_write(ns.out, html_text)
    _emit(f"✔ 已渲染简历：{ns.out}（模板 {os.path.basename(tpl)}）")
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


def _cmd_render_portfolio(ns):
    with io.open(ns.data, encoding="utf-8") as fh:
        data = json.load(fh)
    claims_doc = _load_claims(ns.claims) if ns.claims else None
    html_text, errs = render_portfolio_html(data, claims_doc=claims_doc)
    if errs:
        for e in errs:
            _emit(f"✘ {e}")
        return 1
    _atomic_write(ns.out, html_text)
    _emit(f"✔ 已渲染作品集单页卡：{ns.out}")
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

    # render-resume 账本拦截 + 残留拦截 + 单栏/侧栏/双栏渲染
    resume_bad_claim = {
        "name": "林测试", "headline": "AI 应用工程师",
        "contacts": ["test@corp.cn"],
        "projects": [{"date": "2025.01–2026.01", "org": "某项目", "role": "开发", "claim_id": "claim-wait-1", "bullets": ["测试"]}],
    }
    tpl01 = _resolve_template("01")
    html_x, errs_x = render_resume_html(resume_bad_claim, tpl01, claims_doc=claims_sample)
    ok("render-resume blocks unconfirmed claim_id", html_x is None and any("待确认" in e for e in errs_x))

    resume_demo = {
        "name": "林测试", "headline": "AI 应用工程师",
        "contacts": ["sample@example.com"],
        "experience": [{"date": "2025.01–2026.01", "org": "示例科技公司", "role": "开发", "bullets": ["x"]}],
    }
    html_d, errs_d = render_resume_html(resume_demo, tpl01)
    ok("render-resume blocks template demo residue", html_d is None and any("示例残留" in e for e in errs_d))

    resume_ok = {
        "name": "林知行", "headline": "AI 应用工程师",
        "contacts": ["linzhixing@corp.cn", "139-1234-5678", {"label": "GitHub", "url": "https://github.com/example/rag"}],
        "education": [{"date": "2021.09–2025.06", "org": "某高校", "role": "软件工程 学士", "bullets": ["核心课程"]}],
        "experience": [{"date": "2025.07–至今", "org": "星河数据", "role": "AI 工程师", "claim_id": "claim-ok-1",
                        "bullets": ["将检索响应 P95 延迟从 900ms 降至 320ms"]}],
        "projects": [{"date": "2025.02–2025.06", "org": "企业知识库", "role": "开发", "bullets": ["接入 MCP 与 RAG"]}],
        "skills": ["Python、RAG、MCP、AI Eval"],
    }
    h01, e01 = render_resume_html(resume_ok, tpl01, claims_doc=claims_sample)
    ok("render-resume 01 single-col clean & strips preview/photo",
       h01 is not None and not e01 and "design-preview" not in h01 and "fictional-resume-photo" not in h01 and "星河数据" in h01)
    h05, e05 = render_resume_html(resume_ok, _resolve_template("05"), claims_doc=claims_sample)
    ok("render-resume 05 sidebar wraps layout-sidebar", h05 is not None and not e05 and "layout-sidebar" in h05 and "<aside class=\"sidebar\">" in h05)
    h08, e08 = render_resume_html(resume_ok, _resolve_template("08"), claims_doc=claims_sample)
    ok("render-resume 08 two-col wraps layout-two-column", h08 is not None and not e08 and "layout-two-column" in h08)

    # import-handoff 幂等 + 不降级已确认
    hdoc = {
        "schema_version": "handoff-1", "source_skill": "product", "target_skill": "career",
        "created_at": "2026-12-29", "customer_tier": "b2b",
        "summary": "完成客服 Agent OpenSpec 与评测契约设计",
        "atom_ids": ["wfai-a01"], "radar_snapshot": [], "cost_summary": {"monthly_usd": 120},
        "open_gaps": ["未拿到线上真实留存数据"],
    }
    c_new, c_errs = build_claim_from_handoff(hdoc, handoff_file="handoff.json", as_of="2026-12-29")
    ok("import-handoff produces 待确认 claim with required fields",
       c_new is not None and not c_errs and c_new["verification_status"] == "待确认" and c_new["responsibility_level"] == "参与")
    tmp = tempfile.mkdtemp(prefix="lj_ccli_")
    try:
        lp = os.path.join(tmp, "state-claims.json")
        led1, st1 = merge_claim_into_ledger(lp, c_new, as_of="2026-12-29")
        _atomic_write(lp, json.dumps(led1, ensure_ascii=False, indent=2))
        led1["claims"][0]["verification_status"] = "已确认"
        _atomic_write(lp, json.dumps(led1, ensure_ascii=False, indent=2))
        led2, st2 = merge_claim_into_ledger(lp, c_new, as_of="2026-12-29")
        ok("import-handoff merge is idempotent and never downgrades 已确认",
           st1 == "added" and st2 == "skipped_existing" and led2["claims"][0]["verification_status"] == "已确认")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # render-portfolio 协议校验 + 正常生成
    p_bad = {"title": "恶意链接测试", "demo_url": "javascript:alert(1)"}
    ph_b, pe_b = render_portfolio_html(p_bad)
    ok("render-portfolio rejects javascript URL", ph_b is None and any("非法链接协议" in e for e in pe_b))

    p_ok = {
        "title": "企业知识库问答系统", "role": "AI 应用工程师", "period": "2025.07–2026.06",
        "stack": ["Python", "FastAPI", "RAG", "MCP"],
        "demo_url": "https://example.org/demo",
        "problem": "制度文档跨版本检索错误率高",
        "architecture_layers": [{"name": "检索层", "detail": "BM25 + 向量 + Rerank"}],
        "metrics": [{"label": "P95 延迟", "value": "320ms", "scope": "压测 500 并发", "claim_id": "claim-ok-1"}],
        "troubleshooting": [{"issue": "表格切分错行", "root_cause": "按固定 token 切", "action": "表头随行携带", "delta": "命中率提升"}],
        "personal_scope": "检索链路与压测", "ai_scope": "脚手架代码由 AI 辅助生成",
    }
    ph_ok, pe_ok = render_portfolio_html(p_ok, claims_doc=claims_sample)
    ok("render-portfolio renders clean A4 sheet", ph_ok is not None and not pe_ok and "320ms" in ph_ok and "example.org/demo" in ph_ok)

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

    ap = argparse.ArgumentParser(description="lj-career-skill 确定性工作台")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ja = sub.add_parser("jd-audit", help="JD × 简历匹配、强主张与破绽扫描")
    p_ja.add_argument("--jd", required=True)
    p_ja.add_argument("--resume", required=True)
    p_ja.add_argument("--claims", default="")
    p_ja.add_argument("--track", default="auto", choices=("auto",) + VALID_TRACKS)
    p_ja.add_argument("--format", default="md", choices=("md", "json"))
    p_ja.add_argument("--out", default="")
    p_ja.set_defaults(func=_cmd_jd_audit)

    p_rr = sub.add_parser("render-resume", help="账本门禁驱动的模板 HTML/PDF 渲染")
    p_rr.add_argument("--data", required=True)
    p_rr.add_argument("--out", required=True)
    p_rr.add_argument("--template", default="01")
    p_rr.add_argument("--claims", default="")
    p_rr.add_argument("--allow-unverified-draft", action="store_true")
    p_rr.add_argument("--export-pdf", default="")
    p_rr.set_defaults(func=_cmd_render_resume)

    p_ih = sub.add_parser("import-handoff", help="无损导入上游 handoff.json 为待确认主张")
    p_ih.add_argument("--handoff", required=True)
    p_ih.add_argument("--claims", default="")
    p_ih.add_argument("--write", action="store_true")
    p_ih.add_argument("--as-of", default="")
    p_ih.set_defaults(func=_cmd_import_handoff)

    p_rp = sub.add_parser("render-portfolio", help="生成 A4 单页作品集项目卡")
    p_rp.add_argument("--data", required=True)
    p_rp.add_argument("--out", required=True)
    p_rp.add_argument("--claims", default="")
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
