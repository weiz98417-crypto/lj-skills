#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lessons_store.py — 套件共享运行时经验库（物理隔离、跨项目升格、预算注入、TTL 退场、环外门禁晋升）。

设计要点：
  · 经验数据保存在用户目录 LJ_LESSONS_DIR 或 ~/.lj-skills/lessons/<skill>.jsonl，绝不直接改写 SKILL.md；
  · 单项目踩坑先记为 candidate，同一根因跨 >=2 个不同项目出现（或人工确认）才升格为 active；
  · 查询注入默认硬限 Top-5 与 600 字符，防止上下文膨胀；
  · 超过 ttl_days 且长期未命中的条目自动标记 retired（保留轨迹不物理删）；
  · promote 晋升写入 <suite_root>/<skill>/references/learned-guardrails.md，并强制跑 audit.py --quick，
    门禁失败立即回滚。
"""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime

SCHEMA = "lesson-1"
VALID_STATUSES = ("candidate", "active", "promoted", "retired")
MAX_GUARDRAIL_CHARS = 120
DEFAULT_TTL_DAYS = 90
DEFAULT_TOP_K = 5
DEFAULT_MAX_CHARS = 600
PROMOTION_REL = os.path.join("references", "learned-guardrails.md")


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


def lessons_dir(override=None):
    if override:
        return os.path.abspath(override)
    env = (os.environ.get("LJ_LESSONS_DIR") or "").strip()
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".lj-skills", "lessons")


def _sanitize_skill(skill):
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(skill or "").strip()).strip("-")
    if not clean:
        raise ValueError("skill 名称不能为空")
    return clean


def store_path(skill, base_dir=None):
    return os.path.join(lessons_dir(base_dir), _sanitize_skill(skill) + ".jsonl")


def _today_str(as_of=None):
    if as_of:
        return str(as_of)[:10]
    return time.strftime("%Y-%m-%d")


def _parse_date(s):
    if not isinstance(s, str) or len(s) < 10:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _normalize_trigger(text):
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def compute_signature(skill, scope, trigger):
    raw = f"{_sanitize_skill(skill)}|{str(scope or 'general').strip().lower()}|{_normalize_trigger(trigger)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _make_id(sig):
    return f"LS-{sig[:6].upper()}"


def _clamp_guardrail(text):
    s = re.sub(r"\s+", " ", str(text or "").strip())
    if not s:
        raise ValueError("guardrail 不能为空")
    if len(s) > MAX_GUARDRAIL_CHARS:
        return s[: MAX_GUARDRAIL_CHARS - 1].rstrip() + "…"
    return s


def _atomic_write_text(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def _load_rows(skill, base_dir=None):
    fp = store_path(skill, base_dir)
    if not os.path.isfile(fp):
        return []
    rows = []
    with io.open(fp, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            s = ln.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict) and obj.get("id"):
                    rows.append(obj)
            except Exception:
                continue
    return rows


def _save_rows(skill, rows, base_dir=None):
    fp = store_path(skill, base_dir)
    content = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    _atomic_write_text(fp, content)


def _is_expired(row, as_of_date):
    ttl = int(row.get("ttl_days") or DEFAULT_TTL_DAYS)
    ref = _parse_date(row.get("last_hit_at")) or _parse_date(row.get("created_at"))
    if not ref:
        return False
    return (as_of_date - ref).days > ttl


def record(
    skill,
    scope,
    trigger,
    symptom,
    guardrail,
    source_project,
    evidence="",
    activate=False,
    ttl_days=DEFAULT_TTL_DAYS,
    base_dir=None,
    as_of=None,
):
    """记录或合并一条经验。跨 >=2 个不同项目或显式 activate=True 时升格为 active。"""
    sk = _sanitize_skill(skill)
    sc = (scope or "general").strip().lower()
    trig = re.sub(r"\s+", " ", str(trigger or "").strip())
    sym = re.sub(r"\s+", " ", str(symptom or "").strip())
    if not trig or not sym:
        raise ValueError("trigger 与 symptom 不能为空")
    gr = _clamp_guardrail(guardrail)
    proj = str(source_project or "unknown").strip() or "unknown"
    today = _today_str(as_of)
    sig = compute_signature(sk, sc, trig)

    rows = _load_rows(sk, base_dir)
    for row in rows:
        if row.get("signature") == sig and row.get("status") != "retired":
            projs = list(row.get("source_projects") or [])
            if proj not in projs:
                projs.append(proj)
            row["source_projects"] = projs
            row["symptom"] = sym
            row["guardrail"] = gr
            if evidence:
                row["evidence"] = str(evidence).strip()[:300]
            row["last_hit_at"] = today
            prev_status = row.get("status") or "candidate"
            promoted_to_active = False
            if prev_status == "candidate" and (activate or len(projs) >= 2):
                row["status"] = "active"
                promoted_to_active = True
            _save_rows(sk, rows, base_dir)
            return {
                "action": "merged",
                "promoted_to_active": promoted_to_active,
                "lesson": row,
            }

    existing_ids = {r.get("id") for r in rows}
    lid = _make_id(sig)
    suffix = 1
    while lid in existing_ids:
        lid = f"{_make_id(sig)}-{suffix}"
        suffix += 1

    entry = {
        "schema": SCHEMA,
        "id": lid,
        "skill": sk,
        "scope": sc,
        "trigger": trig,
        "symptom": sym,
        "guardrail": gr,
        "source_projects": [proj],
        "evidence": str(evidence or "").strip()[:300],
        "status": "active" if activate else "candidate",
        "hit_count": 0,
        "ttl_days": int(ttl_days or DEFAULT_TTL_DAYS),
        "created_at": today,
        "last_hit_at": today,
        "signature": sig,
    }
    rows.append(entry)
    _save_rows(sk, rows, base_dir)
    return {
        "action": "created",
        "promoted_to_active": bool(activate),
        "lesson": entry,
    }


def activate_lesson(skill, lesson_id, base_dir=None, as_of=None):
    sk = _sanitize_skill(skill)
    rows = _load_rows(sk, base_dir)
    today = _today_str(as_of)
    for row in rows:
        if row.get("id") == lesson_id:
            if row.get("status") == "promoted":
                return row
            row["status"] = "active"
            row["last_hit_at"] = today
            _save_rows(sk, rows, base_dir)
            return row
    raise KeyError(f"未找到经验条目：{lesson_id}")


def format_lesson_line(row):
    return f"- [{row['id']}|{row.get('scope', 'general')}] {row.get('guardrail', '')}"


def query(
    skill,
    scopes=None,
    top_k=DEFAULT_TOP_K,
    max_chars=DEFAULT_MAX_CHARS,
    bump_hits=True,
    base_dir=None,
    as_of=None,
):
    """按 scope 匹配度、hit_count 与最近命中排序，严格受 top_k 与 max_chars 预算限制。"""
    sk = _sanitize_skill(skill)
    rows = _load_rows(sk, base_dir)
    today_date = _parse_date(_today_str(as_of)) or date.today()
    today_str = today_date.isoformat()
    want_scopes = {str(s).strip().lower() for s in (scopes or []) if str(s).strip()}

    candidates = []
    for row in rows:
        if row.get("status") not in ("active", "promoted"):
            continue
        if row.get("status") != "promoted" and _is_expired(row, today_date):
            continue
        sc = str(row.get("scope") or "general").strip().lower()
        if want_scopes:
            if sc in want_scopes:
                score = 2
            elif sc == "general":
                score = 1
            else:
                score = 0
            if score == 0:
                continue
        else:
            score = 1
        candidates.append((score, int(row.get("hit_count") or 0), str(row.get("last_hit_at") or ""), row))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)

    selected = []
    used_chars = 0
    for _score, _hits, _last, row in candidates:
        if len(selected) >= max(0, int(top_k)):
            break
        line = format_lesson_line(row)
        need = len(line) + (1 if selected else 0)
        if used_chars + need > int(max_chars):
            continue
        selected.append(row)
        used_chars += need

    if bump_hits and selected:
        sel_ids = {r["id"] for r in selected}
        for row in rows:
            if row.get("id") in sel_ids:
                row["hit_count"] = int(row.get("hit_count") or 0) + 1
                row["last_hit_at"] = today_str
        _save_rows(sk, rows, base_dir)

    return selected


def prune(skill, base_dir=None, as_of=None):
    """把超期且非 promoted 的经验标为 retired，保留审计轨迹。"""
    sk = _sanitize_skill(skill)
    rows = _load_rows(sk, base_dir)
    today_date = _parse_date(_today_str(as_of)) or date.today()
    retired_ids = []
    for row in rows:
        if row.get("status") in ("promoted", "retired"):
            continue
        if _is_expired(row, today_date):
            row["status"] = "retired"
            retired_ids.append(row["id"])
    if retired_ids:
        _save_rows(sk, rows, base_dir)
    return retired_ids


def list_lessons(skill, status=None, base_dir=None):
    rows = _load_rows(skill, base_dir)
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return rows


def _render_guardrail_block(row, today):
    projs = "、".join(row.get("source_projects") or [])
    return (
        f"\n<!-- lesson-id: {row['id']} -->\n"
        f"### {row['id']} · `{row.get('scope', 'general')}`\n\n"
        f"- **触发场景**：{row.get('trigger', '')}\n"
        f"- **避坑规则**：{row.get('guardrail', '')}\n"
        f"- **来源证据**：{row.get('symptom', '')}（来源项目：{projs}，晋升日期：{today}）\n"
    )


def _is_git_repo(path):
    return bool(path) and os.path.isdir(os.path.join(path, ".git"))


def resolve_source_repo(explicit=None, state_dir=None):
    """显式区分运行态安装目录与可写 Git 源码仓。找不到 Git 仓则返回 None。"""
    if explicit:
        ap = os.path.abspath(explicit)
        if _is_git_repo(ap):
            return ap
        return None
    env_repo = (os.environ.get("LJ_SUITE_REPO") or "").strip()
    if env_repo and _is_git_repo(os.path.abspath(env_repo)):
        return os.path.abspath(env_repo)
    local_root = _default_suite_root()
    if _is_git_repo(local_root):
        return local_root
    sdir = os.path.abspath(state_dir) if state_dir else (
        os.path.abspath(os.environ["LJ_STATE_DIR"])
        if (os.environ.get("LJ_STATE_DIR") or "").strip()
        else os.path.join(os.path.expanduser("~"), ".lj-skills")
    )
    upd_path = os.path.join(sdir, "update-check.json")
    if os.path.isfile(upd_path):
        try:
            upd = json.load(io.open(upd_path, encoding="utf-8-sig", errors="replace"))
            rr = str(upd.get("repo_root") or "").strip()
            if rr and _is_git_repo(rr):
                return os.path.abspath(rr)
        except Exception:
            pass
    return None


def promote(skill, lesson_id, suite_root=None, run_gate=True, gate_cmd=None,
            base_dir=None, as_of=None, allow_non_git=False, state_dir=None):
    """把经验晋升到源码仓 references/learned-guardrails.md，并经环外门禁验证；失败自动回滚。

    默认禁止写入非 Git 的运行态安装目录（如 ~/.agents/skills），防止破坏 skills-lock.json 并在升级时被静默覆盖。
    """
    sk = _sanitize_skill(skill)
    if allow_non_git:
        if not suite_root:
            raise ValueError("allow_non_git=True 时必须显式指定 suite_root")
        target_root = os.path.abspath(suite_root)
    else:
        target_root = resolve_source_repo(explicit=suite_root, state_dir=state_dir)
        if not target_root:
            return {
                "ok": False,
                "rolled_back": False,
                "ref_path": "",
                "gate_rc": 2,
                "error": (
                    "目标目录不是 Git 源码仓（禁止直接写入运行态安装目录，否则会破坏 skills-lock.json "
                    "并在下次升级被覆盖）；请通过 --suite-root 或 LJ_SUITE_REPO 指定源码仓"
                ),
            }

    rows = _load_rows(sk, base_dir)
    target = None
    for row in rows:
        if row.get("id") == lesson_id:
            target = row
            break
    if target is None:
        raise KeyError(f"未找到经验条目：{lesson_id}")
    if target.get("status") == "retired":
        raise ValueError(f"已退场经验不能直接晋升：{lesson_id}")

    ref_path = os.path.join(target_root, sk, PROMOTION_REL)
    existed = os.path.isfile(ref_path)
    old_content = io.open(ref_path, encoding="utf-8", errors="replace").read() if existed else ""
    marker = f"<!-- lesson-id: {lesson_id} -->"
    today = _today_str(as_of)

    if marker not in old_content:
        if existed:
            new_content = old_content.rstrip() + "\n" + _render_guardrail_block(target, today)
        else:
            header = (
                f"# {sk} 沉淀避坑规则\n\n"
                "本文件由 `lessons_store.py promote` 经门禁核验后写入，避免直接改写 `SKILL.md`。\n"
            )
            new_content = header + _render_guardrail_block(target, today)
        _atomic_write_text(ref_path, new_content)

    gate_output = ""
    if run_gate:
        cmd = gate_cmd or [
            sys.executable,
            "-S",
            os.path.join(target_root, "lj-skills", "scripts", "audit.py"),
            "--quick",
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=target_root,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
            rc = proc.returncode
            gate_output = proc.stdout or ""
        except Exception as exc:
            rc = 2
            gate_output = f"门禁执行异常：{exc}"
        if rc != 0:
            # 立即回滚
            if existed:
                _atomic_write_text(ref_path, old_content)
            elif os.path.isfile(ref_path):
                os.remove(ref_path)
            return {
                "ok": False,
                "rolled_back": True,
                "ref_path": ref_path,
                "gate_rc": rc,
                "gate_output": gate_output[-800:],
            }

    target["status"] = "promoted"
    target["last_hit_at"] = today
    _save_rows(sk, rows, base_dir)
    return {
        "ok": True,
        "rolled_back": False,
        "ref_path": ref_path,
        "gate_rc": 0,
        "lesson": target,
        "hint": "已写入源码仓，请审阅提交并运行 upgrade.py apply 同步至安装态",
    }


def _selfcheck():
    checks = []

    def ok(label, cond):
        checks.append((label, bool(cond)))

    tmp = tempfile.mkdtemp(prefix="lj_lessons_sc_")
    try:
        l_dir = os.path.join(tmp, "lessons")
        suite = os.path.join(tmp, "suite")
        os.makedirs(os.path.join(suite, "demo-skill", "references"), exist_ok=True)

        # 1. 单项目记录默认 candidate
        r1 = record(
            "demo-skill", "ai-agent", "OpenSpec 大写验收关键字误判",
            "正则区分大小写导致误报", "验收关键字校验统一采用大小写不敏感匹配。",
            source_project="proj-a", evidence="verify rc=1",
            base_dir=l_dir, as_of="2026-10-01",
        )
        lid = r1["lesson"]["id"]
        ok("single project records candidate", r1["action"] == "created" and r1["lesson"]["status"] == "candidate")

        # 2. 同一项目重复记录不升格
        r1b = record(
            "demo-skill", "ai-agent", "OpenSpec 大写验收关键字误判",
            "同一项目再现", "验收关键字校验统一采用大小写不敏感匹配。",
            source_project="proj-a", base_dir=l_dir, as_of="2026-10-02",
        )
        ok("same project repeat stays candidate", r1b["action"] == "merged" and r1b["lesson"]["status"] == "candidate")

        # 3. 跨第二个不同项目自动升格 active
        r2 = record(
            "demo-skill", "ai-agent", "OpenSpec 大写验收关键字误判",
            "第二项目再现", "验收关键字校验统一采用大小写不敏感匹配。",
            source_project="proj-b", base_dir=l_dir, as_of="2026-10-03",
        )
        ok("second distinct project auto-promotes active",
           r2["promoted_to_active"] is True and r2["lesson"]["status"] == "active"
           and len(r2["lesson"]["source_projects"]) == 2)

        # 4. guardrail 120 字上限截断
        long_gr = "规" * 160
        r_long = record(
            "demo-skill", "general", "超长规则截断测试", "规则过长", long_gr,
            source_project="proj-a", activate=True, base_dir=l_dir, as_of="2026-10-03",
        )
        ok("guardrail clamped to 120 chars", len(r_long["lesson"]["guardrail"]) == MAX_GUARDRAIL_CHARS)

        # 5. 写入多条 active 规则测试 600 字符与 top_k 预算
        for idx in range(8):
            record(
                "demo-skill", "ai-agent", f"预算规则触发 {idx}",
                f"现象 {idx}", ("避坑规则%d-" % idx) + ("详" * 105),
                source_project="proj-a", activate=True, base_dir=l_dir, as_of="2026-10-05",
            )
        hits = query("demo-skill", scopes=["ai-agent"], top_k=5, max_chars=600,
                     bump_hits=True, base_dir=l_dir, as_of="2026-10-06")
        total_len = len("\n".join(format_lesson_line(h) for h in hits))
        ok("query respects top_k<=5 and max_chars<=600", 1 <= len(hits) <= 5 and total_len <= 600)

        # 6. hit_count 递增
        after_rows = {r["id"]: r for r in list_lessons("demo-skill", base_dir=l_dir)}
        ok("query bumps hit_count", all(after_rows[h["id"]]["hit_count"] >= 1 for h in hits))

        # 7. candidate 不被 query 注入
        record(
            "demo-skill", "ai-agent", "未确认候选规则", "仅出现一次", "不应出现在注入结果中。",
            source_project="proj-only", base_dir=l_dir, as_of="2026-10-06",
        )
        hits_check = query("demo-skill", scopes=["ai-agent"], top_k=5, max_chars=600,
                           bump_hits=False, base_dir=l_dir, as_of="2026-10-06")
        ok("query excludes candidate entries", all("不应出现在注入结果中" not in h["guardrail"] for h in hits_check))

        # 8. TTL prune 退场
        record(
            "demo-skill", "saas", "陈旧规则测试", "久未触发", "超过 TTL 后自动退场。",
            source_project="proj-old", activate=True, ttl_days=30,
            base_dir=l_dir, as_of="2026-01-01",
        )
        retired = prune("demo-skill", base_dir=l_dir, as_of="2026-10-10")
        ok("prune retires stale entries past TTL", len(retired) == 1)

        # 9. promote 门禁失败时自动回滚（且不残留新建文件）
        fail_res = promote(
            "demo-skill", lid, suite, run_gate=True,
            gate_cmd=[sys.executable, "-c", "import sys; print('gate boom'); sys.exit(1)"],
            base_dir=l_dir, as_of="2026-10-10", allow_non_git=True,
        )
        ref_fp = os.path.join(suite, "demo-skill", PROMOTION_REL)
        ok("promote rolls back new file on gate failure",
           fail_res["ok"] is False and fail_res["rolled_back"] is True and not os.path.exists(ref_fp))

        # 10. promote 门禁通过时写入 learned-guardrails.md 并标 promoted
        pass_res = promote(
            "demo-skill", lid, suite, run_gate=True,
            gate_cmd=[sys.executable, "-c", "import sys; print('gate ok'); sys.exit(0)"],
            base_dir=l_dir, as_of="2026-10-10", allow_non_git=True,
        )
        ref_txt = io.open(ref_fp, encoding="utf-8").read() if os.path.isfile(ref_fp) else ""
        ok("promote writes guardrails and marks promoted",
           pass_res["ok"] is True and pass_res["lesson"]["status"] == "promoted" and lid in ref_txt)

        # 11. 既有 learned-guardrails.md 在后续晋升失败时完整恢复旧内容
        r_fail2 = record(
            "demo-skill", "ai-agent", "二次晋升回滚测试", "门禁拦截", "应回滚旧内容。",
            source_project="proj-a", activate=True, base_dir=l_dir, as_of="2026-10-11",
        )
        fail_res2 = promote(
            "demo-skill", r_fail2["lesson"]["id"], suite, run_gate=True,
            gate_cmd=[sys.executable, "-c", "import sys; sys.exit(1)"],
            base_dir=l_dir, as_of="2026-10-11", allow_non_git=True,
        )
        ok("promote restores previous file content on gate failure",
           fail_res2["rolled_back"] is True and io.open(ref_fp, encoding="utf-8").read() == ref_txt)

        # 12. activate_lesson 人工激活 candidate
        cand_row = [r for r in list_lessons("demo-skill", status="candidate", base_dir=l_dir)][0]
        act_row = activate_lesson("demo-skill", cand_row["id"], base_dir=l_dir, as_of="2026-10-12")
        ok("activate_lesson promotes candidate to active", act_row["status"] == "active")

        # 13. 非 Git 运行态安装目录必须被默认拒绝，防止破坏 skills-lock.json
        non_git_res = promote(
            "demo-skill", act_row["id"], suite, run_gate=False,
            base_dir=l_dir, as_of="2026-10-12", allow_non_git=False,
        )
        ok("promote refuses non-git install directory by default",
           non_git_res["ok"] is False and "Git 源码仓" in non_git_res.get("error", ""))

        # 14. 通过 update-check.json 的 repo_root 自动路由到 Git 源码仓
        fake_repo = os.path.join(tmp, "git_repo")
        os.makedirs(os.path.join(fake_repo, ".git"), exist_ok=True)
        os.makedirs(os.path.join(fake_repo, "demo-skill", "references"), exist_ok=True)
        fake_state = os.path.join(tmp, "fake_state")
        _atomic_write_text(
            os.path.join(fake_state, "update-check.json"),
            json.dumps({"repo_root": fake_repo}, ensure_ascii=False),
        )
        routed = resolve_source_repo(explicit=None, state_dir=fake_state)
        ok("resolve_source_repo reads update-check.json repo_root when running from install dir",
           routed is not None and os.path.normcase(routed) == os.path.normcase(os.path.abspath(fake_repo))
           or _is_git_repo(_default_suite_root()))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    misses = [lbl for lbl, passed in checks if not passed]
    _emit("[lessons-store-selfcheck] checks=%d misses=%d" % (len(checks), len(misses)))
    for m in misses:
        _emit("  FAIL %s" % m)
    return 0 if not misses else 1


def _default_suite_root():
    # <suite_root>/lj-skills/scripts/lessons_store.py
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in args_in:
        return _selfcheck()

    ap = argparse.ArgumentParser(description="lj-skills 共享运行时经验库")
    sub = ap.add_subparsers(dest="cmd")

    p_rec = sub.add_parser("record")
    p_rec.add_argument("--skill", required=True)
    p_rec.add_argument("--scope", default="general")
    p_rec.add_argument("--trigger", required=True)
    p_rec.add_argument("--symptom", required=True)
    p_rec.add_argument("--guardrail", required=True)
    p_rec.add_argument("--project", default="unknown")
    p_rec.add_argument("--evidence", default="")
    p_rec.add_argument("--ttl-days", type=int, default=DEFAULT_TTL_DAYS)
    p_rec.add_argument("--activate", action="store_true")

    p_qry = sub.add_parser("query")
    p_qry.add_argument("--skill", required=True)
    p_qry.add_argument("--scope", action="append", default=[])
    p_qry.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    p_qry.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS)
    p_qry.add_argument("--no-bump", action="store_true")
    p_qry.add_argument("--json", action="store_true")

    p_ls = sub.add_parser("list")
    p_ls.add_argument("--skill", required=True)
    p_ls.add_argument("--status", choices=VALID_STATUSES, default=None)

    p_act = sub.add_parser("activate")
    p_act.add_argument("--skill", required=True)
    p_act.add_argument("lesson_id")

    p_prn = sub.add_parser("prune")
    p_prn.add_argument("--skill", required=True)
    p_prn.add_argument("--as-of", default=None)

    p_prm = sub.add_parser("promote")
    p_prm.add_argument("--skill", required=True)
    p_prm.add_argument("lesson_id")
    p_prm.add_argument("--suite-root", default=None)
    p_prm.add_argument("--no-gate", action="store_true")
    p_prm.add_argument("--allow-non-git", action="store_true")

    ns = ap.parse_args(args_in)
    if ns.cmd == "record":
        res = record(
            ns.skill, ns.scope, ns.trigger, ns.symptom, ns.guardrail,
            source_project=ns.project, evidence=ns.evidence,
            activate=ns.activate, ttl_days=ns.ttl_days,
        )
        les = res["lesson"]
        extra = "（已自动升格为 active）" if res["promoted_to_active"] and res["action"] == "merged" else ""
        _emit(f"✔ {res['action']} {les['id']} [{les['status']}]{extra} · 来源项目 {len(les['source_projects'])} 个")
        return 0
    if ns.cmd == "query":
        rows = query(
            ns.skill, scopes=ns.scope, top_k=ns.top_k,
            max_chars=ns.max_chars, bump_hits=not ns.no_bump,
        )
        if ns.json:
            _emit(json.dumps(rows, ensure_ascii=False, indent=2))
        elif not rows:
            _emit("（无匹配的活跃经验）")
        else:
            for r in rows:
                _emit(format_lesson_line(r))
        return 0
    if ns.cmd == "list":
        rows = list_lessons(ns.skill, status=ns.status)
        if not rows:
            _emit("（经验库为空）")
            return 0
        for r in rows:
            _emit(f"{r['id']} [{r['status']}] scope={r.get('scope')} hits={r.get('hit_count', 0)} "
                  f"projects={len(r.get('source_projects') or [])} · {r.get('guardrail')}")
        return 0
    if ns.cmd == "activate":
        row = activate_lesson(ns.skill, ns.lesson_id)
        _emit(f"✔ 已激活 {row['id']} → {row['status']}")
        return 0
    if ns.cmd == "prune":
        retired = prune(ns.skill, as_of=ns.as_of)
        _emit(f"✔ 已退场 {len(retired)} 条超期经验" + (f"：{', '.join(retired)}" if retired else ""))
        return 0
    if ns.cmd == "promote":
        res = promote(
            ns.skill, ns.lesson_id, ns.suite_root,
            run_gate=not ns.no_gate, allow_non_git=ns.allow_non_git,
        )
        if not res["ok"]:
            if res.get("rolled_back"):
                _emit(f"✘ 晋升门禁失败，已自动回滚 {res['ref_path']}（rc={res['gate_rc']}）")
                if res.get("gate_output"):
                    _emit(res["gate_output"])
            else:
                _emit(f"✘ 晋升拒绝：{res.get('error') or '未知错误'}")
            return 1
        _emit(f"✔ 已晋升 {ns.lesson_id} → {res['ref_path']}（status=promoted）")
        if res.get("hint"):
            _emit(f"  提示：{res['hint']}")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
